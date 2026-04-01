import os
import time
import random
import re
import json
import pyperclip
import pandas as pd
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, ElementClickInterceptedException, \
    WebDriverException
from selenium.webdriver.common.action_chains import ActionChains

# ================= 配置区域 (BSC 链) =================
# 输入文件路径 (建议新建一个 BSC 的地址列表 Excel)
INPUT_EXCEL = r"C:\Users\Lenovo\Desktop\毕业设计\代码\分装\BSC貔貅币地址.xlsx"

# 输出路径 (已调整为 BSC 相关文件夹，请确保文件夹存在或代码会自动创建)
OUTPUT_SOURCE_FOLDER = r"C:\Users\Lenovo\Desktop\毕业设计\代码\分装\BSC貔貅币代码"
OUTPUT_MISSING_EXCEL = r"C:\Users\Lenovo\Desktop\毕业设计\代码\分装\BSC未开源代币列表.xlsx"

# ChromeDriver 路径 (保持不变)
CHROME_DRIVER_PATH = r"C:\Users\Lenovo\Desktop\毕业设计\代码\分装\chromedriver.exe"

# 【关键修改】BSCScan 域名
BASE_URL = "https://bscscan.com"
HEADLESS_MODE = False  # 建议 False，方便处理 Cloudflare

# 创建输出目录
Path(OUTPUT_SOURCE_FOLDER).mkdir(parents=True, exist_ok=True)
Path(OUTPUT_MISSING_EXCEL).parent.mkdir(parents=True, exist_ok=True)


def is_driver_alive(driver):
    """检查 driver 是否可用"""
    if driver is None:
        return False
    try:
        driver.current_url
        return True
    except Exception:
        return False


def init_driver():
    if not os.path.exists(CHROME_DRIVER_PATH):
        service = Service()
    else:
        service = Service(executable_path=CHROME_DRIVER_PATH)

    options = Options()
    if HEADLESS_MODE:
        options.add_argument("--headless=new")

    options.add_experimental_option('excludeSwitches', ['enable-automation'])
    options.add_experimental_option('useAutomationExtension', False)
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-site-isolation-trials")

    # 禁用图片加载以加快速度
    prefs = {"profile.managed_default_content_settings.images": 2}
    options.add_experimental_option("prefs", prefs)

    try:
        driver = webdriver.Chrome(service=service, options=options)
        driver.execute_cdp_cmd('Network.enable', {})
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        print("✅ 浏览器启动成功")
        return driver
    except Exception as e:
        print(f"❌ 启动失败：{e}")
        return None


def extract_code_from_json(json_str):
    """
    从 JSON 格式的多文件源码中提取所有 Solidity 代码并拼接
    """
    try:
        data = json.loads(json_str)
        sources = {}

        if "sources" in data:
            sources = data["sources"]
        elif isinstance(data, dict) and all(isinstance(v, dict) and "content" in v for v in data.values()):
            sources = data
        else:
            return None

        if len(sources) == 0:
            return None

        all_content = ""
        file_count = 0

        for file_name, file_info in sources.items():
            content = file_info.get("content", "")
            if content and "pragma solidity" in content:
                all_content += f"\n// ================= File: {file_name} =================\n"
                all_content += content + "\n"
                file_count += 1

        print(f"(解析到 {file_count} 个文件)", end="", flush=True)
        return all_content if all_content else None
    except Exception as e:
        return None


def check_and_copy_smart(driver, address, max_retries=2):
    """
    【核心逻辑：点击复制 + 剪贴板读取】
    适配 BSCScan 的页面结构
    """
    # 【关键修改】BSCScan 的地址页面路径通常是 /address/xxx#code
    url = f"{BASE_URL}/address/{address}#code"
    retry_count = 0

    while retry_count <= max_retries:
        try:
            if not is_driver_alive(driver):
                return None, "driver_dead"

            # --- 1. 页面加载 ---
            driver.set_page_load_timeout(20)
            driver.get(url)
            driver.set_page_load_timeout(300)
            time.sleep(random.uniform(2, 4))

            # Cloudflare 检查
            if "Just a moment..." in driver.page_source:
                print("\n   🛡️ 遇到 Cloudflare，等待手动验证...", flush=True)
                for _ in range(60):
                    time.sleep(1)
                    if "Just a moment..." not in driver.page_source: break
                else:
                    return None, "cloudflare_timeout"

            # 检查未开源 (BSCScan 的提示语可能略有不同，但通常包含 Not Verified)
            if "Contract Source Code Not Verified" in driver.page_source or "Verify and Publish" in driver.page_source:
                return None, "unverified"

            # --- 2. 寻找复制按钮 ---
            # BSCScan 的按钮选择器通常与 Arbiscan 类似，但也可能有细微差别
            copy_btn = None
            selectors = [
                "a[title='Copy source code to clipboard']",
                "a[title='Copy Source Code to Clipboard']", # 大小写敏感
                ".js-clipboard[onclick*='copySourceCodeBtn']",
                "i.fa-copy",
                "button.btn-copy",
                "[data-clipboard-target]",
                "#copy-button" # BSC 有时用 ID
            ]

            for selector in selectors:
                els = driver.find_elements(By.CSS_SELECTOR, selector)
                for el in els:
                    if el.is_displayed():
                        if el.tag_name == 'i':
                            try:
                                copy_btn = el.find_element(By.XPATH, "..")
                            except:
                                continue
                        else:
                            copy_btn = el
                        if copy_btn: break
                if copy_btn: break

            # 如果没找到，滚动后再试
            if not copy_btn:
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(1)
                driver.execute_script("window.scrollTo(0, 0);")
                time.sleep(1)
                for selector in selectors:
                    els = driver.find_elements(By.CSS_SELECTOR, selector)
                    for el in els:
                        if el.is_displayed():
                            if el.tag_name == 'i':
                                try:
                                    copy_btn = el.find_element(By.XPATH, "..")
                                except:
                                    continue
                            else:
                                copy_btn = el
                            if copy_btn: break
                    if copy_btn: break

            if not copy_btn:
                return None, "btn_not_found"

            # --- 3. 【关键】剪贴板预清洗与标记 ---
            marker = f"__BSC_MARKER_{address}__"
            pyperclip.copy(marker)
            time.sleep(0.2)

            # --- 4. 执行点击 (JS + ActionChains) ---
            try:
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", copy_btn)
                time.sleep(0.5)
                driver.execute_script("arguments[0].click();", copy_btn)

                actions = ActionChains(driver)
                actions.move_to_element(copy_btn).pause(0.3).click(copy_btn).perform()

            except Exception as click_err:
                driver.execute_script("""
                    var element = arguments[0];
                    var event = new MouseEvent('click', {bubbles: true, cancelable: true, view: window});
                    element.dispatchEvent(event);
                """, copy_btn)

            # --- 5. 【关键】轮询等待并验证剪贴板内容 ---
            max_wait = 6
            interval = 0.5
            elapsed = 0
            valid_code = None

            while elapsed < max_wait:
                time.sleep(interval)
                current_clip = pyperclip.paste()

                # 检查点 A: 剪贴板内容变了吗？
                if current_clip == marker:
                    elapsed += interval
                    continue

                # 检查点 B: 内容长度合理吗？
                if len(current_clip) < 200:
                    elapsed += interval
                    continue

                # 检查点 C: 【防污染核心】是否包含 Python 脚本特征？
                python_keywords = [
                    "def check_and_copy_smart",
                    "import pyperclip",
                    "from selenium",
                    "def main()",
                    "driver = webdriver",
                    "is_driver_alive",
                    "extract_code_from_json"
                ]
                is_python_script = any(kw in current_clip for kw in python_keywords)

                if is_python_script:
                    print(f"\n   ⚠️ 警告：检测到剪贴板内容为 Python 脚本！已丢弃。", flush=True)
                    return None, "error_clipboard_polluted"

                # 检查点 D: 智能识别代码类型
                content_stripped = current_clip.strip()

                # 情况 1: JSON 格式 (多文件)
                if content_stripped.startswith('{'):
                    extracted = extract_code_from_json(content_stripped)
                    if extracted:
                        valid_code = extracted
                        break
                    elapsed += interval
                    continue

                # 情况 2: 纯文本格式
                if "pragma solidity" in content_stripped or "contract " in content_stripped:
                    valid_code = content_stripped
                    break

                elapsed += interval

            # --- 6. 结果处理 ---
            if valid_code:
                return valid_code, "success"

            # 最终检查
            final_check = pyperclip.paste()
            if any(kw in final_check for kw in python_keywords):
                return None, "error_clipboard_polluted"

            if retry_count < max_retries:
                retry_count += 1
                print(f"(重试 {retry_count}/{max_retries}...)", end="", flush=True)
                time.sleep(2)
                continue

            return None, "copy_failed_or_invalid"

        except TimeoutException:
            if retry_count < max_retries:
                retry_count += 1
                continue
            return None, "timeout"
        except Exception as e:
            err_msg = str(e)
            if "cannot access" in err_msg or "closed" in err_msg:
                return None, f"driver_error:{err_msg}"
            return None, f"error:{err_msg}"

    return None, "max_retries_exceeded"


def main():
    # 1. 读取 Excel 输入
    if not os.path.exists(INPUT_EXCEL):
        print(f"❌ 错误：找不到输入文件 {INPUT_EXCEL}")
        print("💡 提示：请确保已创建 BSC 代币地址的 Excel 文件")
        return

    try:
        df = pd.read_excel(INPUT_EXCEL)
        cols = df.columns.tolist()
        if len(cols) < 2:
            print("❌ Excel 至少需要两列 (代币名, 合约地址)")
            return

        col_name = cols[0]
        col_addr = cols[1]

        tokens = []
        for _, row in df.iterrows():
            name = str(row[col_name]).strip()
            addr = str(row[col_addr]).strip()
            if addr.startswith('0x') and len(addr) == 42:
                tokens.append({'name': name, 'address': addr})

        print(f"✅ 已加载 {len(tokens)} 个 BSC 代币任务")
    except Exception as e:
        print(f"❌ 读取 Excel 失败：{e}")
        return

    driver = None
    success_count = 0
    failed_list = []

    print(f"\n🎯 任务启动：处理 BSC 链指定列表中的代币")
    print(f"🌐 目标网站：{BASE_URL}")
    print(f"📂 源码保存目录：{OUTPUT_SOURCE_FOLDER}")
    print(f"📄 失败列表将保存至：{OUTPUT_MISSING_EXCEL}")
    print("-" * 50)

    try:
        driver = init_driver()
        if not driver:
            print("❌ 无法启动浏览器，程序退出")
            return

        print(f"🚀 开始处理 {len(tokens)} 个代币...\n")

        for i, token in enumerate(tokens):
            addr = token['address']
            name = token['name']

            # 检查 driver 存活
            if not is_driver_alive(driver):
                print("\n⚠️ 检测到 Driver 失效，正在重启...", flush=True)
                if driver:
                    try:
                        driver.quit()
                    except:
                        pass
                driver = init_driver()
                if not driver:
                    print("❌ 无法重新启动 Driver，任务终止")
                    break
                time.sleep(3)

            # 检查是否已存在
            existing_file = os.path.join(OUTPUT_SOURCE_FOLDER, f"{addr}.txt")
            if os.path.exists(existing_file):
                if os.path.getsize(existing_file) > 500:
                    print(f"[{i + 1}/{len(tokens)}] ⏭️ 跳过 {name} (已存在)", flush=True)
                    success_count += 1
                    continue
                else:
                    os.remove(existing_file)

            print(f"[{i + 1}/{len(tokens)}] {name} ({addr[:10]}...)", end=" ", flush=True)

            try:
                code, status = check_and_copy_smart(driver, addr)
            except Exception as e:
                code, status = None, f"uncaptured_error:{str(e)}"

            if code:
                path = os.path.join(OUTPUT_SOURCE_FOLDER, f"{addr}.txt")
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(code)
                success_count += 1
                print("✅ 成功", flush=True)

            else:
                failed_list.append([name, addr, status])
                short_status = status if len(status) < 30 else status[:30] + "..."
                print(f"❌ 失败 ({short_status})", flush=True)

                if "cannot access" in status or "closed" in status or "driver_dead" in status:
                    print("   ⚠️ 检测到驱动级错误，准备重启...", flush=True)
                    if driver:
                        try:
                            driver.quit()
                        except:
                            pass
                    driver = init_driver()
                    if not driver:
                        print("❌ 重启失败，终止任务")
                        break
                    time.sleep(3)

            time.sleep(random.uniform(1.5, 3.0))

            if (i + 1) % 15 == 0:
                print(f"\n🔄 周期性重启浏览器 (进度: {i + 1}/{len(tokens)})...")
                if driver:
                    try:
                        driver.quit()
                    except:
                        pass
                driver = init_driver()
                if not driver:
                    print("❌ 重启失败，终止任务")
                    break
                time.sleep(3)

        if failed_list:
            df_fail = pd.DataFrame(failed_list, columns=['代币名', '合约地址', '失败原因'])
            df_fail.to_excel(OUTPUT_MISSING_EXCEL, index=False, engine='openpyxl')
            print(f"\n📄 失败列表已保存至：{OUTPUT_MISSING_EXCEL}")

        print(f"\n{'=' * 60}")
        print(f"🎉 BSC 任务完成报告")
        print(f"{'=' * 60}")
        print(f"📥 处理总数：{len(tokens)}")
        print(f"✅ 成功保存：{success_count}")
        print(f"❌ 失败总数：{len(failed_list)}")
        print(f"{'=' * 60}")

    except KeyboardInterrupt:
        print("\n⛔ 用户中断")
    except Exception as e:
        print(f"\n💥 主程序异常：{e}")
        import traceback
        traceback.print_exc()
    finally:
        if driver:
            try:
                driver.quit()
            except:
                pass


def get_bsc_contract_source(address):
    """
    爬取单个BSC链智能合约的源码
    :param address: 智能合约地址
    :return: 智能合约源码，如果爬取失败则返回None
    """
    driver = None
    try:
        driver = init_driver()
        if not driver:
            return None
        
        code, status = check_and_copy_smart(driver, address)
        if code:
            return code
        else:
            return None
    except Exception as e:
        return None
    finally:
        if driver:
            try:
                driver.quit()
            except:
                pass


if __name__ == "__main__":
    main()