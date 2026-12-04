@echo off
setlocal
set "TRN01_PROFILE=%~1"
if not defined TRN01_PROFILE set "TRN01_PROFILE=baseline"
set "TRN01_EXPECTED_RENDER="
set "TRN01_EXPECTED_METRICS="
set "TRN01_EXPECTED_METRICS_OFF="
set "TRN01_EXPECTED_INTERVAL_METRICS="
set "TRN01_EXPECTED_INTERVAL_METRICS_OFF="
set "TRN01_EXPECTED_BOUNDARY_METRICS="
set "TRN01_EXPECTED_BOUNDARY_METRICS_OFF="
set "TRN01_EXPECTED_CPU_FREQ="
set "TRN01_EXPECTED_MIC_CORE="
set "TRN01_EXPECTED_PM_SETTING="
if /I "%TRN01_PROFILE%"=="baseline" (
  set "TRN01_SDKCONFIG_DEFAULTS=%~dp0sdkconfig.defaults"
  set "TRN01_SDKCONFIG=%~dp0sdkconfig"
  set "TRN01_BUILD_DIR=build"
  set "TRN01_EXPECTED_MIC_INTERVAL_MS=10"
) else if /I "%TRN01_PROFILE%"=="mic-1ms" (
  set "TRN01_SDKCONFIG_DEFAULTS=%~dp0sdkconfig.defaults;%~dp0sdkconfig.mic-1ms.defaults"
  set "TRN01_SDKCONFIG=%~dp0sdkconfig.mic-1ms"
  set "TRN01_BUILD_DIR=build-mic-1ms"
  set "TRN01_EXPECTED_MIC_INTERVAL_MS=1"
) else if /I "%TRN01_PROFILE%"=="phy-diag" (
  set "TRN01_SDKCONFIG_DEFAULTS=%~dp0sdkconfig.defaults;%~dp0sdkconfig.mic-1ms.defaults;%~dp0sdkconfig.phy-diag.defaults"
  set "TRN01_SDKCONFIG=%~dp0sdkconfig.phy-diag"
  set "TRN01_BUILD_DIR=build-phy-diag"
  set "TRN01_EXPECTED_MIC_INTERVAL_MS=1"
) else if /I "%TRN01_PROFILE%"=="perf" (
  set "TRN01_SDKCONFIG_DEFAULTS=%~dp0sdkconfig.defaults;%~dp0sdkconfig.mic-1ms.defaults;%~dp0sdkconfig.performance.defaults;%~dp0sdkconfig.callback-metrics.defaults;%~dp0sdkconfig.callback-interval-metrics.defaults"
  set "TRN01_SDKCONFIG=%~dp0sdkconfig.perf"
  set "TRN01_BUILD_DIR=build-perf"
  set "TRN01_EXPECTED_MIC_INTERVAL_MS=1"
  set "TRN01_EXPECTED_METRICS=CONFIG_TRN01_CALLBACK_METRICS=y"
  set "TRN01_EXPECTED_INTERVAL_METRICS=CONFIG_TRN01_CALLBACK_INTERVAL_METRICS=y"
  set "TRN01_EXPECTED_BOUNDARY_METRICS_OFF=# CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS is not set"
  set "TRN01_EXPECTED_CPU_FREQ=CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ=240"
  set "TRN01_EXPECTED_MIC_CORE=CONFIG_UAC_MIC_TASK_CORE=1"
  set "TRN01_EXPECTED_PM_SETTING=# CONFIG_PM_ENABLE is not set"
) else if /I "%TRN01_PROFILE%"=="perf-boundary" (
  set "TRN01_SDKCONFIG_DEFAULTS=%~dp0sdkconfig.defaults;%~dp0sdkconfig.mic-1ms.defaults;%~dp0sdkconfig.performance.defaults;%~dp0sdkconfig.callback-metrics.defaults;%~dp0sdkconfig.callback-interval-metrics.defaults;%~dp0sdkconfig.callback-boundary-metrics.defaults"
  set "TRN01_SDKCONFIG=%~dp0sdkconfig.perf-boundary"
  set "TRN01_BUILD_DIR=build-perf-boundary"
  set "TRN01_EXPECTED_MIC_INTERVAL_MS=1"
  set "TRN01_EXPECTED_METRICS=CONFIG_TRN01_CALLBACK_METRICS=y"
  set "TRN01_EXPECTED_INTERVAL_METRICS=CONFIG_TRN01_CALLBACK_INTERVAL_METRICS=y"
  set "TRN01_EXPECTED_BOUNDARY_METRICS=CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS=y"
  set "TRN01_EXPECTED_CPU_FREQ=CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ=240"
  set "TRN01_EXPECTED_MIC_CORE=CONFIG_UAC_MIC_TASK_CORE=1"
  set "TRN01_EXPECTED_PM_SETTING=# CONFIG_PM_ENABLE is not set"
) else if /I "%TRN01_PROFILE%"=="perf-report3" (
  set "TRN01_SDKCONFIG_DEFAULTS=%~dp0sdkconfig.defaults;%~dp0sdkconfig.mic-1ms.defaults;%~dp0sdkconfig.performance.defaults;%~dp0sdkconfig.callback-metrics.defaults"
  set "TRN01_SDKCONFIG=%~dp0sdkconfig.perf-report3"
  set "TRN01_BUILD_DIR=build-perf-report3"
  set "TRN01_EXPECTED_MIC_INTERVAL_MS=1"
  set "TRN01_EXPECTED_METRICS=CONFIG_TRN01_CALLBACK_METRICS=y"
  set "TRN01_EXPECTED_INTERVAL_METRICS_OFF=# CONFIG_TRN01_CALLBACK_INTERVAL_METRICS is not set"
  set "TRN01_EXPECTED_CPU_FREQ=CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ=240"
  set "TRN01_EXPECTED_MIC_CORE=CONFIG_UAC_MIC_TASK_CORE=1"
  set "TRN01_EXPECTED_PM_SETTING=# CONFIG_PM_ENABLE is not set"
) else if /I "%TRN01_PROFILE%"=="perf-control" (
  set "TRN01_SDKCONFIG_DEFAULTS=%~dp0sdkconfig.defaults;%~dp0sdkconfig.mic-1ms.defaults;%~dp0sdkconfig.performance.defaults"
  set "TRN01_SDKCONFIG=%~dp0sdkconfig.perf-control"
  set "TRN01_BUILD_DIR=build-perf-control"
  set "TRN01_EXPECTED_MIC_INTERVAL_MS=1"
  set "TRN01_EXPECTED_CPU_FREQ=CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ=240"
  set "TRN01_EXPECTED_MIC_CORE=CONFIG_UAC_MIC_TASK_CORE=1"
  set "TRN01_EXPECTED_PM_SETTING=# CONFIG_PM_ENABLE is not set"
  set "TRN01_EXPECTED_METRICS_OFF=# CONFIG_TRN01_CALLBACK_METRICS is not set"
) else if /I "%TRN01_PROFILE%"=="syn-r1" (
  set "TRN01_SDKCONFIG_DEFAULTS=%~dp0sdkconfig.defaults;%~dp0sdkconfig.syn-r1.defaults"
  set "TRN01_SDKCONFIG=%~dp0sdkconfig.syn-r1"
  set "TRN01_BUILD_DIR=build-syn-r1"
  set "TRN01_EXPECTED_MIC_INTERVAL_MS=10"
  set "TRN01_EXPECTED_RENDER=CONFIG_TRN01_RENDER_SYN_R1=y"
) else if /I "%TRN01_PROFILE%"=="syn-r2" (
  set "TRN01_SDKCONFIG_DEFAULTS=%~dp0sdkconfig.defaults;%~dp0sdkconfig.syn-r2.defaults"
  set "TRN01_SDKCONFIG=%~dp0sdkconfig.syn-r2"
  set "TRN01_BUILD_DIR=build-syn-r2"
  set "TRN01_EXPECTED_MIC_INTERVAL_MS=10"
  set "TRN01_EXPECTED_RENDER=CONFIG_TRN01_RENDER_SYN_R2=y"
) else if /I "%TRN01_PROFILE%"=="syn-r3" (
  set "TRN01_SDKCONFIG_DEFAULTS=%~dp0sdkconfig.defaults;%~dp0sdkconfig.syn-r3.defaults"
  set "TRN01_SDKCONFIG=%~dp0sdkconfig.syn-r3"
  set "TRN01_BUILD_DIR=build-syn-r3"
  set "TRN01_EXPECTED_MIC_INTERVAL_MS=10"
  set "TRN01_EXPECTED_RENDER=CONFIG_TRN01_RENDER_SYN_R3=y"
) else (
  echo Usage: build.cmd [baseline^|mic-1ms^|phy-diag^|perf-control^|perf-report3^|perf^|perf-boundary^|syn-r1^|syn-r2^|syn-r3] 1>&2
  exit /b 2
)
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
echo Building TRN-01 profile "%TRN01_PROFILE%"
rem Each profile build directory already targets esp32s3 through the pinned defaults.
rem Avoid set-target on every run because it forces a fullclean. Reconfigure with
rem the selected profile and use the pinned Python entrypoint to preserve -D args.
python "%IDF_PATH%\tools\idf.py" -B "%TRN01_BUILD_DIR%" -D "SDKCONFIG=%TRN01_SDKCONFIG%" -D "SDKCONFIG_DEFAULTS=%TRN01_SDKCONFIG_DEFAULTS%" reconfigure
if errorlevel 1 (
  popd
  exit /b 1
)
python -c "import json, os, sys; description=json.load(open(sys.argv[1], encoding='utf-8')); actual=os.path.normcase(os.path.abspath(description['config_file'])); expected=os.path.normcase(os.path.abspath(sys.argv[2])); print('Effective sdkconfig: ' + description['config_file']); print('Expected sdkconfig: ' + sys.argv[2]); sys.exit(0 if actual == expected else 1)" "%TRN01_BUILD_DIR%\project_description.json" "%TRN01_SDKCONFIG%"
if errorlevel 1 (
  echo ESP-IDF configured the wrong sdkconfig file. Refusing to build profile "%TRN01_PROFILE%". 1>&2
  popd
  exit /b 1
)
python "%~dp0..\evidence\verify-profile-config.py" --header "%TRN01_BUILD_DIR%\config\sdkconfig.h" --profile "%TRN01_PROFILE%" --mic-interval-ms "%TRN01_EXPECTED_MIC_INTERVAL_MS%"
if errorlevel 1 (
  echo Effective compiled configuration does not match profile "%TRN01_PROFILE%". 1>&2
  popd
  exit /b 1
)
findstr /X /C:"CONFIG_UAC_MIC_INTERVAL_MS=%TRN01_EXPECTED_MIC_INTERVAL_MS%" "%TRN01_SDKCONFIG%" >nul
if errorlevel 1 (
  echo Expected CONFIG_UAC_MIC_INTERVAL_MS=%TRN01_EXPECTED_MIC_INTERVAL_MS% in "%TRN01_SDKCONFIG%" after reconfigure. Refusing to build the wrong profile. 1>&2
  popd
  exit /b 1
)
if defined TRN01_EXPECTED_RENDER (
  findstr /X /C:"%TRN01_EXPECTED_RENDER%" "%TRN01_SDKCONFIG%" >nul
  if errorlevel 1 (
    echo Expected renderer setting "%TRN01_EXPECTED_RENDER%" in "%TRN01_SDKCONFIG%". Refusing to build the wrong instrument. 1>&2
    popd
    exit /b 1
  )
)
if defined TRN01_EXPECTED_METRICS (
  findstr /X /C:"%TRN01_EXPECTED_METRICS%" "%TRN01_SDKCONFIG%" >nul
  if errorlevel 1 (
    echo Expected callback metrics setting "%TRN01_EXPECTED_METRICS%" in "%TRN01_SDKCONFIG%". Refusing to build the wrong profile. 1>&2
    popd
    exit /b 1
  )
)
if defined TRN01_EXPECTED_METRICS_OFF (
  findstr /X /C:"%TRN01_EXPECTED_METRICS_OFF%" "%TRN01_SDKCONFIG%" >nul
  if errorlevel 1 (
    echo Expected callback metrics to be disabled with "%TRN01_EXPECTED_METRICS_OFF%" in "%TRN01_SDKCONFIG%". Refusing an unmatched control build. 1>&2
    popd
    exit /b 1
  )
)
if defined TRN01_EXPECTED_INTERVAL_METRICS (
  findstr /X /C:"%TRN01_EXPECTED_INTERVAL_METRICS%" "%TRN01_SDKCONFIG%" >nul
  if errorlevel 1 (
    echo Expected callback interval metrics setting "%TRN01_EXPECTED_INTERVAL_METRICS%" in "%TRN01_SDKCONFIG%". Refusing to build the wrong profile. 1>&2
    popd
    exit /b 1
  )
)
if defined TRN01_EXPECTED_INTERVAL_METRICS_OFF (
  findstr /X /C:"%TRN01_EXPECTED_INTERVAL_METRICS_OFF%" "%TRN01_SDKCONFIG%" >nul
  if errorlevel 1 (
    echo Expected callback interval metrics to be disabled with "%TRN01_EXPECTED_INTERVAL_METRICS_OFF%" in "%TRN01_SDKCONFIG%". Refusing an unmatched profile. 1>&2
    popd
    exit /b 1
  )
)
if defined TRN01_EXPECTED_BOUNDARY_METRICS (
  findstr /X /C:"%TRN01_EXPECTED_BOUNDARY_METRICS%" "%TRN01_SDKCONFIG%" >nul
  if errorlevel 1 (
    echo Expected callback-boundary metrics setting "%TRN01_EXPECTED_BOUNDARY_METRICS%" in "%TRN01_SDKCONFIG%". Refusing to build the wrong profile. 1>&2
    popd
    exit /b 1
  )
)
if defined TRN01_EXPECTED_BOUNDARY_METRICS_OFF (
  findstr /X /C:"%TRN01_EXPECTED_BOUNDARY_METRICS_OFF%" "%TRN01_SDKCONFIG%" >nul
  if errorlevel 1 (
    echo Expected callback-boundary metrics to be disabled with "%TRN01_EXPECTED_BOUNDARY_METRICS_OFF%" in "%TRN01_SDKCONFIG%". Refusing an unmatched profile. 1>&2
    popd
    exit /b 1
  )
)
if defined TRN01_EXPECTED_CPU_FREQ (
  findstr /X /C:"%TRN01_EXPECTED_CPU_FREQ%" "%TRN01_SDKCONFIG%" >nul
  if errorlevel 1 (
    echo Expected CPU clock setting "%TRN01_EXPECTED_CPU_FREQ%" in "%TRN01_SDKCONFIG%". Refusing to build the wrong profile. 1>&2
    popd
    exit /b 1
  )
)
if defined TRN01_EXPECTED_MIC_CORE (
  findstr /X /C:"%TRN01_EXPECTED_MIC_CORE%" "%TRN01_SDKCONFIG%" >nul
  if errorlevel 1 (
    echo Expected microphone task affinity "%TRN01_EXPECTED_MIC_CORE%" in "%TRN01_SDKCONFIG%". Refusing to build unreliable cycle-counter timing. 1>&2
    popd
    exit /b 1
  )
)
if defined TRN01_EXPECTED_PM_SETTING (
  findstr /X /C:"%TRN01_EXPECTED_PM_SETTING%" "%TRN01_SDKCONFIG%" >nul
  if errorlevel 1 (
    echo Expected power-management setting "%TRN01_EXPECTED_PM_SETTING%" in "%TRN01_SDKCONFIG%". Refusing to build mismatched timing metrics. 1>&2
    popd
    exit /b 1
  )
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
python "%~dp0patches\apply_uac_capture_pacing_patch.py" "%~dp0managed_components\espressif__usb_device_uac"
if errorlevel 1 (
  popd
  exit /b 1
)
python "%~dp0patches\apply_uac_callback_boundary_patch.py" "%~dp0managed_components\espressif__usb_device_uac"
if errorlevel 1 (
  popd
  exit /b 1
)
python "%~dp0patches\apply_uac_usb_phy_result_patch.py" "%~dp0managed_components\espressif__usb_device_uac"
if errorlevel 1 (
  popd
  exit /b 1
)
python "%IDF_PATH%\tools\idf.py" -B "%TRN01_BUILD_DIR%" build
if errorlevel 1 (
  popd
  exit /b 1
)
python "%~dp0..\evidence\extract-descriptors.py" --elf "%TRN01_BUILD_DIR%\trn01_uac.elf" --firmware-image "%TRN01_BUILD_DIR%\trn01_uac.bin" --out "%TRN01_BUILD_DIR%\descriptor-evidence.json" --profile "%TRN01_PROFILE%" --mic-interval-ms "%TRN01_EXPECTED_MIC_INTERVAL_MS%" --sdkconfig "%TRN01_SDKCONFIG%"
set "BUILD_EXIT=%errorlevel%"
popd
exit /b %BUILD_EXIT%
