#!/bin/bash

# 自動取得run_app.sh 所在的絕對資料夾路徑
SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" &> /dev/null && pwd)

# 強制切換當前工作目錄到該資料夾
cd "$SCRIPT_DIR"

echo "[啟動腳本] 已成功切換工作目錄至: $SCRIPT_DIR"
echo "[啟動腳本] 準備啟動主程式..."

# 執行主程式
sudo ./X11_GPU_cal_DP_module default_config.csv >> default.log 2>&1