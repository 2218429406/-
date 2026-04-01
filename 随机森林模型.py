import pandas as pd
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, confusion_matrix
import re
import joblib

# --- 1. 配置区 ---
EXCEL_PATH = r"C:\Users\Lenovo\Desktop\毕业设计\代码\数据\训练集.xlsx"
TEST_EXCEL_PATH = r"C:\Users\Lenovo\Desktop\毕业设计\代码\数据\测试集.xlsx"
MODEL_SAVE_PATH = r"C:\Users\Lenovo\Desktop\毕业设计\代码\数据\pixiu_detector.pkl"

# --- 2. 定义高危特征函数库 ---
PIXIU_PATTERNS = {
    'has_blacklist': r'blacklist|blockAddress|excluded',
    'has_whitelist': r'whitelist|onlyOwner',
    'has_dynamic_fee': r'setFee|setTax|changeTax',
    'has_take_fee': r'takeFee|transferTax',
    'has_contract_kill': r'destruct|selfdestruct|kill',
    'has_pause': r'pause|halt|stop',
}


def load_data(file_path):
    """加载并清洗数据"""
    try:
        df = pd.read_excel(file_path)

        # 标准化列名
        if '合约地址' in df.columns:
            df.columns = ['Address', 'Label', 'Functions']

        # 如果列名已经是英文，或者需要其他映射，请调整这里

        # --- 特征清洗关键点 ---
        def clean_function_names(text):
            text = str(text).lower()
            # 1. 去除特殊符号
            text = re.sub(r'[^a-z0-9\s\_]', ' ', text)
            # 2. 将长度超过 10 的无意义字符串（混淆名）替换为统一标记
            text = re.sub(r'\b[a-z0-9]{10,}\b', '<OBFUSCATED>', text)
            return text

        df['Functions'] = df['Functions'].astype(str).apply(clean_function_names)
        df = df[df['Functions'] != 'nan']
        print(f"✅ 数据加载成功！共 {len(df)} 条合约数据。")
        return df
    except Exception as e:
        print(f"❌ 数据加载失败: {e}")
        return None


def build_features(df):
    """
    构建混合特征：
    1. TF-IDF 特征（通用文本特征）
    2. 规则匹配特征（高危关键词 One-Hot）
    """
    functions_text = df['Functions']
    labels = df['Label']

    # --- 特征 1: TF-IDF ---
    tfidf = TfidfVectorizer(max_features=500, ngram_range=(1, 2))
    X_tfidf = tfidf.fit_transform(functions_text).toarray()

    # --- 特征 2: 业务规则特征 ---
    rule_features = []
    for _, row in df.iterrows():
        func_str = row['Functions']
        feature_vec = []
        for pattern in PIXIU_PATTERNS.values():
            feature_vec.append(1 if re.search(pattern, func_str) else 0)
        rule_features.append(feature_vec)

    X_rule = np.array(rule_features)

    # --- 合并特征 ---
    X_combined = np.hstack((X_tfidf, X_rule))
    feature_names = list(tfidf.get_feature_names_out()) + list(PIXIU_PATTERNS.keys())

    return X_combined, labels, feature_names, tfidf


def train_model(X, y, feature_names):
    """训练模型"""
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)

    model = RandomForestClassifier(n_estimators=100, random_state=42, class_weight='balanced', n_jobs=-1)
    model.fit(X_train, y_train)

    # --- 训练集评估 ---
    y_train_pred = model.predict(X_train)
    print(f"\n--- 模型在训练集上的表现 (用于对比) ---")
    print(classification_report(y_train, y_train_pred, target_names=['正常币', '貔貅币']))

    # --- 保存模型 ---
    joblib.dump({'model': model, 'feature_names': feature_names, 'tfidf': tfidf}, MODEL_SAVE_PATH)
    print(f"\n✅ 模型已保存至: {MODEL_SAVE_PATH}")
    return model


def evaluate_model(model, test_df, tfidf):
    """使用测试集评估模型"""
    print("\n" + "=" * 60)
    print("🚀 开始评估测试集")
    print("=" * 60)

    # 1. 特征提取
    test_functions_text = test_df['Functions']
    X_test_tfidf = tfidf.transform(test_functions_text).toarray()

    # 构建规则特征
    X_test_rule = []
    for _, row in test_df.iterrows():
        func_str = row['Functions']
        feature_vec = [1 if re.search(pattern, func_str) else 0 for pattern in PIXIU_PATTERNS.values()]
        X_test_rule.append(feature_vec)
    X_test_rule = np.array(X_test_rule)
    X_test_combined = np.hstack((X_test_tfidf, X_test_rule))

    # 2. 预测
    y_test_true = test_df['Label']
    y_test_pred = model.predict(X_test_combined)
    # 获取概率：[:, 0] 是正常币概率，[:, 1] 是貔貅币概率
    y_test_proba = model.predict_proba(X_test_combined)

    # 3. 输出结果
    print("\n📋 测试集评估报告:")
    print(classification_report(y_test_true, y_test_pred, target_names=['正常币 (0)', '貔貅币 (1)']))

    print("\n📊 混淆矩阵:")
    print(confusion_matrix(y_test_true, y_test_pred))

    # 4. 展示部分预测（关键修改在这里）
    print("\n🔍 测试集预测展示 (前10个):")
    for i in range(min(10, len(test_df))):
        addr = test_df.iloc[i]['Address']

        # --- 格式化输出逻辑 ---
        # 如果预测为 0 (正常币)，输出正常币的概率；如果预测为 1 (貔貅)，输出貔貅的概率
        if y_test_pred[i] == 0:
            prob_percent = y_test_proba[i, 0] * 100  # 正常币概率转百分比
            print(f"地址: {addr[:10]}... | 结果: 检测为正常代币，概率为 {prob_percent:.1f}%")
        else:
            prob_percent = y_test_proba[i, 1] * 100  # 貔貅币概率转百分比
            print(f"地址: {addr[:10]}... | 结果: 检测为貔貅币，概率为 {prob_percent:.1f}%")

    return y_test_pred


# --- 主程序 ---
if __name__ == "__main__":
    # --- 训练阶段 ---
    train_df = load_data(EXCEL_PATH)
    if train_df is None:
        exit()

    X_train, y_train, feature_names, tfidf = build_features(train_df)
    model = train_model(X_train, y_train, feature_names)

    # --- 测试/评估阶段 ---
    test_df = load_data(TEST_EXCEL_PATH)
    if test_df is not None:
        evaluate_model(model, test_df, tfidf)
    else:
        print("❌ 无法加载测试集，跳过评估。")