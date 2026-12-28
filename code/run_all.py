# -*- coding: utf-8 -*-
"""
run_all.py
一键复现全流程：数据预处理 -> EDA与假设诊断 -> 回归与气象归一化 -> 分类与代价优化 -> 出版级图表生成
"""

import subprocess
import sys
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parent
SCRIPTS = [
    "01_data_prep.py",
    "02_eda_diagnostics.py",
    "03_regression_models.py",
    "04_classification_models.py",
    "05_generate_figures.py",
]


def main():
    for script in SCRIPTS:
        path = CODE_DIR / script
        print(f"\n{'='*60}\nRunning {script} ...\n{'='*60}")
        ret = subprocess.run([sys.executable, str(path)], check=False)
        if ret.returncode != 0:
            raise SystemExit(f"Script failed: {script} (exit code {ret.returncode})")
    print("\nAll modeling & figure scripts completed successfully!")
    print("Launch the interactive prototype with: streamlit run code/app.py")


if __name__ == "__main__":
    main()
