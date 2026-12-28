# AGENT_GUIDE.md — 给 AI Agent 的本地启动、打开与复现操作指南

> 本文档面向自动化编程代理（Claude Code / Antigravity / Cursor / Codex / OpenHands 等 AI Agent），提供**零歧义、可直接执行**的本地环境检查、依赖安装、原型系统启动、浏览器打开与全流程复现指令。

---

## 1. 项目概览与关键路径

* **项目名称**：北京空气质量时空混合建模与“气象归一化”归因预警系统
* **运行入口（Web 原型系统）**：`code/app.py`（基于 Streamlit + Plotly）
* **一键复现入口（数据→建模→图表）**：`code/run_all.py`
* **预构建交付物（克隆后可直接打开或提交，无需重跑）**：
  * Word / PDF 项目报告：`report/项目报告_北京空气质量时空混合建模与气象归一化归因预警系统.{docx,pdf}`
  * 16 页答辩 PPT：`ppt/答辩PPT_北京空气质量时空混合建模与气象归一化归因预警系统.pptx`
  * 预训练离线模型与指标：`outputs/models/*.joblib`、`outputs/metrics/*.{json,csv}`、`outputs/figures/fig01..10.png`
  * 清洗后完整数据（7.94 MB ≤ 10 MB）：`data/beijing_daily_modeling.csv`、`data/beijing_daily_panel_raw.csv`、`data/stations_metadata.csv`
  * 打包提交版压缩包：`北京空气质量时空混合建模与气象归一化归因预警系统_期末提交.zip`

---

## 2. 给 Agent 的快速启动步骤（启动并打开 Web 原型系统）

> **重要提示**：本仓库已内置预训练模型（`outputs/models/*.joblib`）与指标缓存（`outputs/metrics/*`），**无需重新训练模型**即可在 5 秒内启动交互式 Web 平台。

### Step 1：确认工作目录与 Python 版本（需 Python 3.10–3.12）

```bash
# macOS / Linux
cd beijing-air-quality-modeling
python3 --version
```

```powershell
# Windows PowerShell
cd beijing-air-quality-modeling
python --version
```

### Step 2：创建虚拟环境并安装依赖（推荐，避免污染全局环境）

```bash
# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

```powershell
# Windows PowerShell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

> 若网络访问 PyPI 较慢（国内环境），可追加清华镜像源：
> `pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt`

### Step 3：以“后台守护进程”启动 Streamlit 服务

**Agent 执行注意**：`streamlit run` 是常驻阻塞进程，必须以后台进程（Daemon / Background Task）方式启动，**切勿在同步阻塞命令中无限等待其退出**。务必在仓库根目录执行（以自动加载 `.streamlit/config.toml` 主题配置）：

```bash
# macOS / Linux / Windows 通用启动命令（固定端口 8501，禁用遥测与首次邮箱弹窗）
python -m streamlit run code/app.py \
  --server.port 8501 \
  --server.address 127.0.0.1 \
  --server.headless true \
  --browser.gatherUsageStats false
```

PowerShell 单行形式：

```powershell
python -m streamlit run code/app.py --server.port 8501 --server.address 127.0.0.1 --server.headless true --browser.gatherUsageStats false
```

### Step 4：等待服务就绪并打开浏览器

1. 等待 3–5 秒，或检测健康检查端点返回 `ok`：
   * Health Check URL：`http://127.0.0.1:8501/_stcore/health`（返回 HTTP 200 且正文为 `ok` 即表示就绪）。
2. 打开浏览器访问：
   * **目标 URL**：`http://127.0.0.1:8501`
   * 若 Agent 具备内置浏览器工具，直接导航至 `http://127.0.0.1:8501`。
   * 若需唤起用户本机默认浏览器：
     * Windows PowerShell：`Start-Process "http://127.0.0.1:8501"`
     * macOS：`open "http://127.0.0.1:8501"`
     * Linux：`xdg-open "http://127.0.0.1:8501"`

### Step 5：验证 5 大核心页面是否正常渲染（可选自动化冒烟测试）

Agent 可直接运行 Streamlit 官方无头 `AppTest` 对全部 5 个视图执行零报错验证（约 8 秒）：

```bash
python -c "
from streamlit.testing.v1 import AppTest
at = AppTest.from_file('code/app.py', default_timeout=30).run()
assert not at.exception, at.exception
for p in at.sidebar.radio[0].options[1:]:
    at.sidebar.radio[0].set_value(p).run()
    assert not at.exception, f'{p}: {at.exception}'
print('ALL 5 VIEWS VERIFIED OK!')
"
```

---

## 3. 完整复现流程（仅在需要重新计算模型或重建报告/PPT 时执行）

```bash
# 1. 一键复现：数据准备 -> EDA与假设诊断 -> 回归与气象归一化 -> 分类与代价优化 -> 10张300DPI图表
# 注：若无需重新下载 UCI 原始小时包，可跳过 01_data_prep.py，直接运行 02~05
python code/02_eda_diagnostics.py
python code/03_regression_models.py
python code/04_classification_models.py
python code/05_generate_figures.py

# 2. 重新生成 Word 项目报告（若本机已安装 LibreOffice 会自动同步导出 PDF）
python code/06_build_report.py

# 3. 重新生成 16 页 16:9 答辩 PPTX
python code/07_build_ppt.py
```

---

## 4. 常见故障排查（Agent 自愈清单）

| 现象 | 原因 | 解决方案 |
| :--- | :--- | :--- |
| 端口 `8501` 被占用 | 本地已有 Streamlit 实例在运行 | 改用 `--server.port 8502` 并访问 `http://127.0.0.1:8502` |
| 页面主题呈默认红色而非深青绿 | 未在仓库根目录启动导致未读取 `.streamlit/config.toml` | 确保 `cwd` 为仓库根目录后再运行 `streamlit run code/app.py` |
| 在线街道地图瓦片加载慢 | 教室/受限网络访问外部地图瓦片较慢 | 首页默认已启用**“离线矢量化底图”**，零外网依赖且永不白屏 |
| 字体或中文乱码（仅重建图表时） | Linux 容器缺少中文字体 | 安装 `fonts-noto-cjk` 或 `fonts-wqy-zenhei`，并在 `05_generate_figures.py` 的 `font.sans-serif` 中加入对应字体名 |
| `06_build_report.py` 未生成 PDF | 本机未安装 LibreOffice | 仍会正常输出完整 `.docx`；安装 LibreOffice 后即可自动导出 `.pdf` |
