<#
.SYNOPSIS
    跑 PyLearn 的测试（Windows）。

.DESCRIPTION
    必带 --basetemp：不带的话 pytest 用 %TEMP%\pytest-of-<user>，
    Windows 上偶发 FileExistsError（上次异常退出的残留目录）。

.PARAMETER Pattern
    只跑匹配的测试文件或关键字。例：-Pattern test_checkin 或 -Pattern "test_checkin.py"

.PARAMETER Full
    加上 --full 跑题库全量复验（约 5 分钟）。

.EXAMPLE
    .\test.ps1
    .\test.ps1 -Pattern test_checkin
    .\test.ps1 -Full
#>
[CmdletBinding()]
param(
    [string]$Pattern = "",
    [switch]$Full
)

$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $root
try {
    $py = Join-Path $root ".venv-win\Scripts\python.exe"
    if (-not (Test-Path $py)) {
        Write-Host "[X] 找不到 .venv-win\Scripts\python.exe" -ForegroundColor Red
        Write-Host "    先跑：uv venv .venv-win --python 3.12" -ForegroundColor Yellow
        exit 1
    }

    $tmp = Join-Path $root ".pytest-tmp"
    $args = @("-m", "pytest", "tests/", "-q", "--basetemp=$tmp")
    if ($Pattern) { $args += @("-k", $Pattern) }

    Write-Host ""
    Write-Host "  跑测试" -ForegroundColor Cyan
    if ($Pattern) { Write-Host "  过滤：$Pattern" -ForegroundColor Gray }
    Write-Host ""

    & $py @args
    $code = $LASTEXITCODE

    Write-Host ""
    if ($code -eq 0) {
        Write-Host "  [OK] 全绿" -ForegroundColor Green
    } else {
        Write-Host "  [X] 有失败（exit $code）" -ForegroundColor Red
    }

    # 题库全量复验是独立的脚本，跑起来很慢，单独提示
    if ($Full) {
        Write-Host ""
        Write-Host "  题库全量复验（约 5 分钟，别关窗口）" -ForegroundColor Cyan
        & $py "scripts\check_bank.py" --full
        if ($LASTEXITCODE -ne 0) { $code = $LASTEXITCODE }
    } else {
        Write-Host "  提示：改了题库就跑 .\test.ps1 -Full 做全量复验" -ForegroundColor Gray
    }

    Write-Host ""
    exit $code
} finally {
    Pop-Location
}
