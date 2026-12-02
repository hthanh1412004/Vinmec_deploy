@echo off
rem Mở trang kiosk toàn màn hình, in thẳng ra máy in MẶC ĐỊNH của máy này (không hiện hộp thoại in).
rem   mo_kiosk.cmd                         -> kiosk trên chính máy chạy server (http://127.0.0.1:8000/kiosk)
rem   mo_kiosk.cmd "https://<IP>:8443/kiosk?q=<mã>"   -> máy kiosk khác (đường dẫn in ra khi chạy server.py --dien-thoai)
rem Thoát chế độ kiosk: Alt+F4.
setlocal
set "URL=%~1"
if "%URL%"=="" set "URL=http://127.0.0.1:8000/kiosk"
set "EDGE=%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
if not exist "%EDGE%" set "EDGE=%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
start "" "%EDGE%" --kiosk "%URL%" --edge-kiosk-type=fullscreen --kiosk-printing --no-first-run --user-data-dir="%LOCALAPPDATA%\KioskKhamSucKhoe"
