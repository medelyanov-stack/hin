@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Сборка APK Хин-мира. Нужны JDK 17, Android SDK и Gradle 8.7.
rem Пример: build_apk.bat https://hin.example.ru
set URL=%1
if "%URL%"=="" set URL=%HIN_SERVER_URL%
if "%URL%"=="" (
    set /p URL=Адрес сервера ^(https://...^): 
)
where gradle >nul 2>&1
if errorlevel 1 (
    echo Gradle не найден. Установите Gradle 8.7 или откройте папку android в Android Studio.
    pause
    exit /b 1
)
if "%ANDROID_HOME%"=="" if "%ANDROID_SDK_ROOT%"=="" (
    echo Не задан ANDROID_HOME. Укажите путь к Android SDK.
    pause
    exit /b 1
)
gradle -p android assembleDebug -PserverUrl=%URL%
if errorlevel 1 ( echo Сборка не удалась. & pause & exit /b 1 )
if not exist out mkdir out
copy /y android\app\build\outputs\apk\debug\app-debug.apk out\Hin-world.apk >nul
echo Готово: out\Hin-world.apk
pause
