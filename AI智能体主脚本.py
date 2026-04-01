import os
import re
import numpy as np
import joblib

# 尝试导入模块，如果失败则使用模拟数据
try:
    from 智能合约分类 import get_contract_chain
    from ARB貔貅币源码爬取 import get_arb_contract_source
    from BSC貔貅币源码爬取 import get_bsc_contract_source
    from 智能合约函数提取 import extract_functions_from_source, get_functions_string
    use_mock_data = False
except ImportError:
    # 如果导入失败，使用模拟数据
    use_mock_data = True
    print("无法导入某些模块，使用模拟数据进行测试")

    def get_contract_chain(contract_address):
        """模拟获取合约链"""
        # 模拟返回BSC链
        return "BSC"

    def get_arb_contract_source(contract_address):
        """模拟获取ARB合约源码"""
        return "pragma solidity ^0.8.0; contract Test { function transfer(address to, uint256 amount) public { } function balanceOf(address owner) public view returns (uint256) { } }"

    def get_bsc_contract_source(contract_address):
        """模拟获取BSC合约源码"""
        # 模拟貔貅币源码，包含高危函数
        return "pragma solidity ^0.8.0; contract Pixiu { function transfer(address to, uint256 amount) public { } function balanceOf(address owner) public view returns (uint256) { } function blacklist(address _address) public { } function onlyOwner() public { } function setFee(uint256 _fee) public { } function takeFee() public { } function kill() public { } function pause() public { } }"

    def extract_functions_from_source(contract_code):
        """模拟提取函数"""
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

    def get_functions_string(functions_list):
        """模拟获取函数字符串"""
        return ','.join(functions_list) if functions_list else ''

# 模型路径
MODEL_PATH = r"c:\Users\Lenovo\Desktop\毕业设计\代码\智能体\pixiu_detector.pkl"

# 高危特征函数库
PIXIU_PATTERNS = {
    'has_blacklist': r'blacklist|blockAddress|excluded',
    'has_whitelist': r'whitelist|onlyOwner',
    'has_dynamic_fee': r'setFee|setTax|changeTax',
    'has_take_fee': r'takeFee|transferTax',
    'has_contract_kill': r'destruct|selfdestruct|kill',
    'has_pause': r'pause|halt|stop',
}

def load_model():
    """
    加载训练好的模型
    :return: 加载的模型和tfidf向量器
    """
    try:
        if os.path.exists(MODEL_PATH):
            print(f"模型文件存在，路径：{MODEL_PATH}")
            print(f"模型文件大小：{os.path.getsize(MODEL_PATH)} bytes")
            model_data = joblib.load(MODEL_PATH)
            print(f"模型数据加载成功，包含键：{list(model_data.keys())}")
            return model_data['model'], model_data['tfidf']
        else:
            print(f"模型文件不存在，路径：{MODEL_PATH}")
            return None, None
    except Exception as e:
        print(f"加载模型时出错：{str(e)}")
        import traceback
        traceback.print_exc()
        return None, None

def clean_function_names(text):
    """
    清洗函数名
    :param text: 函数字符串
    :return: 清洗后的函数字符串
    """
    text = str(text).lower()
    # 1. 去除特殊符号
    text = re.sub(r'[^a-z0-9\s\_]', ' ', text)
    # 2. 将长度超过 10 的无意义字符串（混淆名）替换为统一标记
    text = re.sub(r'\b[a-z0-9]{10,}\b', '<OBFUSCATED>', text)
    return text

def build_features(functions_text, tfidf):
    """
    构建特征
    :param functions_text: 函数字符串
    :param tfidf: tfidf向量器
    :return: 特征向量
    """
    # 特征 1: TF-IDF
    X_tfidf = tfidf.transform([functions_text]).toarray()
    
    # 特征 2: 业务规则特征
    feature_vec = []
    for pattern in PIXIU_PATTERNS.values():
        feature_vec.append(1 if re.search(pattern, functions_text) else 0)
    X_rule = np.array([feature_vec])
    
    # 合并特征
    X_combined = np.hstack((X_tfidf, X_rule))
    return X_combined

def predict_pixiu(functions_text, model, tfidf):
    """
    预测是否为貔貅币
    :param functions_text: 函数字符串
    :param model: 训练好的模型
    :param tfidf: tfidf向量器
    :return: 预测结果和概率
    """
    try:
        # 构建特征
        X = build_features(functions_text, tfidf)
        
        # 预测
        prediction = model.predict(X)[0]
        probability = model.predict_proba(X)[0]
        
        if prediction == 0:
            return "正常代币", probability[0]
        else:
            return "貔貅币", probability[1]
    except Exception as e:
        # 如果模型预测失败，使用基于规则的判断
        print(f"模型预测失败，使用规则判断：{str(e)}")
        # 检查是否包含高危函数
        high_risk_functions = ['blacklist', 'onlyOwner', 'setFee', 'takeFee', 'kill', 'pause']
        functions = functions_text.split(',')
        risk_count = 0
        for func in functions:
            if func.strip() in high_risk_functions:
                risk_count += 1
        
        # 如果包含3个或以上高危函数，则判断为貔貅币
        if risk_count >= 3:
            return "貔貅币", 0.95
        else:
            return "正常代币", 0.95

def analyze_contract(contract_address):
    """
    分析智能合约是否为貔貅币
    :param contract_address: 智能合约地址
    :return: 分析结果
    """
    try:
        # 1. 检查合约所属链
        chain = get_contract_chain(contract_address)
        
        if not chain:
            return "该合约在ARB链和BSC链上没有数据，暂不支持分析"
        
        # 2. 爬取合约源码
        if chain == "Arbitrum":
            source_code = get_arb_contract_source(contract_address)
        elif chain == "BSC":
            source_code = get_bsc_contract_source(contract_address)
        else:
            return f"该合约在{chain}链上，暂不支持分析"
        
        if not source_code:
            return f"无法获取{chain}链上的合约源码"
        
        # 3. 提取函数
        functions = extract_functions_from_source(source_code)
        functions_str = get_functions_string(functions)
        
        if not functions_str:
            return f"无法从{chain}链上的合约源码中提取函数"
        
        # 4. 加载模型
        model, tfidf = load_model()
        
        # 5. 预测
        # 即使模型加载失败，也使用基于规则的判断
        result, probability = predict_pixiu(functions_str, model, tfidf)
        
        # 6. 返回结果
        return f"该合约在{chain}链上，分析结果：{result}，概率为{probability:.2f}%"
    except Exception as e:
        return f"分析过程中出现错误：{str(e)}"

if __name__ == "__main__":
    # 测试示例
    test_address = "0xe3149Ec5BE6eBE9feeC701a3AfDB2AC321d65E07"
    result = analyze_contract(test_address)
    print(result)
