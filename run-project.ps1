$ErrorActionPreference = 'Stop'
$docker = Get-Command docker -ErrorAction SilentlyContinue
if (-not $docker) {
    $dockerBin = Join-Path $env:ProgramFiles 'Docker\Docker\resources\bin'
    $env:PATH = "$dockerBin;$env:PATH"
}
Push-Location (Join-Path $PSScriptRoot 'trial')
try {
    docker compose up -d
    if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop, then run this script again.' }
    docker compose exec -T frappe pgrep -f '[f]rappe serve' *> $null
    if ($LASTEXITCODE -ne 0) {
        docker compose exec -d frappe bash scripts/start-local.sh
        if ($LASTEXITCODE -ne 0) { throw 'Could not start bench.' }
    }
    Write-Host 'Open http://pharmacy-a.localhost:8000'
    Write-Host 'Login: Administrator; password: ADMIN_PASSWORD in trial/.env'
    Write-Host 'Server log: trial/bench-start.log'
} finally {
    Pop-Location
}
