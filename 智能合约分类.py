import requests
from lxml import etree
import warnings
import time
import pandas as pd
import tkinter as tk
from tkinter import ttk, filedialog, scrolledtext, messagebox
import threading

# 忽略不必要的警告（如SSL证书警告、pandas警告）
warnings.filterwarnings('ignore')

# 全局变量用于存储UI组件
global_vars = {
    "result_text": None,
    "progress_var": None,
    "addr_entry": None,
    "check_single_btn": None,
    "check_excel_btn": None,
    "save_btn": None,
    "addr_summary_list": None
}


def check_contract_content(base_url, contract_address, xpath):
    """
    检查指定合约地址的页面中指定XPath路径下是否包含"Contract"文本
    :param base_url: 基础URL模板（包含占位符）
    :param contract_address: 智能合约地址
    :param xpath: 要爬取的XPath路径
    :return: 爬取到Contract返回1，否则返回0
    """
    # 校验合约地址格式（基础校验）
    if not isinstance(contract_address, str) or not contract_address.startswith('0x'):
        return 0

    # 替换URL中的合约地址占位符
    target_url = base_url.replace("{contract_address}", contract_address)

    # 请求头，模拟浏览器访问，避免被网站拦截
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Connection': 'keep-alive'
    }

    try:
        # 发送GET请求获取网页内容
        response = requests.get(
            url=target_url,
            headers=headers,
            timeout=30,
            verify=False
        )
        response.raise_for_status()
        response.encoding = response.apparent_encoding

        # 解析HTML并执行XPath查询
        html_tree = etree.HTML(response.text)
        raw_content = html_tree.xpath(xpath)

        # 清洗数据并检查是否包含Contract
        for item in raw_content:
            clean_item = item.strip()
            if clean_item == "Contract":  # 精确匹配Contract
                return 1

        # 未找到Contract则返回0
        return 0

    except requests.exceptions.RequestException:
        return 0
    except Exception:
        return 0


def batch_check_contracts(contract_addresses, chain_configs, delay=2):
    """
    批量检查多个智能合约地址（按地址优先遍历：一个地址检查完所有链，再检查下一个地址）
    :param contract_addresses: 合约地址列表
    :param chain_configs: 链配置字典 {链名称: (基础URL模板, XPath路径)}
    :param delay: 每次请求的延时（秒），避免被封IP
    :return: 地址汇总结果列表
    """
    addr_summary_list = []  # 存储每个地址的汇总结果

    # 去重并过滤空值
    valid_addresses = []
    for addr in contract_addresses:
        if pd.notna(addr) and str(addr).strip():
            valid_addresses.append(str(addr).strip())
    valid_addresses = list(set(valid_addresses))  # 去重
    total_addresses = len(valid_addresses)

    # 遍历每个地址（优先按地址遍历）
    for addr_idx, address in enumerate(valid_addresses, 1):
        # 存储当前地址的所有链检查结果
        addr_chain_results = {}

        # 遍历当前地址的所有链
        for chain_name, (base_url, xpath) in chain_configs.items():
            # 执行检查（无任何打印输出）
            result = check_contract_content(base_url, address, xpath)
            addr_chain_results[chain_name] = result

            # 链之间添加延时
            time.sleep(delay)

        # 汇总当前地址的结果
        found_chains = [chain for chain, res in addr_chain_results.items() if res == 1]
        if found_chains:
            addr_summary = {
                "address": address,
                "status": "找到合约",
                "chains": ", ".join(found_chains)
            }
        else:
            addr_summary = {
                "address": address,
                "status": "未发现合约",
                "chains": ""
            }
        addr_summary_list.append(addr_summary)

        # 更新进度
        progress = (addr_idx / total_addresses) * 100
        global_vars["progress_var"].set(progress)

        # 地址之间添加延时（最后一个地址不添加）
        if addr_idx < total_addresses:
            time.sleep(delay)

    return addr_summary_list


def read_contracts_from_excel_ui(file_path, sheet_name=0, column_name="合约地址"):
    """
    从Excel文件读取智能合约地址（UI版本，无打印输出）
    :param file_path: Excel文件路径
    :param sheet_name: 工作表名称/索引（默认第一个工作表）
    :param column_name: 存储合约地址的列名
    :return: 合约地址列表
    """
    try:
        # 读取Excel文件
        df = pd.read_excel(file_path, sheet_name=sheet_name)

        # 检查列是否存在
        if column_name not in df.columns:
            return []

        # 提取合约地址列
        contract_addresses = df[column_name].tolist()
        return contract_addresses

    except Exception:
        return []


def save_results_to_excel(addr_summary_list, output_file="contract_check_results.xlsx"):
    """
    将地址汇总结果保存到Excel文件（仅保留汇总）
    """
    try:
        # 仅保存地址汇总结果
        summary_df = pd.DataFrame(addr_summary_list)
        summary_df.columns = ["合约地址", "检查状态", "找到合约的链"]
        summary_df.to_excel(output_file, index=False)

        return True, f"结果已保存到：{output_file}"
    except Exception as e:
        return False, f"保存Excel出错：{str(e)}"


def display_results(addr_summary_list):
    """
    在UI中显示地址结果（仅保留每个地址的核心信息，移除所有统计）
    """
    result_text = global_vars["result_text"]
    if not result_text:
        return

    # 清空结果框
    result_text.delete(1.0, tk.END)

    # 保存结果到全局变量
    global_vars["addr_summary_list"] = addr_summary_list

    # 仅显示标题和每个地址的结果
    result_text.insert(tk.END, "=" * 80 + "\n")
    result_text.insert(tk.END, "📊 合约地址检查结果\n")
    result_text.insert(tk.END, "=" * 80 + "\n\n")

    # 显示每个地址的结果（无任何统计信息）
    for idx, summary in enumerate(addr_summary_list, 1):
        result_text.insert(tk.END, f"{idx}. 合约地址：{summary['address']}\n")
        result_text.insert(tk.END, f"   检查结果：{summary['status']}\n")
        if summary['chains']:
            result_text.insert(tk.END, f"   找到合约的链：{summary['chains']}\n")
        result_text.insert(tk.END, "\n")

    # 激活保存按钮
    global_vars["save_btn"].config(state=tk.NORMAL)


def start_check_task(contract_addresses):
    """
    启动检查任务（线程执行，避免UI卡死）
    """
    # 配置多链参数
    CHAIN_CONFIGS = {
        "Arbitrum": (
            "https://arbiscan.io/token/{contract_address}#code",
            '//*[@id="tab-2"]/text()'
        ),
        "BSC": (
            "https://bscscan.com/token/{contract_address}#code",
            '//*[@id="tab-2"]/text()'
        ),
        "Base": (
            "https://basescan.org/token/{contract_address}#code",
            '//*[@id="tab-2"]/text()'
        )
    }
    REQUEST_DELAY = 2

    try:
        # 执行检查（仅返回地址汇总结果）
        addr_summary_list = batch_check_contracts(
            contract_addresses=contract_addresses,
            chain_configs=CHAIN_CONFIGS,
            delay=REQUEST_DELAY
        )

        # 更新进度为100%
        global_vars["progress_var"].set(100)

        # 显示结果（确保在主线程中更新UI）
        global_vars["result_text"].after(0, display_results, addr_summary_list)
    except Exception as e:
        # 异常处理
        global_vars["result_text"].after(0, lambda: messagebox.showerror("错误", f"检查过程出错：{str(e)}"))
        global_vars["progress_var"].set(0)
    finally:
        # 恢复按钮状态
        global_vars["check_single_btn"].config(state=tk.NORMAL)
        global_vars["check_excel_btn"].config(state=tk.NORMAL)


def on_check_single_address():
    """
    处理单个地址检查按钮点击
    """
    # 获取输入框地址
    address = global_vars["addr_entry"].get().strip()

    if not address:
        messagebox.showwarning("警告", "请输入合约地址！")
        return

    # 重置进度
    global_vars["progress_var"].set(0)

    # 清空结果框
    global_vars["result_text"].delete(1.0, tk.END)
    global_vars["result_text"].insert(tk.END, "🔍 正在检查地址，请稍候...\n")

    # 禁用按钮
    global_vars["check_single_btn"].config(state=tk.DISABLED)
    global_vars["check_excel_btn"].config(state=tk.DISABLED)

    # 启动线程执行检查
    threading.Thread(
        target=start_check_task,
        args=([address],),
        daemon=True
    ).start()


def on_upload_excel():
    """
    处理上传Excel文件按钮点击
    """
    # 选择Excel文件
    file_path = filedialog.askopenfilename(
        title="选择Excel文件",
        filetypes=[("Excel文件", "*.xlsx *.xls"), ("所有文件", "*.*")]
    )

    if not file_path:
        return

    # 读取合约地址
    contract_addresses = read_contracts_from_excel_ui(file_path)
    if not contract_addresses:
        messagebox.showwarning("警告", "未从Excel文件中读取到有效合约地址！")
        return

    # 重置进度
    global_vars["progress_var"].set(0)

    # 清空结果框
    global_vars["result_text"].delete(1.0, tk.END)
    global_vars["result_text"].insert(tk.END, f"🔍 正在检查 {len(contract_addresses)} 个地址，请稍候...\n")

    # 禁用按钮
    global_vars["check_single_btn"].config(state=tk.DISABLED)
    global_vars["check_excel_btn"].config(state=tk.DISABLED)

    # 启动线程执行检查
    threading.Thread(
        target=start_check_task,
        args=(contract_addresses,),
        daemon=True
    ).start()


def on_save_results():
    """
    保存检查结果到Excel
    """
    # 获取结果数据
    addr_summary_list = global_vars["addr_summary_list"]

    if not addr_summary_list:
        messagebox.showwarning("警告", "暂无检查结果可保存！")
        return

    # 获取保存路径
    file_path = filedialog.asksaveasfilename(
        title="保存结果",
        defaultextension=".xlsx",
        filetypes=[("Excel文件", "*.xlsx"), ("所有文件", "*.*")]
    )

    if not file_path:
        return

    # 保存结果
    success, msg = save_results_to_excel(addr_summary_list, file_path)
    if success:
        messagebox.showinfo("成功", msg)
    else:
        messagebox.showerror("错误", msg)


def get_contract_chain(contract_address):
    """
    检查单个合约地址所属的链
    :param contract_address: 智能合约地址
    :return: 合约所属的链名称，如果未找到则返回空字符串
    """
    # 配置多链参数
    CHAIN_CONFIGS = {
        "Arbitrum": (
            "https://arbiscan.io/token/{contract_address}#code",
            '//*[@id="tab-2"]/text()'
        ),
        "BSC": (
            "https://bscscan.com/token/{contract_address}#code",
            '//*[@id="tab-2"]/text()'
        ),
        "Base": (
            "https://basescan.org/token/{contract_address}#code",
            '//*[@id="tab-2"]/text()'
        )
    }
    
    found_chains = []
    for chain_name, (base_url, xpath) in CHAIN_CONFIGS.items():
        result = check_contract_content(base_url, contract_address, xpath)
        if result == 1:
            found_chains.append(chain_name)
    
    # 优先返回Arbitrum或BSC
    for chain in ["Arbitrum", "BSC"]:
        if chain in found_chains:
            return chain
    
    return "" if not found_chains else found_chains[0]


def create_ui():
    """
    创建图形化界面
    """
    # 创建主窗口
    root = tk.Tk()
    root.title("智能合约地址检查工具")
    root.geometry("900x700")
    root.resizable(True, True)

    # 设置样式
    style = ttk.Style(root)
    style.configure("TButton", font=("微软雅黑", 10))
    style.configure("TEntry", font=("微软雅黑", 10))
    style.configure("TLabel", font=("微软雅黑", 10))
    style.configure("TProgressbar", thickness=20)

    # 创建顶部输入区域
    top_frame = ttk.Frame(root, padding="10")
    top_frame.pack(fill=tk.X, expand=False)

    # 单个地址输入
    ttk.Label(top_frame, text="合约地址：").grid(row=0, column=0, padx=5, pady=5, sticky=tk.W)
    addr_entry = ttk.Entry(top_frame, width=60)
    addr_entry.grid(row=0, column=1, padx=5, pady=5)
    global_vars["addr_entry"] = addr_entry  # 保存到全局变量

    check_single_btn = ttk.Button(
        top_frame, text="检查该地址", command=on_check_single_address
    )
    check_single_btn.grid(row=0, column=2, padx=5, pady=5)
    global_vars["check_single_btn"] = check_single_btn  # 保存到全局变量

    # Excel上传
    ttk.Label(top_frame, text="批量检查：").grid(row=1, column=0, padx=5, pady=5, sticky=tk.W)
    check_excel_btn = ttk.Button(
        top_frame, text="上传Excel文件", command=on_upload_excel
    )
    check_excel_btn.grid(row=1, column=1, padx=5, pady=5, sticky=tk.W)
    global_vars["check_excel_btn"] = check_excel_btn  # 保存到全局变量

    # 进度条
    progress_var = tk.DoubleVar()
    progress_bar = ttk.Progressbar(
        top_frame, variable=progress_var, maximum=100, style="TProgressbar"
    )
    progress_bar.grid(row=2, column=0, columnspan=3, padx=5, pady=10, sticky=tk.EW)
    global_vars["progress_var"] = progress_var  # 保存到全局变量

    # 结果显示区域
    middle_frame = ttk.Frame(root, padding="10")
    middle_frame.pack(fill=tk.BOTH, expand=True)

    ttk.Label(middle_frame, text="检查结果：").pack(anchor=tk.W)
    result_text = scrolledtext.ScrolledText(
        middle_frame, width=100, height=30, font=("微软雅黑", 10)
    )
    result_text.pack(fill=tk.BOTH, expand=True)
    global_vars["result_text"] = result_text  # 保存到全局变量

    # 底部按钮区域
    bottom_frame = ttk.Frame(root, padding="10")
    bottom_frame.pack(fill=tk.X, expand=False)

    save_btn = ttk.Button(
        bottom_frame, text="保存结果到Excel", command=on_save_results,
        state=tk.DISABLED
    )
    save_btn.pack(side=tk.RIGHT, padx=5, pady=5)
    global_vars["save_btn"] = save_btn  # 保存到全局变量

    # 运行主循环
    root.mainloop()


if __name__ == "__main__":
    # 启动图形化界面
    create_ui()