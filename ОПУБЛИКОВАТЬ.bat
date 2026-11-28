@echo off
cd /d "%~dp0"

set "GIT=C:\Users\Ambuh\AppData\Local\MinGit\cmd\git.exe"

if not exist "%GIT%" (
    echo Git not found: %GIT%
    pause
    exit /b 1
)

echo.
echo Shag 1 iz 2. Na saite github.com nazhmite New repository.
echo Imya repository: hin-world
echo NE stavte galochku Add README - on uzhe est v proekte.
echo Potom vernites v eto okno.
echo.
set /p USERNAME=Vash login na GitHub:

if "%USERNAME%"=="" (
    echo Login ne vveden.
    pause
    exit /b 1
)

"%GIT%" remote remove origin >nul 2>nul
"%GIT%" remote add origin https://github.com/%USERNAME%/hin-world.git

echo.
echo Shag 2 iz 2. Otpravlyayu kod na GitHub.
echo Otkroetsya okno vhoda v GitHub - voydite v svoi akkaunt.
echo Esli vmesto brauzera poprosyat parol, vvedite token Personal access token.
echo.
pause

"%GIT%" push -u origin main
if errorlevel 1 (
    echo.
    echo Ne udalos otpravit. Proverte login i chto repository sozdan.
    echo Token: github.com - Settings - Developer settings - Personal access tokens.
)
echo.
pause