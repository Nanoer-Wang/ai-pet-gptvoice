# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller 打包配置
用法: pyinstaller ai-pet.spec
输出: dist/AI宠物.exe
"""

import sys
from pathlib import Path

block_cipher = None

a = Analysis(
    ['garden.py'],
    pathex=[],
    binaries=[],
    datas=[
        # (.env 模板, 目标路径) — 程序首次运行会创建实际的 .env
        ('.env.example', '.'),
        ('src/garden', 'src/garden'),
    ],
    hiddenimports=[
        # LangChain
        'langchain',
        'webview.platforms.edgechromium',
        'langchain_core',
        'langchain_core.prompts',
        'langchain_core.messages',
        'webview.platforms.winforms',
        # LangGraph
        'langgraph',
        'langgraph.graph',
        # customtkinter 及其依赖
        'customtkinter',
        'PIL',
        'PIL._tkinter_finder',
        # dotenv
        'dotenv',
        # openai
        'openai',
        'speech_recognition',
        'pyttsx3',
        'edge_tts',
        'pygame',
        # 数据模型
        'src',
        'src.models',
        'src.ui',
        'src.ui.pet_display',
        'src.ui.chat_panel',
        'src.ui.config_dialog',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter.test',
        'unittest',
        'pytest',
        'playwright',
        'pip',
        'setuptools',
        'wheel',
        'numpy',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='AI宠物',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,          # 不显示控制台窗口
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='src/garden/pet.ico',
)
