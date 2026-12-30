<#
.SYNOPSIS
    Windows 环境自检：一条命令告诉你「能开发吗」「能打包吗」还缺什么。

.EXAMPLE
    .\doctor.ps1
#>

$ErrorActionPreference = "Continue"
$script:problems = @()
$script:warnings = @()

function Check($name, $ok, $detail = "", $critical = $true) {
    if ($ok) {
        Write-Host "  [OK] $name" -ForegroundColor Green
        if ($detail) { Write-Host "       $detail" -ForegroundColor Gray }
    } else {
        $mark = if ($critical) { "[X]" } else { "[!]" }
        $color = if ($critical) { "Red" } else { "Yellow" }
        Write-Host "  $mark $name" -ForegroundColor $color
        if ($detail) { Write-Host "       $detail" -ForegroundColor Gray }
        if ($critical) { $script:problems += $name } else { $script:warnings += $name }
    }
}

Write-Host ""
Write-Host "=== PyLearn Windows 环境自检 ===" -ForegroundColor Cyan
Write-Host ""

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $root
try {
    # ---- 1. 基础工具 ----
    Write-Host "[1] 基础工具" -ForegroundColor Yellow
    $uv = Get-Command uv -ErrorAction SilentlyContinue
    Check "uv 已安装" ([bool]$uv) $(if ($uv) { (uv --version) } else { "装法：powershell -c `"irm https://astral.sh/uv/install.ps1 | iex`"" })

    $git = Get-Command git -ErrorAction SilentlyContinue
    Check "git 已安装" ([bool]$git) $(if ($git) { (git --version) } else { "" })

    # ---- 2. Python 环境 ----
    Write-Host ""
    Write-Host "[2] Python 环境" -ForegroundColor Yellow
    $py = Join-Path $root ".venv-win\Scripts\python.exe"
    Check ".venv-win 存在" (Test-Path $py) $(if (Test-Path $py) { "" } else { "跑：uv venv .venv-win --python 3.12" })

    if (Test-Path $py) {
        $ver = & $py --version 2>&1
        # 本机开发 3.11+ 都行（实测 3.14 跑 432 测试全绿）。
        # Briefcase/Chaquopy 打包要求 3.12，但那发生在 GitHub Actions 的
        # Linux runner 上（workflow 里钉死 3.12），跟本机版本无关。
        $verOk = ($ver -match "3\.(1[1-9]|[2-9][0-9])")
        Check "Python 版本（3.11+ 可开发）" $verOk $ver

        # 关键依赖
        $deps = @("jinja2", "markdown", "PIL")
        $missing = @()
        foreach ($d in $deps) {
            & $py -c "import $d" 2>&1 | Out-Null
            if ($LASTEXITCODE -ne 0) { $missing += $d }
        }
        Check "关键依赖（jinja2 / markdown / pillow）" ($missing.Count -eq 0) `
            $(if ($missing.Count -eq 0) { "" } else { "缺：$($missing -join ', ')。跑：uv pip install -e `"[dev]`" --python .venv-win\Scripts\python.exe" })

        # 能 import 主包
        & $py -c "import sys; sys.path.insert(0,'.'); import pylearn.server; print('ok')" 2>&1 | Out-Null
        Check "pylearn 能导入" ($LASTEXITCODE -eq 0) $(if ($LASTEXITCODE -ne 0) { "跑一次看报错：$py -c `"import sys; sys.path.insert(0,'.'); import pylearn.server`"" } else { "" })
    }

    # ---- 3. 资源文件 ----
    Write-Host ""
    Write-Host "[3] 资源文件" -ForegroundColor Yellow
    $font = Join-Path $root "pylearn\assets\cjk-subset.ttf"
    Check "自带中文字体 cjk-subset.ttf" (Test-Path $font) $(if (Test-Path $font) { "$([math]::Round((Get-Item $font).Length/1MB,1)) MB" } else { "缺字体 → PDF 导出会退化成空白。跑：git checkout -- pylearn/assets/cjk-subset.ttf" })

    $stages = (Get-ChildItem (Join-Path $root "data\curriculum\stage-*.json") -ErrorAction SilentlyContinue).Count
    Check "课程数据 stage-*.json" ($stages -ge 10) "$stages / 10 个"

    # Windows 中文字体（兜底用，有自带字体就不影响）
    $sysFonts = @("simhei.ttf", "msyh.ttc") | ForEach-Object { Join-Path $env:WINDIR "Fonts\$_" } | Where-Object { Test-Path $_ }
    Check "系统中文字体（兜底）" ($sysFonts.Count -gt 0) $(if ($sysFonts.Count -gt 0) { "$($sysFonts.Count) 个可用" } else { "没有 —— 不影响，自带字体优先" }) $false

    # ---- 4. 端口 ----
    Write-Host ""
    Write-Host "[4] 端口占用" -ForegroundColor Yellow
    $portBusy = $false
    try {
        $c = New-Object System.Net.Sockets.TcpClient
        $task = $c.BeginConnect("127.0.0.1", 8770, $null, $null)
        if ($task.AsyncWaitHandle.WaitOne(500)) {
            try { $c.EndConnect($task); $portBusy = $true } catch { }
        }
        $c.Close()
    } catch { }
    Check "端口 8770 空闲" (-not $portBusy) $(if ($portBusy) { "已被占用（可能上次的进程没退）→ 跑 .\stop.bat" } else { "" })

    # ---- 5. 数据目录 ----
    Write-Host ""
    Write-Host "[5] 数据目录" -ForegroundColor Yellow
    $newDir = Join-Path $env:LOCALAPPDATA "pylearn"
    $legacyDir = Join-Path $HOME ".local\share\pylearn"
    if (Test-Path $newDir) {
        $db = Join-Path $newDir "progress.db"
        Check "数据目录（%LOCALAPPDATA%\pylearn）" $true $(if (Test-Path $db) { "progress.db $((Get-Item $db).Length/1KB) KB" } else { "还没建库（首次运行自动建）" })
    } elseif (Test-Path $legacyDir) {
        Check "数据目录（旧路径 ~/.local/share/pylearn）" $true "兼容沿用，进度不会丢"
    } else {
        Check "数据目录" $true "还没创建（首次运行自动建）"
    }

    # ---- 6. GitHub 连通性 ----
    Write-Host ""
    Write-Host "[6] GitHub（打包 APK 需要）" -ForegroundColor Yellow
    $netOk = $false
    try {
        $r = Invoke-WebRequest -Uri "https://api.github.com" -Method Head -TimeoutSec 8 -UseBasicParsing
        $netOk = ($r.StatusCode -eq 200)
    } catch { $netOk = $false }
    Check "能连 api.github.com" $netOk $(if (-not $netOk) { "连不上 → 配代理：git config http.proxy http://127.0.0.1:7897" } else { "" }) $false

    $remote = (git remote get-url origin 2>$null)
    Check "配置了 origin" ([bool]$remote) $remote

    if ($remote -match "^git@") {
        $sshOut = ssh -o StrictHostKeyChecking=no -o ConnectTimeout=8 -T git@github.com 2>&1
        $sshOk = ($sshOut -match "successfully authenticated")
        Check "SSH 能认证" $sshOk $(if (-not $sshOk) { "公钥没加到 GitHub → 把 ~/.ssh/id_ed25519.pub 加到 Settings → SSH keys" } else { "" }) $false
    } else {
        $token = $env:GITHUB_TOKEN
        Check "HTTPS + token" ([bool]$token) $(if ($token) { "GITHUB_TOKEN 已设置" } else { "没设 GITHUB_TOKEN。打包脚本会用：`$env:GITHUB_TOKEN = `"ghp_xxx`"" }) $false
    }

    # ---- 7. 结论 ----
    Write-Host ""
    Write-Host "=== 结论 ===" -ForegroundColor Cyan
    if ($script:problems.Count -eq 0) {
        Write-Host "  能开发：是" -ForegroundColor Green
    } else {
        Write-Host "  能开发：否" -ForegroundColor Red
        foreach ($p in $script:problems) { Write-Host "     - $p" -ForegroundColor Red }
    }

    $canBuild = ($script:problems.Count -eq 0) -and $netOk
    if ($canBuild) {
        Write-Host "  能打包（GitHub Actions）：是" -ForegroundColor Green
        Write-Host "    跑：.\build_apk.ps1" -ForegroundColor Gray
    } else {
        Write-Host "  能打包（GitHub Actions）：否" -ForegroundColor Red
        if (-not $netOk) { Write-Host "     - 连不上 GitHub" -ForegroundColor Red }
        foreach ($p in $script:problems) { Write-Host "     - $p" -ForegroundColor Red }
    }

    if ($script:warnings.Count -gt 0) {
        Write-Host ""
        Write-Host "  可优化项（不阻塞）：" -ForegroundColor Yellow
        foreach ($w in $script:warnings) { Write-Host "     - $w" -ForegroundColor Yellow }
    }

    Write-Host ""
} finally {
    Pop-Location
}
