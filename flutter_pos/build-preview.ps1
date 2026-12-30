$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    flutter build web --base-href /assets/pharmacy_bd/mobile/
    if ($LASTEXITCODE -ne 0) { throw 'Flutter web build failed.' }
    $target = Join-Path $PSScriptRoot '..\pharmacy_bd\pharmacy_bd\public\mobile'
    New-Item -ItemType Directory -Force -Path $target | Out-Null
    Copy-Item -Path '.\build\web\*' -Destination $target -Recurse -Force
    Write-Host 'Open http://pharmacy-a.localhost:8000/mobile'
} finally { Pop-Location }
