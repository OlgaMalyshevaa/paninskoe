@echo off
chcp 65001 >nul
cd /d "%~dp0"
python gui\workstation.py
if errorlevel 1 (
    echo.
    echo Ошибка запуска. Нажмите любую клавишу...
    pause >nul
)
