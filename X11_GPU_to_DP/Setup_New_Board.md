# 新板子 (Jetson Orin NX/Nano) 虛擬桌面與藍牙環境設定指南

這份文件記錄了在一塊全新或重新燒錄的 Jetson 開發板上，為了讓「X11 虛擬桌面」、「非標準解析度 (1092x360)」、「免密碼 USB 掛載」以及「Android BLE 通訊」能夠順利運行，所必須執行的關鍵系統設定。

---

## 1. 藍牙 BLE 連線設定 (解決 Android 手機 OS Code 4 斷線問題)
由於板子上的 Realtek (RTL8822CE) 雙模藍牙晶片與 Android 的連線協商會有衝突，必須強制指定為純低功耗 (BLE) 模式，並開啟實驗性功能。

1. **修改藍牙主設定檔**
   使用編輯器打開 `/etc/bluetooth/main.conf`：
   ```bash
   sudo nano /etc/bluetooth/main.conf
   ```
   在 `[General]` 區塊下新增（或修改）這行：
   ```ini
   ControllerMode = le
   ```

2. **開啟藍牙守護行程的實驗性功能 (-E)**
   使用編輯器打開 `/lib/systemd/system/bluetooth.service`：
   ```bash
   sudo nano /lib/systemd/system/bluetooth.service
   ```
   找到 `ExecStart` 開頭的那行，在結尾加上 `-E`：
   ```ini
   ExecStart=/usr/libexec/bluetooth/bluetoothd -E
   ```

3. **重啟服務套用設定**
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl restart bluetooth
   ```

---

## 2. 解決虛擬桌面「終端機打不開」與「移除煩人鎖定畫面」
因為自建的 `runuser` 虛擬 X11 桌面沒有 Linux 完整的登入背景服務，預設的終端機會因找不到 DBus 或 Systemd 服務而閃退；同時為了避免展示機被螢幕保護程式鎖死，需執行以下替換：

1. **安裝純粹的終端機 (LXTerminal) 並移除鎖屏軟體**
   ```bash
   sudo apt-get update
   sudo apt-get install -y lxterminal
   sudo apt-get remove -y xfce4-screensaver light-locker
   ```
   *注意：安裝後若點擊舊捷徑仍打不開，請從左上角「應用程式選單 -> 設定 -> 預設應用程式 -> 公用程式」將預設終端機改為 `LXTerminal`。*

---

## 3. 解決點擊 USB 一直跳出「需要輸入密碼」或「Not authorized」
虛擬桌面會被 Linux 底層的權限管理機制 (Polkit) 判定為「非正規登入」，進而鎖死 USB 掛載權限。我們需要為 `auo` 帳號開啟全域特權：

1. **寫入核彈級免密碼特權檔**
   直接在終端機複製貼上並執行這段：
   ```bash
   echo -e "[Allow auo all]\nIdentity=unix-user:auo\nAction=*\nResultAny=yes\nResultInactive=yes\nResultActive=yes" | sudo tee /etc/polkit-1/localauthority/50-local.d/50-allow-usb.pkla
   ```

2. **重啟權限與掛載服務**
   ```bash
   sudo systemctl restart polkit
   killall gvfs-udisks2-volume-monitor
   ```
   *重啟後，點擊 Thunar 檔案管理員裡的 USB 即可直接免密碼開啟。*

---

## 4. 強制系統鎖定非標準解析度 (例如 1092x360)
XFCE 桌面環境的設定管理員 (`xfsettingsd`) 經常會雞婆覆蓋掉我們用腳本自訂的解析度，或是 `cvt` 指令會自動把寬度對齊 8 的倍數 (1096)。

1. **刪除 XFCE 螢幕記憶檔**
   讓 XFCE 以後啟動時變成「白紙」，乖乖沿用我們在腳本設定的 `xrandr` 尺寸：
   ```bash
   rm -f /home/auo/.config/xfce4/xfconf/xfce-perchannel-xml/displays.xml
   ```
   *(如果怕出錯，也可以用 `mv` 指令將它改名為 `displays.xml.bak` 當作備份)*

2. **腳本撰寫重點提示 (`start_desktop.sh`)**
   若未來需要重新撰寫腳本，請記得兩個關鍵：
   - 必須用 `sed` 替換掉 `cvt` 算出來的 `1096`，改回你要的 `1092`。
   - 必須在 `runuser` 啟動 `xfce4-session` 的 **「正上方」**，先執行 `xrandr --output default --mode 1092x360` 鎖定畫面大小，才不會導致後續啟動的截圖程式因畫面縮放而閃退 (Crash)。
