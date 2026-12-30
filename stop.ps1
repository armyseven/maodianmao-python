<#
.SYNOPSIS
    停止 PyLearn 本地服务（Windows）。

.DESCRIPTION
    优先按 .pylearn.pid 找进程；找不到就按「监听 8770 的 python.exe」兜底。
    兜底用 WMI 查 CommandLine 含 "pylearn" 的 python 进程，不会误杀别的 Python。

.EXAMPLE
    .\stop.ps1
#>
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$pidFile = Join-Path $root ".pylearn.pid"
$killed = 0

# 1. 按 PID 文件
if (Test-Path $pidFile) {
    $pidText = (Get-Content $pidFile -Raw).Trim()
    if ($pidText -match "^\d+$") {
        $proc = Get-Process -Id $pidText -ErrorAction SilentlyContinue
        if ($proc) {
            Stop-Process -Id $pidText -Force -ErrorAction SilentlyContinue
            Write-Host "  [OK] 已停止 PID $pidText" -ForegroundColor Green
            $killed++
        }
    }
    Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
}

# 2. 兜底：按命令行特征找（避开无关 Python 进程）
$candidates = Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match "pylearn" }

foreach ($c in $candidates) {
    if ($killed -gt 0 -and $c.ProcessId -eq $pidText) { continue }
    Stop-Process -Id $c.ProcessId -Force -ErrorAction SilentlyContinue
    Write-Host "  [OK] 已停止 PID $($c.ProcessId)（命令行含 pylearn）" -ForegroundColor Green
    $killed++
}

if ($killed -eq 0) {
    Write-Host "  没有找到正在运行的 PyLearn 进程" -ForegroundColor Yellow
} else {
    Start-Sleep -Milliseconds 400
    # 确认端口释放了
    $stillBusy = $false
    try {
        $c = New-Object System.Net.Sockets.TcpClient
        $t = $c.BeginConnect("127.0.0.1", 8770, $null, $null)
        if ($t.AsyncWaitHandle.WaitOne(400)) {
            try { $c.EndConnect($t); $stillBusy = $true } catch { }
        }
        $c.Close()
    } catch { }
    if ($stillBusy) {
        Write-Host "  [!] 端口 8770 仍被占用，可能有别的进程" -ForegroundColor Yellow
        Write-Host "      跑：Get-Process python* | Select Id,ProcessName,Path" -ForegroundColor Gray
    } else {
        Write-Host "  端口 8770 已释放" -ForegroundColor Green
    }
}
