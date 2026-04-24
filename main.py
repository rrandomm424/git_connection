#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Git 连接管理器 - 可视化桌面工具
用于监控网络状况、检测GitHub连接、测试Git操作、配置代理和网络诊断
"""

import sys
import os


def check_dependencies():
    missing_packages = []

    try:
        import PyQt5
    except ImportError:
        missing_packages.append("PyQt5")

    try:
        import requests
    except ImportError:
        missing_packages.append("requests")

    try:
        import git
    except ImportError:
        missing_packages.append("gitpython")

    return missing_packages


def main():
    missing = check_dependencies()
    if missing:
        print("错误: 缺少必要的依赖包")
        print(f"请运行以下命令安装依赖:")
        print(f"  pip install {' '.join(missing)}")
        print("\n或者安装所有依赖:")
        print("  pip install -r requirements.txt")
        sys.exit(1)

    from main_window import main as start_gui
    start_gui()


if __name__ == "__main__":
    main()
