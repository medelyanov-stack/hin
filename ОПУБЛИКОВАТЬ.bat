@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem Публикация проекта на GitHub. Нужен аккаунт на github.com (создать 1 минута, бесплатно).
rem Этот файл сам добавит адрес репозитория и отправит код. Останется только войти в GitHub.

set "GIT=C:\Users\Ambuh\AppData\Local\MinGit\cmd\git.exe"

if not exist "%GIT%" (
    echo Git не найден по пути %GIT%
    pause
    exit /b 1
)

echo.
echo Шаг 1 из 2: на github.com нажмите "New repository", имя hin-world,
echo             и НЕ ставьте галочку "Add README" (он уже есть в проекте).
echo             Потом вернитесь сюда.
echo.
set /p USERNAME=Ваш логин на GitHub (например ivan123): 

if "%USERNAME%"=="" (
    echo Логин не введён.
    pause
    exit /b 1
)

"%GIT%" remote remove origin 2>nul
"%GIT%" remote add origin https://github.com/%USERNAME%/hin-world.git

echo.
echo Шаг 2 из 2: отправляю код. Git попросит войти в GitHub (браузер откроется сам,
echo          либо введите имя и пароль/токен). Нажмите любую клавишу...
pause >nul

"%GIT%" push -u origin main
if errorlevel 1 (
    echo.
    echo Не удалось отправить. Проверьте логин и что репозиторий создан.
    echo Если Git просит пароль - используйте токен: github.com - Settings - Developer settings -
    echo   Personal access tokens - Tokens (classic) - Generate new token.
)
pause
