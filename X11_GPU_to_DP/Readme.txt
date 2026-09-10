Jetson Orin Nano參數設定與異常處理指南
(Project Configuration and Recovery Guide)

系統操作步驟
    1.1 系統啟動與 DP 連接注意事項
        1.1.1 目前無開機自啟動功能。
        1.1.2 請務必等待 Jetson 系統完全開機完畢後，再插上 DP 傳輸線。
    1.2 如欲修改設定檔
        1.2.1 使用 3.1 至 3.9 步驟修改設定檔

新增面板資料 (RGB_CDMC、W_CDMC、DMC、DG)
若要新增資料，請依照下列步驟操作：
    2.1 請於 panel_data 資料夾下新增面板資料：
        2.1.1 RGB_CDMC、W_CDMC、DMC 使用 bmp 格式
        2.1.2 DG 使用 csv 格式
    2.2 於 config.csv 更改面板資料的「絕對路徑」、「解析度」等參數：
        2.2.1 panel_width : 面板width數值 (e.g. 1920)
        2.2.2 panel_height : 面板height數值 (e.g. 1080)
        2.2.3 demura_levels : demura拍攝每階數值(固定7階) (e.g. 24,32,64,96,128,192,224)
        2.2.4 demura_bmp_folder_path : CDMC、DMC圖片資料夾路徑 (e.g. ~/Desktop/Demo/X11_GPU_to_DP/12_4_Folder/Demura_BMP)
        2.2.5 demura_file_name_header : 排除demura數值的名稱 (e.g. Red255.bmp -> Red、G128.Bmp -> G)
        2.2.6 file_ext : CDMC、DMC圖片副檔名 (e.g. Red255.bmp -> .bmp、G128.Bmp -> .Bmp)
        2.2.7 dg_csv_path : DG csv檔路徑 (e.g. ~/Desktop/Demo//X11_GPU_to_DP/12_4_Folder/DG.csv)

系統復原與異常排除
坦若設定有誤以致無法顯示或異常等問題，請依照以下步驟排除：
    3.1 將 Jetson Orin Nano 的 DP 接至任一解析度為Full HD的螢幕。
    3.2 打開 APP (Jetson_Demo) 並按下 "BT_connect" 連線至Jetson Orin Nano。
    3.3 按下 "Kill process" 將程式關閉。
    3.4 接著點選 "Run FHD OS"。
    3.5 即可利用桌面環境設定 config.csv。程式及設定檔於桌面的 "X11_GPU_to_DP" 資料夾中。
    3.6 按下 "Kill process" 將程式關閉。
    3.7 將 Jetson Orin Nano 的 DP 接至測試面板。
    3.8 點擊 "Run Config OS" 即可再次點亮測試面板。
    3.9 點擊 "BT_Disconnect" 斷線。