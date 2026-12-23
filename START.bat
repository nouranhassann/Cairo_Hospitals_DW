@echo off
cd /d "%~dp0"
if exist ".venv\ready.txt" goto run
echo Preparing for the first time. This can take a few minutes...
py -3 -m venv .venv
if errorlevel 1 python -m venv .venv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo ok> ".venv\ready.txt"
:run
".venv\Scripts\python.exe" start.py
pause
exit /b
:failed
echo.
echo *** Setup did not finish. Take a screenshot of this window. ***
pause
