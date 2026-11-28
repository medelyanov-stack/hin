@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "GIT=C:\Users\Ambuh\AppData\Local\MinGit\cmd\git.exe"

if not exist "%GIT%" (
    echo Git not found: %GIT%
    pause
    exit /b 1
)

echo.
echo Шаг 1 из 2. На сайте github.com нажмите New repository.
echo Имя репозитория: hin-world
echo НЕ ставьте галочку Add README - он уже есть в проекте.
echo Потом вернитесь в это окно.
echo.
set /p USERNAME=Ваш логин на GitHub:

if "%USERNAME%"=="" (
    echo Логин не введён.
    pause
    exit /b 1
)

"%GIT%" remote remove origin >nul 2>nul
"%GIT%" remote add origin https://github.com/%USERNAME%/hin-world.git

echo.
echo Шаг 2 из 2. Отправляю код на GitHub.
echo Откроется окно входа в GitHub - войдите в свой аккаунт.
echo Если вместо браузера попросят пароль, введите токен Personal access token.
echo.
pause

"%GIT%" push -u origin main
if errorlevel 1 (
    echo.
    echo Не удалось отправить. Проверьте логин и что репозиторий создан.
    echo Токен: github.com - Settings - Developer settings - Personal access tokens.
)
echo.
pause
