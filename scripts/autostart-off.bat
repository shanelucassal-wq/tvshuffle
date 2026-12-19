@echo off
REM Stop the TVShuffle server from starting automatically when you sign in to Windows.
set "F=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\TVShuffle server.bat"
if exist "%F%" (del "%F%" & echo Auto-start is OFF.) else (echo Auto-start was already off.)
