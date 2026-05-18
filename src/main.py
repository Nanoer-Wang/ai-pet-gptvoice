"""
桌面 AI 宠物 — 主入口

启动桌面窗口，加载宠物状态，开始互动。
"""

import sys
import os
from pathlib import Path

# ── 确保项目根目录在 path 中 ──
# 支持 python main.py、python -m src.main、以及 PyInstaller 打包后的 _MEIPASS
if getattr(sys, 'frozen', False):
    # PyInstaller 打包后
    BASE_DIR = Path(sys._MEIPASS)
else:
    BASE_DIR = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(BASE_DIR))
os.chdir(str(BASE_DIR))  # 工作目录切到项目根，确保 data/ .env 能被找到

from src.config import config
from src.ui import PetApp
from src.ui.config_dialog import show_config_dialog


def main():
    # ── 首次运行配置 ──
    if not config.llm.is_valid:
        print("🔑 未检测到 API Key，打开配置窗口…")
        saved = show_config_dialog()
        if not saved:
            print("❌ 取消配置，退出。")
            return
        # 重新加载配置（对话框已写入 .env 和 os.environ）
        config.reload()
        if not config.llm.is_valid:
            print("❌ 配置无效，退出。")
            return

    print(f"🐾 {config.pet.name} 正在苏醒…")
    print(f"   模型: {config.llm.model_name}")
    print(f"   端点: {config.llm.api_base}")
    print()

    app = PetApp()
    app.mainloop()


if __name__ == "__main__":
    main()
