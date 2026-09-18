@echo off
rem Sworld one-click launcher (dev build, keeps console open to show errors)
rem %~dp0 means the project directory is never hardcoded.
setlocal
cd /d "%~dp0"

set "GODOT=F:\Programs\Godot\godot_console.exe"
if not exist "%GODOT%" (
    echo [ERROR] Godot not found: %GODOT%
    echo         Edit this file and fix the GODOT variable.
    pause
    exit /b 1
)

echo Launching Sworld ...
echo   engine : %GODOT%
echo   project: %~dp0
echo.

"%GODOT%" --path "%~dp0"
set "RC=%ERRORLEVEL%"

echo.
echo Sworld exited with code %RC%
if not "%RC%"=="0" echo Check the error output above.
pause
exit /b %RC%
