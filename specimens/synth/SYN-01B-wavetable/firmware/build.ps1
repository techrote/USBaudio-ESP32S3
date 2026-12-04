param([ValidateSet("uac","midi")][string]$Profile="uac")
$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
$defaults="sdkconfig.defaults"
if ($Profile -eq "midi") { $defaults += ";sdkconfig.midi.defaults" }
$cfg="$PSScriptRoot/build/$Profile/sdkconfig"
idf.py -B "build/$Profile" -D "SDKCONFIG=$cfg" -D "SDKCONFIG_DEFAULTS=$defaults" set-target esp32s3
if ($LASTEXITCODE) { exit $LASTEXITCODE }
idf.py -B "build/$Profile" -D "SDKCONFIG=$cfg" -D "SDKCONFIG_DEFAULTS=$defaults" build
exit $LASTEXITCODE
