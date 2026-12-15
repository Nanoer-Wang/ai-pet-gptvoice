"""
应用配置 — 从 .env + 环境变量加载

支持运行时 reload() 以便首次运行配置对话框写入后重新加载。
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv


def _get_root_dir() -> Path:
    """获取项目根目录（兼容 PyInstaller 打包场景）"""
    import sys
    if getattr(sys, 'frozen', False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def _get_data_dir() -> Path:
    """获取持久化数据目录（.env 和数据库存放位置）

    打包后：exe 同级的 _data/ 文件夹
    源码运行：项目根目录的 data/
    """
    import sys
    if getattr(sys, 'frozen', False):
        # 打包后数据存在 exe 旁边
        exe_dir = Path(sys.executable).resolve().parent
        return exe_dir / "AI宠物_data"
    return Path(__file__).resolve().parent.parent / "data"


ROOT_DIR = _get_root_dir()
DATA_DIR = _get_data_dir()


def reload_env():
    """重新加载 .env 文件（配置对话框保存后调用）"""
    # 优先检查数据目录
    env_path = DATA_DIR / ".env"
    if not env_path.exists():
        # 回退到项目根目录
        env_path = ROOT_DIR / ".env"
    if env_path.exists():
        load_dotenv(env_path, override=False, interpolate=False)


@dataclass
class LLMConfig:
    """LLM 连接配置"""
    api_key: str = ""
    api_base: str = "https://api.deepseek.com"
    model_name: str = "deepseek-flash"
    temperature: float = 0.8
    max_tokens: int = 512
    deepseek_thinking: str = "disabled"

    def load_from_env(self):
        """从环境变量重新加载"""
        reload_env()
        self.api_key = (os.getenv("OPENAI_API_KEY") or os.getenv("DEEPSEEK_API_KEY", "")).strip()
        self.api_base = os.getenv("OPENAI_API_BASE", "https://api.deepseek.com")
        self.model_name = os.getenv("LLM_MODEL_NAME", "deepseek-flash")

        self.api_base = self.api_base.strip().rstrip("/")
        if self.api_base.endswith("/chat/completions"):
            self.api_base = self.api_base.removesuffix("/chat/completions")
        if self.api_base in {"https://api.deepseek.com", "https://api.deepseek.com/v1"}:
            self.api_base = "https://api.deepseek.com"
            if self.model_name in {"deepseek-v4-flash", "deepseek-v4-flash-vision-exp"}:
                self.model_name = "deepseek-flash"

        thinking = os.getenv("DEEPSEEK_THINKING", "disabled").strip().lower()
        if thinking not in {"enabled", "disabled"}:
            thinking = "disabled"
        self.deepseek_thinking = thinking

    @property
    def is_valid(self) -> bool:
        return bool(self.api_key) and self.api_key != "sk-xxx"


@dataclass
class PetConfig:
    """宠物初始配置"""
    name: str = ""
    save_dir: Path = field(default_factory=lambda: DATA_DIR)

    def load_from_env(self):
        reload_env()
        self.name = os.getenv("PET_NAME", "")
        self.save_dir = Path(os.getenv("PET_DATA_DIR", str(DATA_DIR)))
        self.save_dir.mkdir(parents=True, exist_ok=True)


@dataclass
class AppConfig:
    """全局配置"""
    debug: bool = False
    window_width: int = 480
    window_height: int = 680

    llm: LLMConfig = field(default_factory=LLMConfig)
    pet: PetConfig = field(default_factory=PetConfig)

    def __post_init__(self):
        self.reload()

    def reload(self):
        """从 .env / 环境变量重新加载所有配置"""
        self.debug = os.getenv("DEBUG", "").lower() in ("1", "true", "yes")
        self.llm.load_from_env()
        self.pet.load_from_env()


# 全局单例
config = AppConfig()
