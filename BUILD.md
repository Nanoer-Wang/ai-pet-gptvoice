# 构建芽芽 · 桌面伙伴

## Windows 10 / 11

电脑需要 Python 3.10 以上和 Microsoft Edge WebView2 Runtime。本次使用 Python 3.12 x64 与 PyInstaller 6.22.3。以下命令在仓库根目录的 PowerShell 运行。

~~~powershell
$env:PYTHONUTF8 = '1'
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller pytest
.\venv\Scripts\python.exe -m pytest -q tests
.\venv\Scripts\python.exe garden.py
.\venv\Scripts\python.exe -m PyInstaller ai-pet.spec --noconfirm
~~~

也可用 install_deps.bat、run.bat 和 build_exe.bat。新版使用 garden.py 和 src/desktop.py。run.py 保留给经典模式使用。双击 dist/AI宠物.exe 启动新版。自测会在临时存档中自动打开隐藏窗口、喂食、发送问候，验证结果后退出。

~~~powershell
$p = Start-Process -FilePath '.\dist\AI宠物.exe' -ArgumentList '--self-test' -WindowStyle Hidden -Wait -PassThru
$p.ExitCode
~~~

返回 0 表示成功。打包版用户配置与本地存档在 EXE 旁的 AI宠物_data 下，源码运行时默认在 data 下。不要将数据目录随安装包分发。语音服务、GPT-SoVITS 模型及 WSL 不随安装包分发。

## Android

需要 JDK 17、Android SDK Platform 35、Build Tools 35.0.0 和 PowerShell。构建脚本使用原生 Java、aapt2、D8、zipalign、apksigner。前端资源直接从 src/garden 打包，手机端无需下载 Python、Node 或模型服务。设置 JAVA_HOME 和 ANDROID_HOME 后执行以下命令。

~~~powershell
.\android\build.ps1
~~~

如果 SDK 不在标准目录中，可以显式传入三个目录。

~~~powershell
.\android\build.ps1 -Jdk 'C:\jdk-17' -Tools 'C:\Android\build-tools\35.0.0' -Platform 'C:\Android\platforms\android-35'
~~~

输出为 dist/Garden.apk，包名为 com.nanoer.petgarden。最低 Android 8，使用更新的系统 WebView。语音输入调用系统识别界面，朗读要求系统提供中文语音。部分设备需要另外安装对应服务。

脚本生成本机调试签名，仅适用于测试安装。默认密钥文件在用户目录的 .android/garden-debug.jks。可以通过 -KeyStore 指定自己的测试文件，后续直接覆盖安装必须沿用原签名。不要提交签名文件。公开分发前请使用受保护的正式签名、递增版本号并完成真机验收。

悬浮模式由用户从小屋显式开启，使用 SYSTEM_ALERT_WINDOW 和 specialUse 前台服务。高版本 Android 可另行允许通知，拒绝通知时仍可长按伙伴关闭。悬浮窗口有一块矩形触摸区域，在需要操作下面内容时可拖走或收纳。部分厂商系统可能限制后台运行。发布前需检查目标商店的权限申报要求。

## 验收清单

- 电脑启动后只出现宠物，空白角落应点透。验证左键抚摸、拖动、右键菜单、收纳、托盘隐藏恢复、宠物旁的 × 和菜单内的退出。不能只检查透明色属性或用脚本调用按钮。必须检查屏幕显示和鼠标命中。
- 手机开启悬浮、拒绝和重新授权、长按菜单、横竖屏切换、收纳、返回小屋、从通知或菜单关闭。
- 用测试存档在同一局域网进行双向接力，检查两边都有新进度时自动接力会暂停。测试结束后关闭接力。
- 输入“明天要汇报论文，有点紧张”，从成长手记检查约定、修改回访时间，验证安静和专注模式。


- 无密钥打开花园，喂食、摸头、玩耍、休息、跳舞和重新打开，确认存档可恢复。
- 右上角设置更换名字，试发“我叫小白”“我叫小黑”“不要改成小黑”，确认原称呼保留。
- 使用自己的服务凭据验证普通对话、推理、超时、断网和余额不足提示。服务可能收费。
- 在安卓真机验证软键盘、系统返回、语音输入取消、中文朗读和切换后台。
- 在电脑经典模式检查本机插件与 GPT-SoVITS。仅加载自己信任的插件，它们会执行本地 Python 代码。

## 浏览器回归测试

以下脚本独立运行，Android 测试读取已构建的 APK 并模拟系统桥接。需要 Playwright 和 Chromium。已有 Chromium 时可用环境变量 PET_TEST_CHROMIUM 指定浏览器路径并跳过浏览器下载。

~~~powershell
.\venv\Scripts\python.exe -m pip install playwright
.\venv\Scripts\python.exe -m playwright install chromium
.\venv\Scripts\python.exe tests/browser_companion.py
.\venv\Scripts\python.exe tests/browser_android.py
~~~

### 验证 Windows 安装包的鼠标交互

在本机 Windows 桌面运行以下命令。脚本使用 pywin32，在临时目录启动两次打包程序，显示白色测试底板，实际移动鼠标并点按。运行时请暂时不要使用鼠标。脚本在点击前核对进程路径和窗口归属，检查透明处的屏幕像素、鼠标命中、拖动位移、菜单喂食、两个退出入口和重启后的存档。测试使用独立数据目录。

~~~powershell
.\venv\Scripts\python.exe -m pip install pywin32
.\venv\Scripts\python.exe tests/windows_input.py --exercise-mouse
~~~
