# Run everything that must be green before a change is considered done.
Set-Location (Split-Path $PSScriptRoot -Parent)
$env:SECRET_KEY = "check-script-key"

function Step($name, [scriptblock]$cmd) {
    Write-Host "== $name" -ForegroundColor Cyan
    & $cmd
    if ($LASTEXITCODE -ne 0) { Write-Host "FAILED: $name" -ForegroundColor Red; exit 1 }
}

Step "ruff check"      { .venv\Scripts\ruff check . }
Step "ruff format"     { .venv\Scripts\ruff format --check . }
Step "django check"    { .venv\Scripts\python manage.py check }
Step "migrations"      { .venv\Scripts\python manage.py makemigrations --check --dry-run }
Step "tests+coverage"  { .venv\Scripts\python -m pytest --cov -q }
Step "bandit"          { .venv\Scripts\bandit -q -r core workshop -x core\tests }
Write-Host "ALL CHECKS PASSED" -ForegroundColor Green
