@echo off
setlocal
if not defined IDF_PATH set "IDF_PATH=C:\Espressif\frameworks\esp-idf-v5.5.6"
if not defined IDF_TOOLS_PATH set "IDF_TOOLS_PATH=C:\Espressif"
for %%I in ("%IDF_PATH%") do set "IDF_DIR_NAME=%%~nxI"
if /I not "%IDF_DIR_NAME%"=="esp-idf-v5.5.6" (
  echo Expected ESP-IDF v5.5.6 in IDF_PATH, got "%IDF_PATH%" 1>&2
  exit /b 2
)
set "PATH=%IDF_TOOLS_PATH%\python_env\idf5.5_py3.12_env\Scripts;%PATH%"
call "%IDF_PATH%\export.bat"
if errorlevel 1 exit /b %errorlevel%
pushd "%~dp0"
idf.py build
set "BUILD_EXIT=%errorlevel%"
popd
exit /b %BUILD_EXIT%
