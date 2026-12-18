@echo off
REM Start the TVShuffle backend from Command Prompt so TVs on your home network can reach it.
REM First run installs dependencies into backend\.venv. Requires Python 3.12+ from python.org.
setlocal
cd /d "%~dp0..\backend"

set PY=py -3
where py >nul 2>nul || set PY=python

if not exist ".venv\Scripts\python.exe" (
    echo First run: setting up Python environment. This takes a minute...
    %PY% -m venv .venv || goto :nopython
    ".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
)
echo Checking TVShuffle's components are up to date...
".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -e . || goto :failed

echo.
echo TVShuffle server starting.
echo   Admin page:       http://localhost:8000/admin
echo   Address for TVs:  your PC's IPv4 address below, followed by :8000
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do echo                     %%a:8000
echo Windows may ask to allow Python through the firewall. Allow it on Private networks.
echo If TVs say they can't reach the server, see "Windows Firewall" in docs\KNOWN-LIMITATIONS.md.
echo Keep this window open. Closing it stops the server.
echo.
".venv\Scripts\python.exe" -m app --host 0.0.0.0 --port 8000
goto :eof

:nopython
echo Python was not found. Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
pause
goto :eof

:failed
echo Installing dependencies failed. Copy the messages above and send them to Claude.
pause
