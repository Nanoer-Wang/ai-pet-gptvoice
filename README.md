# 🐾 AI Pet GPT Voice / 桌面 AI 宠物

一个带有 **长期记忆、语音交互、可切换推理模式、GPT-SoVITS 自定义音色、Skill 插件系统** 的桌面 AI 宠物项目。

它不是单纯的聊天窗口，而是一个常驻桌面的“小宠物”：可以聊天、喂食、玩耍、休息、记住主人信息，也可以通过本地 Skill 扩展能力，甚至在 Windows 环境下帮你调用 WSL 执行非交互式命令。

---

## ✨ 当前功能

| 模块 | 说明 |
|---|---|
| 桌面宠物 UI | 基于 `customtkinter` 的置顶无边框桌宠窗口，支持拖动、气泡、状态条、进入动画 |
| 普通 / 推理模式 | 日常聊天使用普通模式；复杂任务可切换到推理模式，适配 DeepSeek thinking + tool-call agent loop |
| LLM 接入 | 使用 OpenAI-compatible API，支持 DeepSeek、OpenAI、OneAPI、vLLM、Ollama 等兼容端点 |
| 长期记忆 | 使用 SQLite 保存宠物状态、对话历史、主人称呼、宠物名字和重要记忆 |
| 情绪与成长 | 饱食度、精力、快乐值、亲密度、信任、经验、等级会随互动变化 |
| 语音交互 | 支持连续语音监听、识别、回复和 TTS 播放；宠物说话时自动暂停监听，避免误识别自己的声音 |
| GPT-SoVITS 音色 | 可在 GUI 中上传参考音频并填写参考文本，保存为当前宠物声音 |
| Edge TTS 兜底 | 默认使用 `edge-tts` 的中文萌系高音色；失败后回退到系统 `pyttsx3` |
| STT 识别 | 自动优先使用 `faster-whisper`，未安装时回退到 `SpeechRecognition` 的在线识别 |
| Skill 插件 | 支持添加本地 Skill 文件夹，Skill 可被 Agent 自动调用 |
| WSL 工具 | 内置 `list_wsl` 与 `run_wsl` 工具，可让宠物在 WSL 中执行非交互式命令 |
| Windows 打包 | 提供 `build_exe.bat` 与 `ai-pet.spec`，可用 PyInstaller 打包成可执行程序 |

---

## 📦 项目结构

```text
ai-pet-gptvoice/
├── run.py                         # Python 启动入口
├── run.bat                        # Windows 启动脚本
├── start.sh                       # Linux / WSL 启动脚本，默认使用 conda 环境 ai-pet
├── install_deps.bat               # Windows 一键安装依赖
├── build_exe.bat                  # Windows 一键打包 exe
├── ai-pet.spec                    # PyInstaller 打包配置
├── requirements.txt               # pip 依赖
├── pyproject.toml                 # Python 项目元数据
├── .env.example                   # 配置模板
├── BUILD.md                       # 打包说明
├── data/                          # 运行时数据目录，保存数据库、声音、安装后的 Skill 等
├── examples/
│   └── skills/echo_skill/          # 示例 Skill
├── skills/                         # 项目根目录下的 Skill 目录
└── src/
    ├── main.py                     # 主入口逻辑
    ├── config.py                   # 配置加载与数据目录定位
    ├── pet_graph.py                # LangGraph 状态流与 PetBrain
    ├── pet_agent.py                # LangChain Agent、工具调用、普通/推理模式切换
    ├── deepseek_thinking_agent.py  # DeepSeek thinking + tool-call 手写 agent loop
    ├── memory.py                   # SQLite 持久化层
    ├── memory_policy.py            # 记忆写入、冲突确认、主人/宠物名字更新策略
    ├── skill_loader.py             # Skill 加载与执行
    ├── voice.py                    # 语音识别与 TTS 播放
    ├── voice_profile.py            # GPT-SoVITS 音色配置写入
    ├── wsl_bridge.py               # Windows / WSL 命令桥接
    ├── models/
    │   └── pet_state.py            # 宠物状态、记忆、人格、活动枚举
    └── ui/
        ├── app.py                  # 主窗口、按钮、语音、Skill、声音设置
        ├── chat_panel.py           # 聊天面板
        ├── config_dialog.py        # 首次运行配置窗口
        └── pet_display.py          # 宠物形象与状态展示
```

---

## 🚀 快速开始

### 方式一：Windows 一键安装与启动

在项目根目录双击或运行：

```powershell
.\install_deps.bat
```

安装完成后运行：

```powershell
.\run.bat
```

第一次启动时，如果没有检测到可用 API Key，会自动弹出配置窗口。填写以下信息后点击 **确定并启动**：

| 配置项 | 示例 |
|---|---|
| API Key | `sk-xxxx` |
| API 地址 | `https://api.deepseek.com/v1` |
| 模型名称 | `deepseek-v4-flash` |
| 宠物名字 | `小宠` / `Doro` / 任意名字 |

---

### 方式二：Conda 环境运行

```bash
conda create -n ai-pet python=3.10 -y
conda activate ai-pet
pip install -r requirements.txt
python run.py
```

也可以使用模块方式启动：

```bash
python -m src.main
```

---

### 方式三：venv 环境运行

```bash
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

Linux / macOS 可使用：

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python run.py
```

> `start.sh` 默认执行 `conda run -n ai-pet python -m src.main`，因此使用前需要先创建名为 `ai-pet` 的 conda 环境，或者自行修改脚本中的环境名。

---

## 🔑 配置说明

项目使用 `.env` / 环境变量配置。源码运行时优先读取：

```text
data/.env
```

如果不存在，则回退读取项目根目录下的：

```text
.env
```

首次配置窗口会把配置保存到 `data/.env`，这样源码配置、运行数据和打包后的用户数据可以分开管理。

可以参考 `.env.example`：

```ini
# LLM API
OPENAI_API_KEY=sk-xxx
OPENAI_API_BASE=https://api.deepseek.com/v1
LLM_MODEL_NAME=deepseek-v4-flash

# 宠物名字
PET_NAME=小宠

# TTS 默认兜底引擎
VOICE_TTS_ENGINE=edge
VOICE_EDGE_VOICE=zh-CN-XiaoxiaoNeural
VOICE_EDGE_RATE=+18%
VOICE_EDGE_PITCH=+28Hz
VOICE_EDGE_VOLUME=+0%

# STT
VOICE_STT_ENGINE=auto
VOICE_LANGUAGE=zh-CN
VOICE_WHISPER_MODEL=small
VOICE_WHISPER_DEVICE=cpu
VOICE_WHISPER_COMPUTE_TYPE=int8
```

---

## 🧠 普通模式与推理模式

主窗口和聊天面板中都有模式切换按钮：

```text
当前：普通模式
当前：推理模式
```

建议使用方式：

| 模式 | 适合场景 |
|---|---|
| 普通模式 | 日常闲聊、喂食、玩耍、简单问答，速度更快 |
| 推理模式 | 多步工具调用、复杂问题、WSL 命令、分析任务，更稳但可能更慢 |

推理模式主要针对 DeepSeek thinking API 做了适配。代码中通过 `DeepSeekThinkingToolAgent` 手写 agent loop，保留并回传 `reasoning_content`，用于解决部分 LangChain 封装在 thinking + tool-call 场景下丢失推理内容的问题。

---

## 🎙️ 语音交互

点击主窗口或聊天面板中的：

```text
开始语音交互
```

即可进入连续语音模式。流程为：

```text
监听麦克风 → 语音识别 → 宠物生成回复 → TTS 播放 → 恢复监听
```

宠物播放语音时会暂停监听，避免把自己的声音再次识别成用户输入。

### 语音识别 STT

默认：

```ini
VOICE_STT_ENGINE=auto
```

逻辑为：

1. 如果安装了 `faster-whisper`，优先使用本地 Whisper；
2. 否则回退到 `SpeechRecognition` 的在线识别。

如果希望使用本地 Whisper，可安装可选依赖：

```bash
pip install faster-whisper
```

然后在 `.env` 中设置：

```ini
VOICE_STT_ENGINE=faster_whisper
VOICE_WHISPER_MODEL=small
VOICE_WHISPER_DEVICE=cpu
VOICE_WHISPER_COMPUTE_TYPE=int8
VOICE_LANGUAGE=zh-CN
```

有 CUDA 环境时，可以尝试：

```ini
VOICE_WHISPER_DEVICE=cuda
VOICE_WHISPER_COMPUTE_TYPE=float16
```

### 语音播放 TTS

TTS fallback 顺序为：

```text
GPT-SoVITS → Edge TTS → pyttsx3 系统语音
```

默认使用 Edge TTS：

```ini
VOICE_TTS_ENGINE=edge
VOICE_EDGE_VOICE=zh-CN-XiaoxiaoNeural
VOICE_EDGE_RATE=+18%
VOICE_EDGE_PITCH=+28Hz
VOICE_EDGE_VOLUME=+0%
```

---

## 🗣️ 接入 GPT-SoVITS 自定义声音

本项目没有内置 GPT-SoVITS 模型本体，需要你单独部署 GPT-SoVITS API。

推荐流程：

1. 启动 GPT-SoVITS 本地 API：

```bash
python api_v2.py -a 127.0.0.1 -p 9880 -c GPT_SoVITS/configs/tts_infer.yaml
```

2. 启动桌宠：

```bash
python run.py
```

3. 在主窗口点击：

```text
声音设置 / 更换声音
```

4. 选择一段你有权使用的参考音频。
5. 填写参考音频中真实说出的文字。
6. 点击 **保存声音** 或 **保存并试听**。

保存后程序会自动更新：

```ini
VOICE_TTS_ENGINE=gpt_sovits
GPT_SOVITS_API=http://127.0.0.1:9880/tts
GPT_SOVITS_REF_AUDIO=.../data/voices/pet_voice_时间戳.wav
GPT_SOVITS_PROMPT_TEXT=参考音频真实文本
GPT_SOVITS_PROMPT_LANG=zh
GPT_SOVITS_TEXT_LANG=zh
```

如果 GPT-SoVITS 服务未启动、地址错误或参考音频不存在，程序会自动回退到 Edge TTS 或系统语音，不会直接崩溃。

### 参考音频建议

- 建议 5–15 秒起步；
- 背景尽量干净，没有音乐、混响和多人说话；
- 参考文本必须和音频真实内容一致；
- 音频语气越接近目标宠物风格，合成效果越稳定；
- 请只使用自己录制、购买授权或明确允许使用的素材，不要克隆未授权的真人、声优、网红或商业角色声音。

---

## 🧩 Skill 插件系统

项目支持通过本地 Skill 扩展宠物能力。主窗口点击：

```text
添加 Skill（选择文件夹）
```

如果安装了 `tkinterdnd2`，也可以直接拖入 Skill 文件夹。

Skill 会被复制到：

```text
data/skills/
```

然后由 `SkillManager` 自动加载。

### Skill 目录格式

最小结构：

```text
my_skill/
├── skill.json
└── skill.py
```

`skill.json`：

```json
{
  "name": "echo",
  "description": "示例 skill：复述用户输入，用于验证本地 skill 加载流程。"
}
```

`skill.py`：

```python
SKILL = {
    "name": "echo",
    "description": "示例 skill：复述用户输入，用于验证本地 skill 加载流程。",
}


def run(query, context):
    pet_name = context.get("pet_name") or "未命名"
    return f"{pet_name} 通过 echo skill 收到：{query}"
```

支持的入口函数名：

```python
run(query, context)
# 或
execute(query, context)
```

如果函数只接受一个参数，也会自动兼容：

```python
run(query)
```

仓库中已经包含示例：

```text
examples/skills/echo_skill/
```

---

## 🖥️ WSL 工具能力

在 Windows 环境中，宠物内置了两个 WSL 相关工具：

| 工具 | 说明 |
|---|---|
| `list_wsl` | 列出当前电脑可用的 WSL 发行版 |
| `run_wsl` | 在指定 WSL 发行版中运行非交互式 shell 命令 |

可以直接在聊天里说：

```text
帮我看一下我电脑里有哪些 WSL 发行版
```

或者：

```text
帮我在 WSL 里运行 pwd
```

注意：`run_wsl` 适合运行 `pwd`、`ls`、`python script.py`、`conda list`、`gmx --version` 这类非交互式命令。不要用它运行 `vim`、`top`、`sudo passwd` 等需要交互的命令。

---

## 📈 宠物状态与记忆机制

宠物状态包含：

- 名字；
- 主人称呼；
- 饱食度；
- 精力；
- 快乐值；
- 亲密度；
- 信任；
- 等级；
- 经验；
- 当前情绪；
- 长期记忆；
- 短期记忆；
- 对话历史。

记忆策略位于：

```text
src/memory_policy.py
```

当用户说：

```text
我叫某某
以后你叫某某
记住我喜欢某某
```

宠物会尝试写入长期记忆。如果新信息与旧的主人名字或宠物名字冲突，会先要求用户确认：

```text
确认更新
不更新
```

避免误覆盖重要信息。

---

## 📦 打包成 Windows 可执行文件

### 一键打包

在 Windows 上运行：

```powershell
.\build_exe.bat
```

打包成功后输出：

```text
dist/AI宠物.exe
```

### 手动打包

```bash
pip install -r requirements.txt
pip install pyinstaller
pyinstaller ai-pet.spec --clean --noconfirm
```

打包说明详见：

```text
BUILD.md
```

---

## 🛠️ 常见问题

### 1. 第一次启动没有弹出宠物，而是弹出配置窗口？

这是正常的。项目没有检测到有效 API Key 时，会先弹出首次配置窗口。填写 API Key、API 地址、模型名和宠物名字后再启动。

### 2. PyAudio 安装失败怎么办？

Windows 下可以优先尝试：

```bash
python -m pip install --upgrade pip setuptools wheel
pip install PyAudio
```

如果仍然失败，推荐用 conda：

```bash
conda install -c conda-forge pyaudio
```

### 3. Edge TTS 没声音怎么办？

Edge TTS 需要能访问对应在线服务。如果网络不可用，程序会尝试回退到系统 `pyttsx3`。也可以使用 GPT-SoVITS 本地 API。

### 4. GPT-SoVITS 没声音怎么办？

请检查：

- GPT-SoVITS API 是否已经启动；
- `GPT_SOVITS_API` 是否为 `/tts` 结尾；
- `GPT_SOVITS_REF_AUDIO` 文件是否存在；
- 参考文本是否填写；
- 终端里是否有 GPT-SoVITS 报错。

### 5. 为什么 GitHub 上显示 `examples/skills/echo_skill`，不是单独的 `examples`？

这是 GitHub 的目录压缩显示机制。当前 `examples` 下只有一条连续路径时，GitHub 会折叠显示成 `examples/skills/echo_skill`。这不影响项目结构。

### 6. `.env` 可以提交吗？

公开仓库一般不建议提交真实 `.env`，因为可能包含 API Key。建议提交 `.env.example`，真实配置放在本地 `data/.env`。如果 `.env` 中已经完全脱敏，只包含测试内容，则可以按需要提交。

---

## 🗺️ 后续可改进方向

- 增加系统托盘图标；
- 增加更多宠物动作和 Live2D / Spine 显示；
- 给 Skill 增加权限声明和沙箱限制；
- 支持更多本地 TTS / STT 后端；
- 增加宠物数据导入导出；
- 增加多宠物档案；
- 增加更完整的插件市场或 Skill 安装协议。

---

## 📄 License

MIT
