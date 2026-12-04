@echo off
setlocal
cd /d "%~dp0"
if "%IDF_PATH%"=="" (
  echo IDF_PATH must point to ESP-IDF 5.5.6.
  exit /b 1
)
for /f "usebackq delims=" %%i in (`git -C "%IDF_PATH%" rev-parse HEAD`) do set "ACTUAL_IDF=%%i"
if not "%ACTUAL_IDF%"=="880a203ae603d08a94d06aa01e0d6761958e5e9e" (
  echo Wrong ESP-IDF source revision: %ACTUAL_IDF%
  exit /b 1
)
if "%FX_PRESET%"=="" set FX_PRESET=0
idf.py set-target esp32s3
if errorlevel 1 exit /b 1
idf.py -DFX_DEFAULT_PRESET=%FX_PRESET% build
if errorlevel 1 exit /b 1
