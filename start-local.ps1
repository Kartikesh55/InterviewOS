$ErrorActionPreference = 'Stop'
$data = Join-Path $env:LOCALAPPDATA 'InterviewOS\pg18'
$ctl = Join-Path $env:ProgramFiles 'PostgreSQL\18\bin\pg_ctl.exe'
if (!(Test-Path "$data\PG_VERSION")) { throw "Missing local database at $data. See README.md for manual setup." }
& $ctl -D $data status
if ($LASTEXITCODE -ne 0) {
    & $ctl -D $data -l "$data\server.log" -w start
    if ($LASTEXITCODE -ne 0) { throw "PostgreSQL startup failed. Check $data\server.log" }
}
& "$PSScriptRoot\backend\scripts\start-dev.ps1"
