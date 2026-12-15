"""Windows launcher. --self-test runs the real WebView in an isolated profile."""
import os
import sys
import tempfile
from pathlib import Path


def self_test():
    with tempfile.TemporaryDirectory(prefix="garden-check-") as folder:
        os.chdir(folder)
        for key in list(os.environ):
            if key.startswith(("PET_", "OPENAI_", "DEEPSEEK_", "LANGSMITH_", "LANGCHAIN_", "VOICE_")):
                del os.environ[key]
        os.environ.update(PET_DATA_DIR=folder, OPENAI_API_KEY="sk-xxx",
                          OPENAI_API_BASE="http://127.0.0.1:1", LANGSMITH_TRACING="false")
        from src import config, skill_loader
        config.DATA_DIR = skill_loader.DATA_DIR = Path(folder)
        config.config.pet.name = ""
        from src.desktop import main
        try:
            main(smoke=True)
        finally:
            os.chdir(tempfile.gettempdir())


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    else:
        from src.desktop import main
        main()
