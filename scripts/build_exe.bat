@echo off
cd /d %~dp0\..
call venv\Scripts\activate.bat
pip install pyinstaller
pyinstaller --noconfirm --windowed --name "GastronomiyaKomi" ^
  --add-data "app/ui;app/ui" ^
  --add-data "app/resources;app/resources" ^
  --add-data "data;data" ^
  --hidden-import=PySide6.QtSvg ^
  main.py
echo Done. See dist\GastronomiyaKomi\
pause
