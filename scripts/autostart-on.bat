@echo off
REM Start the TVShuffle server automatically (minimized) every time you sign in to Windows.
REM Undo with autostart-off.bat.
setlocal
set "TARGET=%~dp0run-backend.bat"
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
(
  echo @echo off
  echo start "TVShuffle server" /min "%TARGET%"
) > "%STARTUP%\TVShuffle server.bat"
if errorlevel 1 (
  echo Could not turn on auto-start. Copy this message and send it to Claude.
  goto :eof
)
echo Auto-start is ON. The TVShuffle server will start by itself, minimized, each time you sign in to Windows.
echo (To turn it off, run autostart-off.bat.)
