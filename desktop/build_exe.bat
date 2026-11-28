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
%PY% -m pip install -r requirements.txt pyinstaller
if errorlevel 1 (
    echo Не удалось установить пакеты.
    pause
    exit /b 1
)

echo [3/3] Собираю HinWorld.exe...
if exist hin.ico (
    %PY% -m PyInstaller --noconfirm --clean --onefile --windowed --name HinWorld --icon hin.ico hin_desktop.py
) else (
    %PY% -m PyInstaller --noconfirm --clean --onefile --windowed --name HinWorld hin_desktop.py
)
if errorlevel 1 (
    echo Сборка не удалась, смотрите сообщения выше.
    pause
    exit /b 1
)

echo.
echo Готово: dist\HinWorld.exe
pause
