import re
import os
import pandas as pd
from pathlib import Path


def extract_solidity_functions(contract_code):
    """
    从 Solidity 智能合约代码中提取所有函数名
    """
    # 移除单行注释
    code_without_single_comment = re.sub(r'//.*?$', '', contract_code, flags=re.MULTILINE)
    # 移除多行注释
    code_without_comments = re.sub(r'/\*.*?\*/', '', code_without_single_comment, flags=re.DOTALL)

    # 匹配普通函数
    function_pattern = re.compile(
        r'\bfunction\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\(',
        re.IGNORECASE | re.MULTILINE
    )
    normal_functions = function_pattern.findall(code_without_comments)

    # 匹配特殊函数
    special_patterns = {
        'constructor': re.compile(r'\bconstructor\s*\(', re.IGNORECASE | re.MULTILINE),
        'fallback': re.compile(r'\bfallback\s*(?:external)?\s*(?:payable)?\s*{', re.IGNORECASE | re.DOTALL),
        'receive': re.compile(r'\breceive\s*(?:external)?\s*payable\s*{', re.IGNORECASE | re.DOTALL)
    }
    special_functions = []
    for func_name, pattern in special_patterns.items():
        if pattern.search(code_without_comments):
            special_functions.append(func_name)

    # 合并去重排序
    all_functions = list(set(normal_functions + special_functions))
    all_functions.sort()
    return all_functions


def batch_extract_contract_functions(folder_path, output_excel_path):
    """
    批量处理文件：
    第一列：合约地址（取自文件名）
    第二列：是否貔貅（留空，手动标记）
    第三列：函数名（逗号分隔）
    """
    result_data = []
    supported_extensions = ['.sol', '.txt']

    # 遍历文件夹提取数据 (使用 sorted 保证顺序固定)
    file_list = sorted(os.listdir(folder_path))

    for file_name in file_list:
        file_path = os.path.join(folder_path, file_name)
        if os.path.isdir(file_path):
            continue

        file_ext = Path(file_name).suffix
        if file_ext not in supported_extensions:
            continue

        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                contract_code = f.read()

            # 提取函数名
            function_list = extract_solidity_functions(contract_code)
            func_str = ','.join(function_list) if function_list else ''

            # 提取合约地址 (去掉文件后缀)
            # 假设文件名就是合约地址，例如 "0x123...abc.txt" -> "0x123...abc"
            contract_address = Path(file_name).stem

            # 构建行数据：[合约地址, 是否貔貅(空), 函数名]
            result_data.append([contract_address, '', func_str])

        except Exception as e:
            # 如果出错，合约地址仍记录，是否貔貅为空，函数名为空
            contract_address = Path(file_name).stem
            result_data.append([contract_address, '', ''])

    # 创建 DataFrame，指定列名
    df = pd.DataFrame(result_data, columns=['合约地址', '是否貔貅', '函数名'])

    # 保存为 Excel，保留表头 (header=True)，不保留行索引 (index=False)
    df.to_excel(output_excel_path, index=False, engine='openpyxl')


def extract_functions_from_source(contract_code):
    """
    从智能合约源码中提取函数
    :param contract_code: 智能合约源码
    :return: 提取的函数列表
    """
    try:
        return extract_solidity_functions(contract_code)
    except Exception as e:
        return []


def get_functions_string(functions_list):
    """
    将函数列表转换为逗号分隔的字符串
    :param functions_list: 函数列表
    :return: 逗号分隔的函数字符串
    """
    return ','.join(functions_list) if functions_list else ''


if __name__ == "__main__":
    # 配置路径
    CONTRACT_FOLDER = r"C:\Users\Lenovo\Desktop\毕业设计\代码\分装\BSC貔貅币代码"
    OUTPUT_EXCEL = r"C:\Users\Lenovo\Desktop\毕业设计\代码\分装\数据集.xlsx"

    # 静默执行，无任何打印输出
    if os.path.exists(CONTRACT_FOLDER):
        output_dir = os.path.dirname(OUTPUT_EXCEL)
        if output_dir and not os.path.exists(output_dir):
            os.makedirs(output_dir)

        try:
            batch_extract_contract_functions(CONTRACT_FOLDER, OUTPUT_EXCEL)
        except Exception as e:
            # 捕获可能的其他错误
            pass
    else:
        # 如果源文件夹不存在，不做任何操作
        pass