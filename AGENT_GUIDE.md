# 项目运行与复核

使用 Python 3.12 和仓库根目录下的独立环境。先按 [README](README.md) 安装固定版本依赖。以下命令在该环境的 Python 中执行。

| 目的 | 命令 |
|---|---|
| 打开本地原型 | `python -m streamlit run code/app.py --server.address 127.0.0.1` |
| 复核当前结果 | `python -m unittest discover -s tests -v` |
| 从小时记录复算 | `python code/run_all.py` |
| 同时重建文档和提交包 | `python code/run_all.py --release` |

完整重建将更新 data、outputs 和 README 自动结果区。随包的 data/hourly.tar.xz 包含 12 份 UCI 小时表，可离线复算。两张日表使用 XZ 无损压缩。发布还需要已安装中文字体和 LibreOffice，导出使用独立临时配置目录。ZIP 保留仓库目录结构、许可及测试，包含小时观测、视频与讲稿。录制脚本使用单独的环境，步骤见 README。

## 修改时的检查点

1. 统一使用 `protocol.py` 的标签有效性与年度切分约定。次日任务在目标日切分，不根据输入表的 split 列分组。修改数据处理须重建训练和推理矩阵。
2. 同日估计、回顾性归一化、次日预报分开验证。区间规则、超参数和经验误差分布在最终评估期之前固定。不要用留出年重新校准后继续报告原留出结果。
3. 将结果写入严格 JSON 和可复算的明细表。README 的标记区由 `release.py` 生成。修改图表或结论后，用 `--release` 重建配套材料，核对报告分页、答辩稿和提交包。
4. Streamlit 测试覆盖全部页面、所有代价比、预设情景以及手动调整。AppTest 不检查浏览器布局和在线底图。
