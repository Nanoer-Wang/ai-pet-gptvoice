#!/bin/bash
# 🐾 AI 宠物 — 启动脚本
# 用法: bash start.sh

cd "$(dirname "$0")"  # 切换到项目根目录
conda run -n ai-pet python -m src.main
