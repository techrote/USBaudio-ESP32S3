@echo off
setlocal
if not defined IDF_PATH set "IDF_PATH=C:\Espressif\frameworks\esp-idf-v5.5.6"
if not defined IDF_TOOLS_PATH set "IDF_TOOLS_PATH=C:\Espressif"
for %%I in ("%IDF_PATH%") do set "IDF_DIR_NAME=%%~nxI"
if /I not "%IDF_DIR_NAME%"=="esp-idf-v5.5.6" (
  echo Expected ESP-IDF v5.5.6 in IDF_PATH, got "%IDF_PATH%" 1>&2
  exit /b 2
)
for /f %%I in ('git -C "%IDF_PATH%" rev-parse HEAD 2^>NUL') do set "IDF_GIT_COMMIT=%%I"
if not "%IDF_GIT_COMMIT%"=="880a203ae603d08a94d06aa01e0d6761958e5e9e" (
  echo Expected ESP-IDF commit 880a203ae603d08a94d06aa01e0d6761958e5e9e, got "%IDF_GIT_COMMIT%" 1>&2
  exit /b 2
)
set "PATH=%IDF_TOOLS_PATH%\python_env\idf5.5_py3.12_env\Scripts;%PATH%"
call "%IDF_PATH%\export.bat"
if errorlevel 1 exit /b %errorlevel%
pushd "%~dp0"
idf.py reconfigure
if errorlevel 1 (
  popd
  exit /b 1
)
python "%~dp0patches\apply_uac_lifecycle_patch.py" "%~dp0managed_components\espressif__usb_device_uac"
if errorlevel 1 (
  popd
  exit /b 1
)
python "%~dp0patches\apply_uac_bus_lifecycle_patch.py" "%~dp0managed_components\espressif__usb_device_uac"
if errorlevel 1 (
  popd
  exit /b 1
)
python "%~dp0patches\apply_uac_buffer_safety_patch.py" "%~dp0managed_components\espressif__usb_device_uac"
if errorlevel 1 (
  popd
  exit /b 1
)
idf.py build
set "BUILD_EXIT=%errorlevel%"
popd
exit /b %BUILD_EXIT%
