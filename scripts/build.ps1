$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

if (Test-Path build) { Remove-Item build -Recurse -Force }
New-Item -ItemType Directory -Path build\package | Out-Null

python -m pip install -r functions\requirements.txt -t build\package --upgrade --quiet
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

Copy-Item functions\src\* build\package -Recurse
Get-ChildItem build\package -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force

"OK: build\package is ready"
