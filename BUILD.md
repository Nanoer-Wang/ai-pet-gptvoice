# 📦 构建 Windows 可执行文件

将 AI 宠物打包成 `.exe`，发给任何人直接双击运行。

---

## 方法一：一键打包（推荐）

在 Windows 上：

```bash
# 1. 双击 build_exe.bat
# 2. 等待自动安装依赖和打包
# 3. 在 dist/AI宠物.exe 找到输出
```

要求：
- Windows 10 / 11
- Python 3.10+（[下载](https://www.python.org/downloads/)）

---

## 方法二：手动打包

```bash
# 1. 安装依赖
pip install -r requirements.txt
pip install pyinstaller

# 2. 执行打包
pyinstaller ai-pet.spec --clean --noconfirm

# 3. 输出在 dist/AI宠物.exe
```

---

## 发布给他人使用

打包后把整个 `dist/` 文件夹发给别人即可。

**用户首次运行** 会自动弹出配置窗口，只需填入：
1. **API Key** — 从模型提供商获取
2. **API 地址** — 默认 DeepSeek (免费)
3. **模型名** — 默认 deepseek-v4-flash
4. **宠物名字** — 默认 小宠

### 推荐免费 API

| 服务商 | 注册 | API 地址 | 备注 |
|--------|------|----------|------|
| **DeepSeek** | https://platform.deepseek.com | `https://api.deepseek.com/v1` | 注册送额度，性价比高 |
| **OpenAI** | https://platform.openai.com | `https://api.openai.com/v1` | 需要海外支付方式 |
| **SiliconFlow** | https://siliconflow.cn | 注册后获取 | 国内可用 |

---

## 打包原理

- 使用 **PyInstaller** 把 Python 解释器 + 所有依赖 + 代码打包成一个文件夹
- 首次运行自动弹出配置向导，保存 `.env` 文件
- 宠物数据保存在 `data/pet_data.db`（SQLite）

## 常见问题

**Q: 杀毒软件报毒？**
A: PyInstaller 打包的 exe 可能被误报。添加信任即可，或自行从源码构建。

**Q: 打包后的 exe 太大？**
A: 约 100-300MB，因为包含了 Python 解释器和所有库。这是 PyInstaller 的正常大小。

**Q: 可以在 macOS/Linux 上运行吗？**
A: 可以直接运行 `python run.py`（需要 Python 环境）。打包成 exe 仅限 Windows。
