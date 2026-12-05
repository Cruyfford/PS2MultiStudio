@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --onefile --windowed --name PS2MultiStudio --add-data "ps2multi/assets;ps2multi/assets" main.py
echo.
echo Done: dist\PS2MultiStudio.exe
pause
