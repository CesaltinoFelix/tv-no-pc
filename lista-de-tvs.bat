@echo off
cd /d "%~dp0"
where pythonw >nul 2>&1
if %errorlevel%==0 (
  start "" pythonw -I tvview.py --escolher
  exit /b
)
where pyw >nul 2>&1
if %errorlevel%==0 (
  start "" pyw -3 -I tvview.py --escolher
  exit /b
)
for /d %%d in ("%LOCALAPPDATA%\Python\pythoncore-*") do set "PW=%%d\pythonw.exe"
if defined PW (
  start "" "%PW%" -I tvview.py --escolher
  exit /b
)
echo Nao encontrei o Python. Instala o Python 3 e tenta de novo.
pause
