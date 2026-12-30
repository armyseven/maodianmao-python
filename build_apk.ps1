<#
.SYNOPSIS
    在 Windows 上把 PyLearn 打包成 APK —— 通过 GitHub Actions 云端构建。

.DESCRIPTION
    为什么不在本机构建：
      Briefcase + Chaquopy 只支持 macOS arm64 / Linux x86_64。Windows 上跑
      gradle 缺 JDK 17 + Android SDK + NDK（约 2GB），且 Chaquopy 的原生
      build 脚本用 bash，本机跑不起来。

    所以走 GitHub Actions（Linux runner，官方镜像自带 JDK 17 + Android SDK）：
      1. push 代码到 main
      2. 触发 build-apk workflow
      3. 轮询构建状态
      4. 下载 APK 到 .\dist\

.PARAMETER Message
    commit message。默认自动生成（"chore: build apk <时间>"）。

.PARAMETER SkipPush
    不 push（代码已在远端时用，只触发构建 + 下载）。

.PARAMETER Token
    GitHub PAT。也可以设在环境变量 GITHUB_TOKEN 里。
    需要权限：repo（push）+ actions:write（触发 workflow）。

.PARAMETER Repo
    仓库名。默认 armyseven/maodianmao-python。

.EXAMPLE
    .\build_apk.ps1
    .\build_apk.ps1 -Message "fix: 修个 bug"
    .\build_apk.ps1 -SkipPush          # 只触发构建
    $env:GITHUB_TOKEN = "ghp_xxx"; .\build_apk.ps1

.NOTES
    第一次用：先在 GitHub 建 PAT（Settings → Developer settings →
    Personal access tokens → Tokens (classic)），勾 repo + workflow。
    然后 `git config --global credential.helper manager` 或把 token 设进环境变量。
#>

[CmdletBinding()]
param(
    [string]$Message = "",
    [switch]$SkipPush,
    [string]$Token = $env:GITHUB_TOKEN,
    [string]$Repo = "armyseven/maodianmao-python"
)

$ErrorActionPreference = "Stop"
$emoji = @{ ok = "[OK]"; warn = "[!]"; err = "[X]"; info = "[..]" }

function Write-Step($msg) { Write-Host "`n$($emoji.info) $msg" -ForegroundColor Cyan }
function Write-Good($msg) { Write-Host "   $($emoji.ok) $msg" -ForegroundColor Green }
function Write-Warn($msg) { Write-Host "   $($emoji.warn) $msg" -ForegroundColor Yellow }
function Write-Bad($msg)  { Write-Host "   $($emoji.err) $msg" -ForegroundColor Red }

$repoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $repoRoot
try {
    # ---------- 0. 前置检查 ----------
    Write-Step "检查环境"
    if (-not $Token) {
        Write-Bad "没有 GitHub token"
        Write-Host @"

  需要 Personal Access Token（勾 repo + workflow 权限）：
    1. 打开 https://github.com/settings/tokens/new
    2. Note 填 "pylearn build"，勾选 repo、workflow
    3. 生成后复制

  用法（二选一）：
    $env:GITHUB_TOKEN = "ghp_xxx"
    .\build_apk.ps1 -Token "ghp_xxx"

  或者改用 SSH key 认证 push（推荐，见 WINDOWS.md）：
    1. GitHub → Settings → SSH and GPG keys → New SSH key
    2. 把 ~/.ssh/id_ed25519.pub 的内容粘进去
    3. 然后只跑 build_apk.ps1 -SkipPush（push 走 SSH，触发构建用网页）

"@
        exit 1
    }
    Write-Good "token 已提供（$($Token.Substring(0,4))...）"

    $headers = @{
        "Authorization" = "Bearer $Token"
        "Accept"        = "application/vnd.github+json"
        "X-GitHub-Api-Version" = "2022-11-28"
    }
    # 验证 token 有效
    try {
        $null = Invoke-RestMethod -Uri "https://api.github.com/user" -Headers $headers
        Write-Good "token 有效"
    } catch {
        Write-Bad "token 无效：$($_.Exception.Message)"
        exit 1
    }

    # 检查仓库
    try {
        $repoInfo = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo" -Headers $headers
        Write-Good "仓库可访问：$($repoInfo.full_name)"
    } catch {
        Write-Bad "仓库 $Repo 访问失败：$($_.Exception.Message)"
        exit 1
    }

    # ---------- 1. 跑测试（可选，快速止损） ----------
    Write-Step "跑测试"
    $py = Join-Path $repoRoot ".venv-win\Scripts\python.exe"
    if (Test-Path $py) {
        & $py -m pytest tests/ -q 2>&1 | Select-Object -Last 3
        if ($LASTEXITCODE -ne 0) {
            Write-Warn "测试有失败。仍要继续打包吗？(输入 y 继续，其他退出)"
            $answer = Read-Host
            if ($answer -ne "y") { exit 1 }
        } else {
            Write-Good "测试全绿"
        }
    } else {
        Write-Warn "没找到 .venv-win，跳过测试"
    }

    # ---------- 2. 提交 + push ----------
    if (-not $SkipPush) {
        Write-Step "提交并 push"
        if ($Message -eq "") {
            $Message = "chore: build apk $(Get-Date -Format 'yyyy-MM-dd HH:mm')"
        }

        git add -A
        $status = git status --porcelain
        if ($status) {
            git commit -q -m $Message
            Write-Good "已提交：$Message"
        } else {
            Write-Good "没有新改动，跳过提交"
        }

        Write-Host "   push 中..."
        git push origin main 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-Bad "push 失败。可能原因："
            Write-Host "     - 凭证问题：跑 git push 看具体报错"
            Write-Host "     - 网络问题：git config http.proxy http://127.0.0.1:7897"
            exit 1
        }
        Write-Good "已推送到 origin/main"
    } else {
        Write-Warn "跳过 push（-SkipPush）"
    }

    # ---------- 3. 触发 workflow ----------
    Write-Step "触发 GitHub Actions 构建"
    $dispatch = @{
        ref = "main"
        inputs = @{ version_suffix = "" }
    } | ConvertTo-Json -Depth 5

    try {
        Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo/actions/workflows/build-apk.yml/dispatches" `
            -Method Post -Headers $headers -Body $dispatch -ContentType "application/json" | Out-Null
        Write-Good "已触发 build-apk workflow"
    } catch {
        Write-Bad "触发失败：$($_.Exception.Message)"
        Write-Host "   如果报 404：workflow 文件名不对，或 token 缺 workflow 权限"
        exit 1
    }

    # ---------- 4. 轮询构建状态 ----------
    Write-Step "等待构建（通常 5-10 分钟，别关窗口）"
    Start-Sleep -Seconds 15

    $runId = $null
    for ($i = 0; $i -lt 120; $i++) {
        Start-Sleep -Seconds 15
        $runs = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo/actions/workflows/build-apk.yml/runs?per_page=5" -Headers $headers
        $run = $runs.workflow_runs | Where-Object { $_.event -eq "workflow_dispatch" } | Select-Object -First 1

        if ($run) {
            $runId = $run.id
            $pct = if ($run.run_attempt -gt 1) { "(第 $($run.run_attempt) 次尝试)" } else { "" }
            $elapsed = [math]::Round(((Get-Date) - [datetime]$run.created_at).TotalMinutes, 1)
            Write-Host ("   [{0,3}s] {1,-12} {2} {3}" -f ($i * 15 + 15), $run.status, $run.conclusion, $pct) -NoNewline

            if ($run.status -eq "completed") {
                Write-Host ""
                if ($run.conclusion -eq "success") {
                    Write-Good "构建成功（耗时 $elapsed 分钟）"
                    break
                } else {
                    Write-Bad "构建失败：$($run.conclusion)"
                    Write-Host "   日志：$($run.html_url)"
                    exit 1
                }
            }
            Write-Host ""
        }
    }

    if (-not $runId) { Write-Bad "没找到这次的 workflow run"; exit 1 }

    # ---------- 5. 下载 APK ----------
    Write-Step "下载 APK"
    $artifacts = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo/actions/runs/$runId/artifacts" -Headers $headers
    $artifact = $artifacts.artifacts | Where-Object { $_.name -eq "pylearn-apk" } | Select-Object -First 1
    if (-not $artifact) {
        Write-Bad "没找到 artifact（pylearn-apk）"
        exit 1
    }
    Write-Good "找到 artifact：$($artifact.name) ($([math]::Round($artifact.size_in_bytes / 1MB, 1)) MB)"

    $dist = Join-Path $repoRoot "dist"
    New-Item -ItemType Directory -Force -Path $dist | Out-Null
    $zipPath = Join-Path $dist "pylearn-apk.zip"
    $zipUrl = "https://api.github.com/repos/$Repo/actions/artifacts/$($artifact.id)/zip"

    Invoke-RestMethod -Uri $zipUrl -Headers $headers -OutFile $zipPath
    Expand-Archive -Path $zipPath -DestinationPath $dist -Force
    Remove-Item $zipPath -Force

    $apk = Get-ChildItem -Path $dist -Filter "*.apk" -Recurse | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $apk) {
        Write-Bad "下载了但没找到 .apk 文件"
        exit 1
    }
    Write-Good "APK 已保存：$($apk.FullName)"
    Write-Host ""
    Write-Host "   大小：$([math]::Round($apk.Length / 1MB, 1)) MB" -ForegroundColor Gray
    Write-Host "   安装：adb install -r `"$($apk.FullName)`"" -ForegroundColor Gray
    Write-Host "   或：传到手机，用文件管理器点开安装" -ForegroundColor Gray
    Write-Host ""
    Write-Good "全部完成"

} finally {
    Pop-Location
}
