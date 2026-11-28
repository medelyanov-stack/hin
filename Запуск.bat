@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem Один клик - сайт, приложение для Windows, Android и бот работают с этого компьютера.
rem Без хостинга и домена: сервер поднимается локально, адреса для телефонов печатаются ниже.

where py >nul 2>&1
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")

%PY% --version >nul 2>&1
if errorlevel 1 (
    echo Python не найден. Установите его с https://www.python.org и отметьте "Add Python to PATH".
    echo Затем запустите этот файл ещё раз.
    pause
    exit /b 1
)

rem Ставим зависимости при первом запуске (нужен интернет один раз)
%PY% -c "import flask, cryptography, requests" >nul 2>&1
if errorlevel 1 (
    echo Первый запуск: ставлю пакеты сервера...
    %PY% -m pip install -r server\requirements.txt waitress requests
    if errorlevel 1 (
        echo Не удалось установить пакеты. Проверьте интернет и запустите снова.
        pause
        exit /b 1
    )
)

%PY% run.py
if errorlevel 1 (
    echo.
    echo Сервер завершился с ошибкой - текст выше. Нажмите любую клавишу...
)
pause
