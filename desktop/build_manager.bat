@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem Используем py -3, если есть (в новых Windows "python" - это заглушка магазина Microsoft)
where py >nul 2>&1
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")

echo [1/3] Проверяю Python...
%PY% --version >nul 2>&1
if errorlevel 1 (
    echo Python не найден. Установите его с python.org и отметьте "Add Python to PATH".
    pause
    exit /b 1
)

echo [2/3] Ставлю зависимости...
%PY% -m pip install --upgrade pip
%PY% -m pip install -r requirements-manager.txt
if errorlevel 1 (
    echo Не удалось установить пакеты.
    pause
    exit /b 1
)

echo [3/3] Собираю HinWorld-Manager.exe...
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --name HinWorld-Manager ^
  --paths ..\server --paths ..\bot --hidden-import bot --hidden-import requests --add-data "..\server\static;static" ^
  --hidden-import app --hidden-import config --hidden-import content ^
  hin_manager.py
if errorlevel 1 (
    echo Сборка не удалась, смотрите сообщения выше.
    pause
    exit /b 1
)

echo.
echo Готово: dist\HinWorld-Manager.exe
pause
