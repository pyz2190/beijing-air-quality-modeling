# 北京空气质量时空混合建模与“气象归一化”归因预警系统

> **《统计分析与建模》2026 期末项目** ｜ 环境气候统计 · 时空混合效应 · 气象归一化 · 序次与代价敏感预警
>
> **🤖 致 AI Agent（Claude Code / Antigravity / Cursor / Codex 等）**：如需在本地一键启动、健康检查并打开 Web 原型系统，请直接阅读 **[AGENT_GUIDE.md](./AGENT_GUIDE.md)**。

## 1. 项目简介

城市细颗粒物（$\text{PM}_{2.5}$）浓度受**人为排放**与**气象扩散条件**（风向、风速、相对湿度、气压、季节逆温）深度耦合，同时多站点观测面板天然存在**站点空间异质性**与**强时间自相关**。本项目基于 **UCI Beijing Multi-Site Air-Quality Dataset（2013–2017，12 个国控监测站，CC BY 4.0 合规开源）**，构建了一套“**回归归因 + 气象归一化 + 次日序次预警 + 代价敏感决策 + 交互式原型系统**”全链路统计分析与建模方案。

### 核心统计亮点与实证发现
1. **经典假设违背诊断**：诊断并解决了原始 $\text{PM}_{2.5}$ 强右偏（偏度 $1.87 \to -0.26$）、露点共线性（最大 VIF 由 $127.1 \to 7.15$）、空间异质性（ANOVA $F = 22.42, p < 10^{-45}$）及强时间自相关（OLS 残差 $\text{DW} = 1.18, \hat{\rho} = 0.41$；经 Prais-Winsten AR(1) 校正后 $\text{DW} = 1.87, \text{ACF}_1 = 0.067$）。
2. **三层回归基准对照（零泄漏跨年度测试 2016.03–2017.02）**：**广义加性模型 GAM（样条 + 风向风速二维张量积 + Duan Smearing 纠偏）**在原始空间取得 $R^2 = 0.6742$（$\text{MAE} = 26.78\ \mu\text{g/m}^3$，较 OLS 的 AIC 骤降 $1158.9$），同时显著超越黑盒随机森林（$R^2 = 0.5615$）与梯度提升树（$R^2 = 0.5833$），验证了统计模型在跨年外推与结构可解释性上的独特优势。
3. **“气象归一化”真实减排剥离**：原始观测月均趋势因天气剧烈波动而不显著（Theil-Sen $-3.22\ \mu\text{g/m}^3/\text{年}, p = 0.244$）；经 GAM 气象归一化剥离天气噪声后，提取出高度显著的真实人为减排趋势（$-5.81\ \mu\text{g/m}^3/\text{年}, p = 7.10 \times 10^{-5}$），并定量证实 2016–2017 年观测浓度反弹主要源于不利静稳气象扰动（$+3.13\ \mu\text{g/m}^3$），而非减排倒退（与 Zhang et al., 2017 *Proc. R. Soc. A* 顶刊结论高度一致）。
4. **次日重污染预警与 4 级序次分类**：**GAM-Logit** 取得最高 $\text{ROC-AUC} = 0.9214$ 与近乎完美的概率校准（校准斜率 $1.017$）；正式 **Brant 平行线检验**（全局 $\text{LRT} = 1248.9, p < 10^{-240}$）拒绝比例优势假设后升级为多项 Logistic（$\text{Macro-AUC} = 0.7837$）；基于非对称损失比 $r = C_{\text{FN}}/C_{\text{FP}} = 5$ 的贝叶斯最优阈值 $p^* = 0.167$，使重污染召回率由 $46.1\%$ 跃升至 $83.4\%$，期望社会总损失降低 **$41.0\%$**。

---

## 2. 项目目录结构

```text
beijing-air-quality-modeling/
├── README.md                          # 项目说明文档
├── AGENT_GUIDE.md                     # 给 AI Agent 的本地启动、打开与复现操作指南
├── requirements.txt                   # Python 依赖清单
├── .streamlit/config.toml             # 观测台浅色主题配置
├── data/                              # 完整开源数据（总计 7.94 MB，严格 <= 10 MB）
│   ├── README_DATA.md                 # 数据来源、许可协议与字段字典
│   ├── stations_metadata.csv          # 北京 12 个国控监测站经纬度与功能区元数据
│   ├── beijing_daily_panel_raw.csv    # 原始日尺度面板（17,532 行，保留原始缺失值）
│   └── beijing_daily_modeling.csv     # 清洗与无泄漏特征工程后的完整建模面板
├── code/                              # 完整可复现源代码
│   ├── 01_data_prep.py                # 数据下载/加载、日尺度聚合、无泄漏插补与特征工程
│   ├── 02_eda_diagnostics.py          # 探索性统计、空间检验、VIF 与时间自相关诊断
│   ├── 03_regression_models.py        # OLS/Ridge/LASSO/GAM/LMM/LMM+AR(1)/RF/HGBR + 气象归一化
│   ├── 04_classification_models.py    # Logistic/LDA/QDA/GAM-Logit/Ordinal+Brant/MNLogit + 代价优化
│   ├── 05_generate_figures.py         # 10 张 300 DPI 中文出版级图表生成
│   ├── 06_build_report.py             # 自动生成 Word (.docx) 与 PDF 项目报告
│   ├── 07_build_ppt.py                # 自动生成 16 页 16:9 答辩 PPT (.pptx)
│   ├── run_all.py                     # 一键复现全流程脚本
│   └── app.py                         # Streamlit 交互式原型系统（IQAir/AQICN/OpenAQ 风格）
├── outputs/
│   ├── figures/                       # 10 张高分辨率统计图表
│   ├── metrics/                       # 所有模型评估指标、假设检验与系数结果 (CSV/JSON)
│   └── models/                        # 离线预训练推理资产 (.joblib)
├── report/                            # 项目报告（Word + PDF）
├── ppt/                               # 现场答辩演示文稿（PPTX）
└── 北京空气质量时空混合建模与气象归一化归因预警系统_期末提交.zip  # Canvas 规范打包提交版
```

---

## 3. 快速运行指南（人类与 AI Agent 通用）

> 仓库已预置 `outputs/models/*.joblib` 与 `outputs/metrics/*`，克隆后**无需重新训练**即可直接启动 Web 平台。AI Agent 请优先遵循 **[AGENT_GUIDE.md](./AGENT_GUIDE.md)** 的后台进程启动与健康检查流程。

```bash
# 1. 克隆仓库并进入根目录（务必在根目录运行以自动加载 .streamlit/config.toml 主题）
git clone https://github.com/pyz2190/beijing-air-quality-modeling.git
cd beijing-air-quality-modeling

# 2. 安装依赖（Python 3.10–3.12）
pip install -r requirements.txt

# 3. 启动交互式原型系统《北京空气质量时空归因与重污染推演平台》
python -m streamlit run code/app.py --server.port 8501 --server.address 127.0.0.1
# 启动完成后在浏览器访问：http://127.0.0.1:8501

# 4. （可选）从零一键复现全部统计建模与图表（约 40 秒）
python code/run_all.py
```

---

## 4. 数据与开源协议
* 原始数据来自 UCI Machine Learning Repository (`Beijing Multi-Site Air-Quality Data`)，遵循 **CC BY 4.0** 许可协议。
* 本项目源代码遵循 **MIT License** 开源。
