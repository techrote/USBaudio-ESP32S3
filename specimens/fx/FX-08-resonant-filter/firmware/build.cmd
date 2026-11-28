@echo off
setlocal
cd /d "%~dp0"
if "%FX_PRESET%"=="" set FX_PRESET=0
idf.py set-target esp32s3
if errorlevel 1 exit /b 1
idf.py -DFX_DEFAULT_PRESET=%FX_PRESET% build
