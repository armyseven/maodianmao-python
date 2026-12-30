<#
.SYNOPSIS
    启动 PyLearn 本地服务（Windows）。

.DESCRIPTION
    前台运行，Ctrl+C 停止。会把 PID 写到 .pylearn.pid，供 stop.ps1 用。
    为什么不用 netstat 找进程：Win11 26200 上 netstat / Get-NetTCPConnection
    都看不到 Python 绑定的回环监听端口（实测），只能靠 PID 文件。

.EXAMPLE
    .\start.ps1
    .\start.ps1 -OpenBrowser
    .\start.ps1 -Port 8780
#>
[CmdletBinding()]
param(
    [int]$Port = 8770,
    [switch]$OpenBrowser
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $root
try {
    $py = Join-Path $root ".venv-win\Scripts\python.exe"
    if (-not (Test-Path $py)) {
        Write-Host "[X] 找不到虚拟环境：$py" -ForegroundColor Red
        Write-Host "    先跑：uv venv .venv-win --python 3.12" -ForegroundColor Yellow
        Write-Host "    然后：uv pip install -e `"[dev]`" --python .venv-win\Scripts\python.exe" -ForegroundColor Yellow
        exit 1
    }

    # 端口是否被占：连一下就知道（比 netstat 可靠）
    $busy = $false
    try {
        $c = New-Object System.Net.Sockets.TcpClient
        $t = $c.BeginConnect("127.0.0.1", $Port, $null, $null)
        if ($t.AsyncWaitHandle.WaitOne(400)) {
            try { $c.EndConnect($t); $busy = $true } catch { }
        }
        $c.Close()
    } catch { }
    if ($busy) {
        Write-Host "[!] 端口 $Port 已被占用" -ForegroundColor Yellow
        Write-Host "    如果是我上次没退干净，跑 .\stop.ps1 再试" -ForegroundColor Gray
        exit 1
    }

    # 写 PID 前先看看有没有旧的
    $pidFile = Join-Path $root ".pylearn.pid"
    if (Test-Path $pidFile) { Remove-Item $pidFile -Force }

    Write-Host ""
    Write-Host "  启动 PyLearn  (端口 $Port)" -ForegroundColor Cyan
    Write-Host "  http://127.0.0.1:$Port" -ForegroundColor Cyan
    Write-Host "  Ctrl+C 停止`n" -ForegroundColor Gray

    if ($OpenBrowser) {
        Start-Process "http://127.0.0.1:$Port"
    }

    # 前台跑，Ctrl+C 直接结束
    $proc = Start-Process -FilePath $py -ArgumentList "-m", "pylearn" `
        -NoNewWindow -PassThru -WorkingDirectory $root
    $proc.Id | Out-File -FilePath $pidFile -Encoding ascii

    # 等它起来再提示（最多 10 秒）
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Milliseconds 250
        try {
            $r = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 1 -UseBasicParsing
            if ($r.StatusCode -eq 200) {
                Write-Host "  [OK] 已就绪（PID $($proc.Id)）`n" -ForegroundColor Green
                break
            }
        } catch { }
    }

    $proc.WaitForExit()
} finally {
    $pidFile = Join-Path $root ".pylearn.pid"
    if (Test-Path $pidFile) { Remove-Item $pidFile -Force }
    Pop-Location
}
