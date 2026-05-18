"""
🐾 AI 宠物 — 极简启动入口
双击此文件即可运行（在已安装依赖的环境中）
"""
import sys
from pathlib import Path

# 把项目根目录加入 path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.main import main

if __name__ == "__main__":
    main()
