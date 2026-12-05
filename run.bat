@echo off
setlocal
cd /d "%~dp0"

where pythonw >nul 2>nul
if errorlevel 1 goto no_pythonw

start "" pythonw "%~dp0main.py"
endlocal
exit /b 0

:no_pythonw
where python >nul 2>nul
if errorlevel 1 goto no_python
python "%~dp0main.py"
endlocal
exit /b %errorlevel%

:no_python
echo Python 3.9+ was not found. Please install Python and PyQt5 first.
echo See README.md for details.
pause
endlocal
exit /b 1
