@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1 || (echo Install Python 3.12 from python.org, then try again. & pause & exit /b 1)
py -3.12 -m venv .venv || goto failed
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt || goto failed
python -m unittest -v || goto failed
python -m PyInstaller --noconfirm --clean --onefile --windowed --name DeadbyteInteractiveLauncher-Setup --icon deadbyte.ico --add-data "catalog.json;." --add-data "brand-small.png;." --add-data "blackout.jpg;." --add-data "deadbyte.ico;." launcher.py || goto failed
start "" "%~dp0dist\DeadbyteInteractiveLauncher-Setup.exe"
exit /b 0
:failed
echo Build failed. Review the error above.
pause
exit /b 1
