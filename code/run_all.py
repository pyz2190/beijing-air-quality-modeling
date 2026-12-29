"""重建分析和自动测试。--release 同时导出并核对课程提交包。"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from release import ROOT, package, update_readme

STEPS = ["01_data_prep.py", "02_eda_diagnostics.py", "03_regression_models.py",
         "04_classification_models.py", "validation.py", "05_generate_figures.py", "offline.py"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release",action="store_true",help="生成报告、答辩稿、期末 ZIP（需 LibreOffice）")
    args = parser.parse_args()
    env = dict(os.environ, PYTHONUTF8="1", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="3")
    def run(*cmd):
        print("Running",*cmd,flush=True)
        subprocess.run([sys.executable,*cmd],env=env,cwd=ROOT,check=True)
    for script in STEPS:
        run(str(Path("code")/script))
    update_readme()
    run("-m","unittest","discover","-s","code/tests","-v")
    if args.release:
        run("code/06_build_report.py")
        run("code/07_build_ppt.py")
        package()


if __name__=="__main__":
    main()
