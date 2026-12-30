# W# Windows 上使用 PyLearn

> 这份文档面向 **Windows 11** 开发机。Mac 相关内容见文末「与 Mac 的分工」。

---

## 一、3 步跑起来

```powershell
cd D:\BaiduSyncdisk\tools_for_python_own\102-learnpythonapk_win11

# 1. 建虚拟环境（只需一次）
uv venv .venv-win --python 3.12
uv pip install -e ".[dev]" --python .venv-win\Scripts\python.exe

# 2. 启动
.\start.bat

# 3. 浏览器打开
#    http://127.0.0.1:8770
```

停服务：`.\stop.bat`

---

## 二、环境要求

| 项 | 版本 | 说明 |
|---|---|---|
| 系统 | Windows 10 1809+ / 11 | 实测 Win11 26200 |
| Python | 3.12 | uv 会自动下载，不用自己装 |
| [uv](https://docs.astral.sh/uv/) | 最新 | 包管理 + 环境管理 |
| Git | 2.40+ | Git Bash 会一起装 |

**不需要**：JDK、Android SDK、NDK、Xcode —— 这些只在打包 APK 时需要，而打包走云端（见第五节）。

### 装 uv（如果还没有）

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

装完重开终端，`uv --version` 应该能跑。

---

## 三、日常开发循环

```powershell
# 改完代码 → 停 → 起（静态文件改动必须重启，Python 也同理）
.\stop.bat
.\start.bat
```

**为什么必须重启**：`app.css` / `app.js` 是按 `build_id` 做缓存的，不重启浏览器可能拿旧版。

### 只看日志，不启动

```powershell
.\start.bat          # 前台跑，Ctrl+C 停
```

---

## 四、跑测试

```powershell
# 全量（432 项，约 90 秒）
.\test.bat

# 或者手动
.venv-win\Scripts\python.exe -m pytest tests/ -q --basetemp=.\.pytest-tmp

# 单个文件
.venv-win\Scripts\python.exe -m pytest tests/test_checkin.py -q --basetemp=.\.pytest-tmp
```

> `--basetemp` **必须带**。不带的话 pytest 用 `%TEMP%\pytest-of-<user>`，在 Windows 上偶发
> `FileExistsError`（上一次异常退出的残留目录）。

### 题库校验（改了题库才需要）

```powershell
.venv-win\Scripts\python.exe scripts\check_bank.py          # 抽查（约 40 秒）
.venv-win\Scripts\python.exe scripts\check_bank.py --full   # 全量（约 5 分钟）
```

---

## 五、打包 APK（**不需要 Mac**）

### 原理

Briefcase + Chaquopy **只支持 macOS arm64 / Linux x86_64**，Windows 本机跑不了
（缺 JDK 17 + Android SDK + NDK，约 2GB，且 Chaquopy 的 native 构建脚本是 bash）。

所以我们用 **GitHub Actions 的 Linux runner** 打包 —— 它的官方镜像自带 JDK 17 和
Android SDK，什么都不用装。

```
Windows 改代码 → push → GitHub Actions 云端构建（5-10 分钟）→ 下载 APK
```

### 方式 A：一键脚本（推荐）

**第一次用**，先建一个 GitHub Token：

1. 打开 <https://github.com/settings/tokens/new>
2. Note 填 `pylearn build`
3. 勾选 **`repo`** 和 **`workflow`**
4. 生成后复制

然后：

```powershell
$env:GITHUB_TOKEN = "ghp_xxxxxxxx"
.\build_apk.ps1
```

脚本会依次：跑测试 → 提交 → push → 触发 workflow → 轮询状态 → 下载 APK 到 `.\dist\`。

其他用法：

```powershell
.\build_apk.ps1 -Message "fix: 修键盘遮挡"    # 指定 commit message
.\build_apk.ps1 -SkipPush                      # 代码已推送，只触发+下载
.\build_apk.ps1 -Token "ghp_xxx"               # 直接传 token
```

### 方式 B：网页手动触发

适合已经用 SSH 推过代码的情况：

1. 打开 <https://github.com/armyseven/maodianmao-python/actions/workflows/build-apk.yml>
2. 右边 **Run workflow** → `main` 分支 → **Run workflow**
3. 等 5-10 分钟，进去点这次运行
4. 页面底部 **Artifacts** → 点 `pylearn-apk` 下载 zip
5. 解压得到 `PyLearn-<版本>-arm64-v8a-debug.apk`

### 方式 C：推 tag（自动发 Release）

```bash
git tag v0.2.8
git push origin v0.2.8
```

会自动构建 + 创建一个带 APK 附件的 Release。

### 装到手机

```powershell
# 有 adb 的话
adb install -r .\dist\PyLearn-0.2.8-arm64-v8a-debug.apk

# 或者：把 APK 发到手机（微信/网盘/USB），用文件管理器点开安装
# 第一次要在「设置 → 安全」里允许安装未知来源应用
```

### 关于签名

出来的 APK 是 **debug 签名**：

- ✅ 能安装、能正常用
- ❌ **不能上架** Google Play
- ⚠️ 和正式签名的版本**不能共存**（同一包名，签名不同 → 装覆盖会失败，要先卸载）

要上架需要配 keystore，见 `HANDOFF.md` 第 8.5 节。

---

## 六、Windows 特有的坑（都踩过）

| 现象 | 原因 | 解法 |
|---|---|---|
| `pytest` 报 `FileExistsError: ...pytest-of-...` | 上次异常退出的临时目录残留 | 加 `--basetemp=.\.pytest-tmp` |
| 改了 CSS/JS 没变化 | 浏览器缓存（`build_id` 驱动的版本号没变） | 停服务重起，或 Ctrl+Shift+R 强刷 |
| `start.bat` 报端口占用 | 上次没退干净 | `.\stop.bat`，或任务管理器杀 python |
| PowerShell 里中文乱码 | 控制台代码页 | 脚本都设了 `chcp 65001`，正常不该遇到 |
| 在 `D:\BaiduSyncdisk\...` 下启动慢 | 百度网盘同步盘有文件 IO 延迟 | 不影响正确性；要更快可以复制到非同步目录 |
| `git push` 报 `Connection was reset` | GitHub 直连被重置 | `git config http.proxy http://127.0.0.1:7897`（按你的代理端口改） |
| `git push` 卡在问账号密码 | 没配凭证 | `git config --global credential.helper manager`，或用 SSH（见下） |

### 配 SSH 推送（一次配好永久免密）

```powershell
# 1. 看有没有 key
cat ~\.ssh\id_ed25519.pub

# 2. 没有就生成
ssh-keygen -t ed25519 -C "armyseven@company"

# 3. 把公钥内容加到
#    GitHub → Settings → SSH and GPG keys → New SSH key

# 4. 测试
ssh -T git@github.com
# 看到 "Hi armyseven! You've successfully authenticated" 就成了

# 5. 改 remote 用 SSH
git remote set-url origin git@github.com:armyseven/maodianmao-python.git
```

---

## 七、数据存在哪

| 平台 | 路径 |
|---|---|
| Windows | `%LOCALAPPDATA%\pylearn\` → `C:\Users\<你>\AppData\Local\pylearn\` |
| Windows（旧版） | `~\.local\share\pylearn\` —— 如果这里有数据，程序会继续用它（不丢进度） |
| Android | App 私有目录（`$HOME/pylearn`） |
| macOS / Linux | `~/.local/share/pylearn/` |

里面主要是 `progress.db`（学习进度、打卡记录）。删了会清空进度。

---

## 八、与 Mac 的分工

**两边是同一份代码**，`git` 同步。区别只在构建：

| 活 | Windows | Mac |
|---|---|---|
| 改代码、跑测试、起本地服务 | ✅ | ✅ |
| 打包 APK | 走 GitHub Actions（云） | 本机直接 `bash build_apk.sh` |
| 生成图标（需 Pillow） | ✅ | ✅ |
| 提交代码 | ✅ | ✅ |

### 什么时候还是得用 Mac

| 场景 | 原因 |
|---|---|
| **改完立刻要看真机效果** | Actions 构建要 5-10 分钟，Mac 本机 3 分钟 |
| **上架 Google Play** | 需要 release keystore，签发流程在 Mac 上配更顺手 |
| **调 Android 原生层** | 改 `AndroidManifest.xml` / Gradle 配置要反复构建，Mac 上快 |

如果只是「改代码 → 出个包试试」，Windows + Actions 完全够。

---

## 九、一条命令自检

不确定环境对不对，跑：

```powershell
.\doctor.ps1
```

它会检查：Python / uv / 依赖 / 字体 / 端口 / 数据目录 / GitHub 连通性，
最后告诉你「能开发」「能打包」分别缺什么。
