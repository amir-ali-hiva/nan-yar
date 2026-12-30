$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
$manage = Join-Path $root 'backend\manage.py'
if (-not (Test-Path -LiteralPath $python)) { throw 'Create the virtual environment first. See README.md.' }
if ($env:PGDATABASE) { throw 'This local demo uses SQLite. Run it in a shell without PGDATABASE.' }
$previous = $env:NANYAR_ENV
$env:NANYAR_ENV = 'local'
try {
    & $python $manage migrate --noinput
    if ($LASTEXITCODE) { throw 'Migration failed' }
    & $python $manage seed_demo
    if ($LASTEXITCODE) { throw 'Demo data setup failed' }
    & $python $manage runserver 127.0.0.1:8000 --noreload
} finally {
    $env:NANYAR_ENV = $previous
}
