@echo off
setlocal
if not defined IDF_PATH (
  echo ERROR: IDF_PATH is not set. Activate the pinned ESP-IDF 5.5.6 environment first.
  exit /b 2
)
set "EXPECTED_IDF_COMMIT=880a203ae603d08a94d06aa01e0d6761958e5e9e"
set "ACTUAL_IDF_COMMIT="
for /f "delims=" %%C in ('git -C "%IDF_PATH%" rev-parse HEAD 2^>nul') do set "ACTUAL_IDF_COMMIT=%%C"
if /I not "%ACTUAL_IDF_COMMIT%"=="%EXPECTED_IDF_COMMIT%" (
  echo ERROR: expected ESP-IDF commit %EXPECTED_IDF_COMMIT%, got %ACTUAL_IDF_COMMIT%.
  exit /b 2
)
cd /d "%~dp0"
if "%FX_PRESET%"=="" set FX_PRESET=0
idf.py set-target esp32s3
if errorlevel 1 exit /b 1
idf.py -DFX_DEFAULT_PRESET=%FX_PRESET% build