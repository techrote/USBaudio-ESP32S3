@echo off
setlocal
set "IDF_PATH=C:\Espressif\frameworks\esp-idf-v5.5.6"
set "IDF_TOOLS_PATH=C:\Espressif"
set "CMP01_EXPECTED_IDF=880a203ae603d08a94d06aa01e0d6761958e5e9e"
for /f %%I in ('git -C "%IDF_PATH%" rev-parse HEAD 2^>NUL') do set "CMP01_IDF_COMMIT=%%I"
if not "%CMP01_IDF_COMMIT%"=="%CMP01_EXPECTED_IDF%" (
  echo Expected ESP-IDF %CMP01_EXPECTED_IDF%, found %CMP01_IDF_COMMIT% 1>&2
  exit /b 2
)
call "%IDF_PATH%\export.bat"
if errorlevel 1 exit /b %errorlevel%
pushd "%~dp0"
idf.py -B build set-target esp32s3
if errorlevel 1 goto :fail
idf.py -B build build
if errorlevel 1 goto :fail
python tools\extract_usb_profile.py build\cmp01_cdc_fir.elf ..\evidence\build\esp32s3
if errorlevel 1 goto :fail
python tools\write_build_receipt.py
if errorlevel 1 goto :fail
popd
exit /b 0
:fail
set "CMP01_EXIT=%errorlevel%"
popd
exit /b %CMP01_EXIT%
