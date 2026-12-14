@echo off
cd /d "%~dp0"
if not exist run.py goto nofiles

if exist ".venv\Scripts\python.exe" goto deps
echo [1/4] Creating virtual environment...
py -3 -m venv .venv 2>nul || python -m venv .venv
if not exist ".venv\Scripts\python.exe" goto nopython

:deps
echo [2/4] Installing libraries, please wait...
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed

if exist .env goto admin
echo [3/4] Creating .env with a random secret key...
".venv\Scripts\python.exe" -c "import secrets,pathlib; t=pathlib.Path('.env.example').read_text(encoding='utf-8'); pathlib.Path('.env').write_text(t.replace('SECRET_KEY=','SECRET_KEY='+secrets.token_hex(32),1),encoding='utf-8')"
if errorlevel 1 goto failed

:admin
if exist "instance\admin.ok" goto run
echo.
echo [4/4] Create the administrator account.
echo Password: at least 10 characters, letters and digits. It is NOT shown while you type.
".venv\Scripts\python.exe" -m flask --app run create-admin
if errorlevel 1 goto admin
echo ok> "instance\admin.ok"

:run
echo.
echo Site: http://localhost:5000    Do not close this window.
start "" /b cmd /c "timeout /t 3 >nul & start http://localhost:5000"
".venv\Scripts\python.exe" run.py
goto failed

:nofiles
echo run.py not found. Extract the whole ZIP first, then run start.bat from the extracted folder.
goto failed

:nopython
echo Python not found. Install it from https://www.python.org/downloads/ and check "Add python.exe to PATH".

:failed
echo.
pause
