# 🐾 桌面 AI 宠物

基于 **LangChain 0.1.x** + **LangGraph** 构建的桌面 AI 宠物。

一只生活在电脑里的小生灵，有情绪、有记忆、会成长。你可以和它聊天、喂食、陪玩，它会记住你说过的话，形成自己的「人格」。

---

## 快速开始

### 1. 安装依赖

```bash
cd ai-pet
pip install -r requirements.txt
```

### 2. 配置 API Key

编辑 `.env` 文件：

```ini
OPENAI_API_KEY=sk-xxx                              # 你的 API Key
OPENAI_API_BASE=https://api.openai.com/v1          # API 端点
LLM_MODEL_NAME=gpt-3.5-turbo                       # 模型名
PET_NAME=小宠                                      # 宠物名字
```

兼容任何 OpenAI 格式的 API（OpenAI / OneAPI / vLLM / Ollama 等）。

### 3. 启动

```bash
python -m src.main
```

---

## 功能

| 功能 | 说明 |
|------|------|
| 💬 **自然聊天** | 基于 LLM 的对话，宠物有独立人格和情绪 |
| 😊 **情绪系统** | 饱食度、精力、快乐值影响情绪和回复风格 |
| 🧠 **长期记忆** | SQLite 存储对话历史和重要记忆，下次启动还记得你 |
| 📈 **成长系统** | 互动积累经验，升级解锁新 traits |
| 🍞 **喂食 / 陪玩 / 休息** | 一键操作按钮 |
| ⏰ **自动衰减** | 长时间不互动，属性会自然下降（更真实） |

## 技术架构

```
src/
├── main.py              # 入口
├── config.py            # 配置 (.env)
├── models/
│   └── pet_state.py     # 数据模型 (PetState, Memory, 枚举)
├── pet_graph.py         # LangGraph 状态机 + PetBrain 封装
├── pet_agent.py         # LangChain LLM Agent (人格提示词 + function calling)
├── memory.py            # SQLite 持久化层
└── ui/
    ├── app.py           # customtkinter 主窗口
    ├── pet_display.py   # 宠物形象 + 状态条
    └── chat_panel.py    # 聊天面板
```

## LangGraph 状态流

```
用户输入 → idle (时间衰减) → chat (LLM 回复) → update (持久化) → idle
                                                              ↻ 定时 tick
```

## 自定义

编辑 `src/models/pet_state.py` 中的 `PetPersonality` 可以修改宠物的性格、喜好和背景故事。

```python
PetPersonality(
    traits=["温柔", "爱撒娇", "话痨"],
    likes=["摸头", "晒太阳", "小鱼干"],
    dislikes=["孤独", "被打断睡觉"],
    backstory="你是一只从彩虹尽头诞生的小精灵…"
)
```

---

## License

MIT

---

## 语音交互与萌系音色配置

新版主窗口提供两个核心入口：

- **开始语音交互 / 结束语音交互**：点击开始后可连续多轮说话；宠物回复并播放语音后，会自动恢复监听。
- **添加 Skill（选择/拖入文件夹）**：在初始宠物窗口操作区显示；点击可选择本地 skill 文件夹，安装 `tkinterdnd2` 后也可直接拖入文件夹添加。

### 萌系语音

默认优先使用 `edge-tts + pygame` 播放较高音高、略快语速的中文萌系 TTS：

```ini
VOICE_TTS_ENGINE=edge
VOICE_EDGE_VOICE=zh-CN-XiaoxiaoNeural
VOICE_EDGE_RATE=+18%
VOICE_EDGE_PITCH=+28Hz
VOICE_EDGE_VOLUME=+0%
```

这只是“萌系高音色”效果，不克隆任何具体角色/真人声音。若网络或依赖不可用，会自动回退到系统 `pyttsx3` 语音。

### 提升中文语音识别准确率

默认 `VOICE_STT_ENGINE=auto`：如果安装了 `faster-whisper`，优先用本地 Whisper；否则回退到 SpeechRecognition 的 Google Web Speech。

推荐更准的本地方案：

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

如果你的电脑有可用 CUDA 环境，可以把 `VOICE_WHISPER_DEVICE` 改成 `cuda`，并按本机环境设置合适的 `VOICE_WHISPER_COMPUTE_TYPE`。

嘈杂环境下可以调这些参数：

```ini
VOICE_CALIBRATE_SECONDS=1.2
VOICE_PAUSE_THRESHOLD=0.55
VOICE_NON_SPEAKING_DURATION=0.25
VOICE_PHRASE_TIME_LIMIT=9
VOICE_LISTEN_TIMEOUT=6
# 多麦克风时可指定设备序号
# VOICE_MIC_INDEX=0
```

### 桌面宠物互动

程序启动后，宠物会从屏幕左侧踉踉跄跄跑出来，并用萌系语音说：

> 主人！小宠终于见到你了，小宠好想你！

如果你已经给宠物起名，会自动替换成你的宠物名。你可以：

- 轻点宠物：摸头互动，宠物会跳动并显示气泡；
- 拖动宠物：按住宠物区域或标题栏拖动窗口；
- 喂食 / 玩耍 / 休息：触发不同动作；
- 右键或双击窗口：打开聊天面板。

如果希望喂食、玩耍等动作也播放语音，可在 `.env` 中打开：

```ini
PET_SPEAK_ON_ACTION=1
```

## 接入 GPT-SoVITS 自定义宠物声音

这版新增了 **声音设置 / 更换声音**：用户可以上传一段参考音频，填写这段音频实际说的话，项目会把它保存为当前宠物音色，并把 TTS 引擎切换到 `gpt_sovits`。

推荐工作流：

1. 单独启动 GPT-SoVITS 本地 API：

```bash
python api_v2.py -a 127.0.0.1 -p 9880 -c GPT_SoVITS/configs/tts_infer.yaml
```

2. 启动桌宠：

```bash
python run.py
```

3. 在桌宠主窗口点击：

```text
声音设置 / 更换声音
```

4. 选择一段你有权使用的参考音频，并填写它真实说出的文字。
5. 点击“保存并试听”。

保存后，`.env` 会自动更新为类似：

```ini
VOICE_TTS_ENGINE=gpt_sovits
GPT_SOVITS_API=http://127.0.0.1:9880/tts
GPT_SOVITS_REF_AUDIO=.../data/voices/pet_voice_20260516_123456.wav
GPT_SOVITS_PROMPT_TEXT=主人！小宠终于见到你了，小宠好想你！
GPT_SOVITS_PROMPT_LANG=zh
GPT_SOVITS_TEXT_LANG=zh
```

如果之后听腻了，再次点击“声音设置 / 更换声音”，选择新的参考音频并保存即可。旧音频会保存在 `data/voices/` 里，不会影响当前新音色。

如果 GPT-SoVITS 服务没启动、API 地址填错、参考音频路径不存在，程序不会直接崩溃，会按顺序回退到：

```text
GPT-SoVITS → Edge TTS → 系统 pyttsx3
```

注意：参考音频最好满足：

- 5–15 秒起步，越干净越好；
- 没有背景音乐、混响和多人说话；
- 音频里的说话语气要接近你希望宠物呈现的感觉；
- 参考文本必须和音频真实内容一致。

不要克隆未授权的真人、声优、网红或商业角色声音。建议使用你自己录制、购买授权或明确允许使用的素材，做一个原创萌宠音色。
