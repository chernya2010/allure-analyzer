@echo off
chcp 65001 > nul
echo.
echo ====================================================================
echo 📋 Копирование упавших тестов - Быстрый запуск
echo ====================================================================
echo.
echo Переход в папку copy_failed_tests и запуск скрипта...
echo.

cd copy_failed_tests
call copy_failed_tests.bat %*
cd ..

exit /b %ERRORLEVEL%
