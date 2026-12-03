@echo off
setlocal
set "TOP01_PROFILE=%~1"
if not defined TOP01_PROFILE set "TOP01_PROFILE=packed24"
set "TOP01_DEFAULTS=%~dp0sdkconfig.defaults"
if /I "%TOP01_PROFILE%"=="packed24" (
  set "TOP01_CONFIG=%~dp0sdkconfig.packed24"
  set "TOP01_BUILD=build-packed24"
  set "TOP01_BYTES=3"
  set "TOP01_BITS=24"
  set "TOP01_SEQ=n"
) else if /I "%TOP01_PROFILE%"=="packed24-sequence" (
  set "TOP01_DEFAULTS=%~dp0sdkconfig.defaults;%~dp0sdkconfig.sequence.defaults"
  set "TOP01_CONFIG=%~dp0sdkconfig.packed24-sequence"
  set "TOP01_BUILD=build-packed24-sequence"
  set "TOP01_BYTES=3"
  set "TOP01_BITS=24"
  set "TOP01_SEQ=y"
) else if /I "%TOP01_PROFILE%"=="padded24" (
  set "TOP01_DEFAULTS=%~dp0sdkconfig.defaults;%~dp0sdkconfig.padded24.defaults"
  set "TOP01_CONFIG=%~dp0sdkconfig.padded24"
  set "TOP01_BUILD=build-padded24"
  set "TOP01_BYTES=4"
  set "TOP01_BITS=24"
  set "TOP01_SEQ=n"
) else if /I "%TOP01_PROFILE%"=="padded24-sequence" (
  set "TOP01_DEFAULTS=%~dp0sdkconfig.defaults;%~dp0sdkconfig.padded24-sequence.defaults"
  set "TOP01_CONFIG=%~dp0sdkconfig.padded24-sequence"
  set "TOP01_BUILD=build-padded24-sequence"
  set "TOP01_BYTES=4"
  set "TOP01_BITS=24"
  set "TOP01_SEQ=y"
) else (
  echo Usage: build.cmd [packed24^|packed24-sequence^|padded24^|padded24-sequence] 1>&2
  exit /b 2
)
if not defined IDF_PATH set "IDF_PATH=C:\Espressif\frameworks\esp-idf-v5.5.6"
if not defined IDF_TOOLS_PATH set "IDF_TOOLS_PATH=C:\Espressif"
for %%I in ("%IDF_PATH%") do set "IDF_DIR_NAME=%%~nxI"
if /I not "%IDF_DIR_NAME%"=="esp-idf-v5.5.6" (
  echo Expected ESP-IDF v5.5.6, got "%IDF_PATH%" 1>&2
  exit /b 2
)
for /f %%I in ('git -C "%IDF_PATH%" rev-parse HEAD 2^>NUL') do set "TOP01_IDF_COMMIT=%%I"
if not "%TOP01_IDF_COMMIT%"=="880a203ae603d08a94d06aa01e0d6761958e5e9e" (
  echo Expected ESP-IDF commit 880a203ae603d08a94d06aa01e0d6761958e5e9e, got "%TOP01_IDF_COMMIT%" 1>&2
  exit /b 2
)
call "%IDF_PATH%\export.bat"
if errorlevel 1 exit /b %errorlevel%
pushd "%~dp0"
echo Building TOP-01 profile "%TOP01_PROFILE%"
idf.py -B "%TOP01_BUILD%" -D "SDKCONFIG=%TOP01_CONFIG%" -D "SDKCONFIG_DEFAULTS=%TOP01_DEFAULTS%" reconfigure
if errorlevel 1 goto :fail
findstr /X /C:"CONFIG_UAC_BYTES_PER_SAMPLE=%TOP01_BYTES%" "%TOP01_CONFIG%" >nul
if errorlevel 1 goto :profile_error
findstr /X /C:"CONFIG_UAC_BIT_RESOLUTION=%TOP01_BITS%" "%TOP01_CONFIG%" >nul
if errorlevel 1 goto :profile_error
if /I "%TOP01_SEQ%"=="y" (
  findstr /X /C:"CONFIG_TOP01_CAPTURE_SEQUENCE=y" "%TOP01_CONFIG%" >nul
) else (
  findstr /X /C:"# CONFIG_TOP01_CAPTURE_SEQUENCE is not set" "%TOP01_CONFIG%" >nul
)
if errorlevel 1 goto :profile_error
python "%~dp0tools\check_transport_budget.py" "%TOP01_PROFILE%" "%TOP01_CONFIG%" "%~dp0..\evidence\build\%TOP01_PROFILE%\transport-budget.json"
if errorlevel 1 goto :fail
python "%~dp0patches\apply_uac_lifecycle_patch.py" "%~dp0managed_components\espressif__usb_device_uac"
if errorlevel 1 goto :fail
python "%~dp0patches\apply_uac_bus_lifecycle_patch.py" "%~dp0managed_components\espressif__usb_device_uac"
if errorlevel 1 goto :fail
python "%~dp0patches\apply_uac_buffer_safety_patch.py" "%~dp0managed_components\espressif__usb_device_uac"
if errorlevel 1 goto :fail
python "%~dp0patches\apply_uac_usb_phy_result_patch.py" "%~dp0managed_components\espressif__usb_device_uac"
if errorlevel 1 goto :fail
idf.py -B "%TOP01_BUILD%" build
if errorlevel 1 goto :fail
python "%~dp0tools\extract_descriptors.py" "%TOP01_BUILD%\top01_packed24.elf" "%TOP01_PROFILE%" "%~dp0..\evidence\build\%TOP01_PROFILE%"
if errorlevel 1 goto :fail
python "%~dp0tools\write_build_receipt.py" "%TOP01_BUILD%" "%TOP01_PROFILE%" "%~dp0..\evidence\build\%TOP01_PROFILE%"
if errorlevel 1 goto :fail
popd
exit /b 0
:profile_error
echo Resolved sdkconfig does not match expected profile: %TOP01_PROFILE% 1>&2
set "TOP01_EXIT=1"
goto :fail
:fail
if not defined TOP01_EXIT set "TOP01_EXIT=%errorlevel%"
if "%TOP01_EXIT%"=="0" set "TOP01_EXIT=1"
popd
exit /b %TOP01_EXIT%
