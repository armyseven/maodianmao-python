# H# HANDOFF — PyLearn / 锚点猫-python（原「凡人修仙传」）

> ## ⚠️ 平台说明（先读这段）
> **本副本 `102-learnpythonapk_win11` 是 Windows 工作副本**（Win11 开发机）。
> 所有命令用 PowerShell / `.\xxx.ps1`，**不是** `/Users/armyseven/...` 那套 Mac 路径。
>
> | 场景 | 用什么 |
> |---|---|
> | Windows 开发 / 测试 / 起服务 | 本文 + **`WINDOWS.md`**（平台专属细节） |
> | 打包 APK（不依赖 Mac） | `.\build_apk.ps1` → GitHub Actions 云端构建 |
> | macOS 开发 / 本机构建 | `101-learnpythonapk` 那份 + 本文后半 |
>
> **Windows 上的命令对照**：
> ```powershell
> .\start.ps1                                    # 起服务（Mac: ./start.sh）
> .\test.ps1                                     # 跑测试（Mac: uv run pytest）
> .\doctor.ps1                                   # 环境自检
> .\build_apk.ps1                                # 云端打包 APK
> # pytest 的 --basetemp 在 Windows 上用 .\.pytest-tmp（不是 /tmp）
> ```
>
> **本文档里的 Mac 路径 / bash 命令保留原样**（Mac 副本还在用），
> Windows 下按上表替换即可。

---

> **给接手 AI 的一句话**：这是个**离线刷题 App**（Python + Briefcase 打 Android APK），
> 最新已发布 **0.2.7**（`e431e76`，已推送 main），**432 项测试全绿**，工作区干净。
> 0.2.7 把语言课数从 50 提到 100（7 类），总题量 **110 万 → 180 万**。
>
> **接手先做四件事**（30 秒）：
> ```bash
> cd /Users/armyseven/Downloads/baidutongbu/tools_for_python_own/101-learnpythonapk
> uv run pytest -q --basetemp=/tmp/pylearn-pytest   # 应 432 passed（约 6 分钟）
> git log --oneline -3                              # 最新应是 e431e76
> git status --short                                # 应无输出
> grep -m1 '^version' pyproject.toml                # 应是 0.2.7
> ```
>
> **`--basetemp=/tmp/pylearn-pytest` 必须加** —— 不加会报
> `/private/var/folders/.../pytest-of-root` 的 `FileExistsError`（沙箱环境坑）。
>
> **然后按 `## 10` 决定做什么**：用户说「打包发布 / 发 0.2.8」才走 `### 8.5` 的发布 SOP；
> 用户提新需求就按 `## 3.5` 的「改哪里」对照表动手。**不要在没确认前自己改版本号、打 tag 或 push。**
>
> ✅ `v0.2.5` / `v0.2.6` / `v0.2.7` 三个 Release 都已发布，APK 资产已上传。
>
> **本地预览服务**：`./start.sh` 常驻在 `127.0.0.1:8770`（前台阻塞，需另开终端），
> `/me#update-block` 可直接点「检查更新」。
> 改了 `app.css` / `app.js` 后**必须重启服务**才生效；`start.sh` 检测到端口占用会报错退出。

**项目路径**：`/Users/armyseven/Downloads/baidutongbu/tools_for_python_own/101-learnpythonapk`
**仓库**：`github.com/armyseven/maodianmao-python`（分支 `main`）
**文档语言**：**中文**（用户硬要求）
**最后更新**：2026-12-29
**当前版本**：**0.2.7**（`versionCode 20700`）
**HEAD**：`e431e76`

---

## 0. 最近几个版本做了什么（**接手先读这段**）

### 0.2.7 — 语言课数 50 → 100，总题量 180 万（2026-12-29，**已发布**）

用户原话：「**每类课程太少了，每样补满 100 课**」。

| 科目 | 课数 | 题量 | 变化 |
|---|---|---|---|
| 英语学习 | **400**（4 类 × 100） | 80 万 | +40 万 |
| 汉语学习 | **400**（3 类 × 100 + 2 类 × 50） | 80 万 | +30 万 |
| 韩语 / 日语 | 各 50 | 各 10 万 | 不变 |
| **合计** | **900 课** | **180 万** | **+70 万** |

**为什么不是 11 类全到 100 课**：课数上限取决于真实词库有多少条
（100 课 × 40 条 = 4000 条）。7 类接入了 4000 条，另 4 类找不到足够公开词库。
**没有靠复述凑数** —— 同一批词重复出现在两课，同课内同一条目会被问两次，等于重复题。

| 类别 | 条数 | 课数 | 数据源 / 卡在哪 |
|---|---|---|---|
| `en_conversation` / `en_programming` / `en_ielts` / `en_abroad` | 4000 | **100** | ECDICT 77 万条 ✅ |
| `zh_common` | 4000 | **100** | chinese-xinhua `word.json` 1.6 万汉字 ✅ |
| `zh_idiom` / `zh_four_char` | 4000 | **100** | chinese-xinhua `idiom.json` 3 万成语 ✅ |
| `zh_poetry` | 2000 | 50 | 全唐诗：`/tmp/langraw/tang/` 已有 32/313 分片，**够不够 4000 未统计** |
| `zh_proverb` | 2000 | 50 | 增广贤文只有 2000 对 |
| `ja_abroad` | 2000 | 50 | JMdict 在本网络全 404 |
| `ko_abroad` | 2000 | 50 | 无中文释义公开库 |

**这版修的 4 个真 bug**（扩充后才暴露）：

| bug | 表现 | 修法 |
|---|---|---|
| 音标为空 | 217 条词条 `phonetic` 空串 → 题干 `根据音标 //，选出对应的单词` ×217 | 空音标换题型（问「释义+首字母」） |
| 释义含换行 | 题干 `「n. 肾上腺素\n 肾上腺素」对应的单词是？` | 规范化：`\n` → `; `，去 `[化]` 学科标注 |
| 同音词撞题干 | `adjuster`/`adjustor`、`ail`/`ale` 音标相同 → 题干完全重复 | 音标题改成**问释义**（同音词释义不同） |
| 异形同词重复 | `adrenalin`/`adrenaline`、`aeroplane`/`airplane` 释义相同 → 一题两答案 | 数据层按释义去重 |

另有：chinese-xinhua 里 9 个生僻字 explanation 就是 `?` → 生成
`「?」对应的词语是？` → 加 `_PLACEHOLDER_T` 丢弃。

**验证**：432 passed；900 课 × 2000 题 = **180 万道逐题生成验证题干唯一**；
真机首页显示「800000 题 / 4 类共 400 课」「800000 题 / 5 类共 400 课」；
`data/lang` 3.5MB → 4.6MB（+1.1MB）。

详见 `RELEASE_NOTES_027.md`。

### 0.2.6 — 换 App 图标（手绘三叶草）（2026-12-29，**已发布**）

用户提供 `fanren13.ico`，要求做 logo / 图标 / APK 图标。

**处理中踩的三个坑**：

1. **不能把「图案 + 它的纸白底」一起缩** —— 缩到 66% 后四周全透明，
   iOS 不允许图标带透明通道，adaptive 图标也要全出血背景。
   改成：画布铺满纸白，只把**图案本身**缩进去居中。
2. **裁切阈值要用「明度 < 200」** —— 源图是炭笔手绘，大量中灰笔触和纸张纹理。
   用「非近白」判断会把整个纸面算成内容，裁出来的框就是整张图（等于没裁）。
3. **图案区的纸白底必须替换成目标底色** —— 裁出来的图案区纸白比四周略浅
   （扫描纹理），贴到纯色底上会露出一块**浅色矩形边界**，像「图里套图」。
   改成把明度 > 235 的像素全部替换成目标纸白。

顺带：脚本支持命令行传源图 `python scripts/make_icons_fanren.py fanren13.ico`。

详见 `RELEASE_NOTES_026.md`。

### 0.2.5 — 三处 UI 遮挡 + 图标重做（2026-12-29，**已发布**）

用户反馈四条：**主题有遮挡内容**、**版本更新有遮挡更新内容**、
**打开学习工具抽屉按钮 UI 显示异常**、**用这个图标打包**。

**三条 UI 问题是同一个根因的不同表现：胶囊容器装多行/多项内容。**

| 问题 | 根因 | 修法 |
|---|---|---|
| 主题 5 项右侧被裁 | `.seg` 是 999px 胶囊 + `overflow:hidden`，弧线切掉右侧项 | 主题网格改圆角矩形 20px + `overflow:visible` |
| 更新说明首行被裁 | 同一胶囊问题（「0.2.4 — 全新…」只剩「.4 — …」） | 改圆角矩形 + 高度 220px |
| 抽屉按钮 UI 异常 | **`.sheet-launcher` 这个类完全没有 CSS 定义** | 补完整玻璃胶囊样式 + `justify-content:center` |

另修：Release notes 是 Markdown，`---` 会显示成孤立的 `--` → 加轻量清理；
悬浮「设置」按钮压住「字号」的「特大」→ 底部留白 +56→+104px。

图标那次遇到的问题：`fanren.ico` 图案只占画布 **14% × 10%**、中心偏右上角
→ 改成「扫像素裁到内容边界 → 补 28% 白边 → 缩到 66% → 居中」。

详见 `RELEASE_NOTES_025.md`。

### 0.2.4 — 全新 Logo 与 App 图标（2026-12-28，**已发布**）

只换视觉资产（新 Logo + 全套 App 图标），代码、题库、功能全部不变。

### 0.2.3 — 移除装饰性拖拽 + backdrop-filter 收敛（2026-12-29，**已发布**）

| 项 | 内容 |
|---|---|
| **移除装饰性拖拽** | `initLiquidDrag` 整块删除（motion.js -250 行、app.css -209 行）。**它没有落点** —— 全项目无 `data-drop`。代价：卡片同时是 `<a href>`，`pointerdown` + `touch-action:none` 让 WebView 把「想滚动列表」误判成拖拽 → **滑不到底部** |
| **backdrop-filter 收敛** | **39 → 23 条声明**。原则：毛玻璃只给**常驻/浮在滚动内容之上**的壳。保留 `.topbar` `.sidebar` `.panel` `.tabbar` `.modal` `.morph-backdrop` `.lesson-nav` `.subject-card`；改实色的有 `.btn` `.card` `.search-box` `.heat-card` `.chart-wrap` 等 |
| ⚠️ 叠加陷阱 | 这些块原本已有 `background: var(--glass-bg)`，直接追加 `background-color` 会**叠加变实**。必须一并改写原 background |
| **四科题量撞车修复** | Linux/K8s 实测都是 **20154**（测试写死「所有科 ≥20000」→ `allocate()` 归一）。改为各科不同目标 |

改后题量：Linux **26154** / K8s **22154** / Docker **16122** / 驾照 **24238**。

**⚠️ 动效新增的判断标准**：**有落点 / 有实际功能才做**。纯装饰且干预滚动手势的一律不做。

### 0.2.2 — 修复拖拽幽灵卡残留（**已被 0.2.3 整体取代，不再存在**）

五个根因一起修：幽灵卡改占位块、`pointerup/cancel` 整页只注册一次 + `active` 单指守卫、
删掉与 JS 内联 translate 打架的 transform、finish 清干净内联样式、加 `visibilitychange` 兜底。
新增 7 项回归测试。**0.2.3 已把整套拖拽删除**。

### 0.2.1 — 移动端交互修复（**含已知缺陷，不建议单独使用**）

侧边栏抽屉动画提速、点击冒泡误关、工具抽屉显示不全、真机拖拽幽灵卡冻结。
该版的拖拽改动引入了 0.2.2 修的回归。

### 0.2.0 — iOS 26 液态玻璃 · 中性配色 · 切换提速（2026-12-28，**已发布**）

| 项 | 内容 |
|---|---|
| 圆角体系 | 卡片 8→20px、按钮 6→999px（胶囊）、输入 14px |
| 玻璃材质 | 新增 `--glass-sheen` 镜面渐变；specular rim 46→72% |
| Tab 栏 | 改**悬浮玻璃胶囊**（左右 12px / 底 8px / 圆角 26px），`--tabbar-h` 56→70 |
| Tab 选中态 | 下划线 → 图标玻璃药丸（染色 16%） |
| 顶栏按钮 | 窄屏图标化（40×40 圆形玻璃钮 + SVG mask） |
| 背景 | **改中性**：清掉 5 处彩色（背景光斑/卡片封面/图标底座/题数徽章/主按钮外投影） |
| 静态资源缓存 | `no-cache` → 带 `?v=` 给 `immutable, max-age=1年`；修 `_send` 无条件写 `no-store` 顶掉缓存头 |
| init 分批 | 26 个 init 分三批（首屏必需 / 首帧后 / `requestIdleCallback`） |
| 主题闪烁 | `base.html` 硬编码 `data-theme="dark"` → SSR 从 Cookie 读 `pylearn.theme` |
| lesson-nav | 吸底按钮被 Tab 栏压住 → sticky bottom 补上浮间距 + backdrop-filter + mask 渐隐 |

**实测收益**：切 Tab 传输量 **~200KB → 621 字节**。

**⚠️ 改这块前必读的三条**：
1. **背景必须中性**：`test_liquid_glass_neon_palette` 遍历 `body::before` 所有 hex，
   断言 r/g/b 差值 < 12。加彩色光斑会直接测试失败。
2. **`_send()` 的 `Cache-Control` 必须允许被覆盖**：写死 `no-store` 会让所有缓存策略失效。
3. **主题必须在 SSR 阶段确定**：只在 JS 里改会造成闪烁。

### 更早的版本

| 版本 | 主题 |
|---|---|
| 0.1.13 | 文字裁切修复 + App 内升级闭环（随 0.2.0 发布） |
| 0.1.12 | 暮紫暖橙 · 液态玻璃重做配色 + 石墨玻璃主题 |
| 0.1.11 | 语言学习 11 类全量铺满（110 万题） |
| 0.1.10 | 四套主题一键替换 + 墨玉暖金配色 |
| 0.1.9 | 13 组交互动效（后删掉 1 组） |
| 0.1.8 | 教程补全 + 代码高亮修复 |
| 0.1.7 | 在线教程（菜鸟 + 鸟哥代理） |
| 0.1.6 | 三个原生功能 + 字号系统 + 自带中文字体子集 |
| 0.1.5 | 学习打卡（签到/签退 + 年度热力图） |
| 0.1.4 | 四门副科各扩到 2 万题 |
| 0.1.3 | 新 logo、UI 玻璃拟态、笔记板块、搜索 |

---

## 1. 交接清单（30 秒核实状态）

```bash
cd /Users/armyseven/Downloads/baidutongbu/tools_for_python_own/101-learnpythonapk

git log --oneline -1        # e431e76（0.2.7）
git status --short          # 应无输出
grep -m1 '^version' pyproject.toml   # 0.2.7
grep -E 'versionCode|versionName' build/pylearn/android/gradle/app/build.gradle
uv run pytest -q --basetemp=/tmp/pylearn-pytest   # 432 passed
```

**当前状态（2026-12-29 核实）**

| 项 | 状态 |
|---|---|
| 代码版本 | **0.2.7**（`pyproject.toml:3`、`pylearn/build_info.py`） |
| versionCode | **20700**（`build/pylearn/android/gradle/app/build.gradle`） |
| 工作区 | ✅ 干净（`git status` 无输出） |
| HEAD | `e431e76`（已推 origin/main） |
| 测试 | **432 passed**，约 6 分钟 |
| 最新 APK | `dist/PyLearn-0.2.7-arm64-v8a-debug.apk`（32,693,790 字节，MD5 `c22645b24e9680eddd4f07dfc846433c`） |
| Release | ✅ `v0.2.5` / `v0.2.6` / `v0.2.7` 全部已发（APK 资产 state=uploaded） |
| git tag | `v0.1.5`…`v0.2.7` 齐全 |
| 归档 | `dist/archive/` 存历史 APK（**保留最近 10 版**），`dist/` 根只留最新 |
| 题库 | 9 门科目 / **180 万语言题** + 约 17 万技术题 = **约 197 万** |
| 课程 | **900 语言课** + 29 原课时 |

---

## 2. 这是什么

**锚点猫-python / PyLearn**（原「凡人修仙传」）是**离线刷题 App**，把技术学习包装成修仙升级。

- **技术栈**：Python 3.12 + 自建 SSR（Jinja2）+ 原生 HTTP Server（`http.server`），
  用 **Briefcase** 打成 Android APK（**Chaquopy** 在 App 里跑 Python）
- **不是 Web 套壳**：HTTP 服务跑在 App 进程内（`127.0.0.1:8770`），WebView 加载它。
  所以**完全离线可用**。
- **交付形态**：单 APK（32MB），**debug 签名**，仅 **arm64-v8a**

### 九门科目

| key | 名称 | 题量 | 生成器 |
|---|---|---|---|
| `py` | Python 修仙编程 | 64,000 | `gen_stage01..10.py` |
| `linux` | Linux 运维 | 26,154 | `gen_linux.py` + `gen_linux_dyn.py` |
| `docker` | Docker 容器 | 16,122 | `gen_docker.py` + `gen_docker_dyn.py` |
| `k8s` | Kubernetes | 22,154 | `gen_k8s.py` + `gen_k8s_dyn.py` |
| `driving` | 驾照刷题 | 24,238 | `gen_driving.py` + `gen_driving_dyn.py` |
| `en` | 英语学习 | **800,000** | `gen_en.py`（4 类 × 100 课） |
| `zh` | 汉语学习 | **800,000** | `gen_zh.py`（3 类 × 100 + 2 类 × 50） |
| `ko` | 韩语学习 | 100,000 | `gen_ko.py`（50 课） |
| `ja` | 日语学习 | 100,000 | `gen_ja.py`（50 课） |

> `/api/health` 的 `bank_total` 只统计**当前科目**，不是全站总量。

---

## 3. 项目全景（**改动前必读**）

### 3.1 目录结构

```
101-learnpythonapk/
├── pyproject.toml          # 版本号（versionCode 在 build.gradle，两处要同步）
├── build_apk.sh            # ★ 4 道闸门 + rsync 同步 + 图标/权限注入
├── HANDOFF.md              # 本文件
├── DATA_LICENSES.md        # 数据来源与授权（改语料必须同步）
├── RELEASE_NOTES_02x.md    # 各版发布说明
├── fanren.ico / fanren13.ico / icon.ico   # 图标源图
├── start.sh                # 本地预览服务（127.0.0.1:8770）
├── pylearn/
│   ├── server.py           # ★ ROUTES 路由表（209 行）
│   ├── build_info.py       # 构建时自动写入（勿手改）
│   ├── config.py
│   ├── templating.py       # Jinja2 环境
│   ├── highlight.py        # 代码高亮
│   ├── static/
│   │   ├── app.css         # ★ 3653 行，全部样式
│   │   ├── app.js          # ★ 1278 行，主题/更新/抽屉/搜索
│   │   └── motion.js       # 1064 行，动效层
│   ├── templates/          # 15 个 Jinja2 模板
│   ├── routes/
│   │   ├── pages.py        # 258 行，SSR 页面（_base() 是全局上下文工厂）
│   │   ├── api.py          # 258 行，题库/进度/设置/搜索
│   │   ├── web_routes.py   # 119 行，在线教程代理页
│   │   ├── checkin_routes.py # 126 行，打卡
│   │   ├── notes_api.py    # 224 行，笔记
│   │   └── update_api.py   # 18 行，版本更新 4 条
│   ├── bank/               # ★ 题库引擎
│   │   ├── subjects.py     # 9 门科目注册表（bank_of(key) 入口）
│   │   ├── langbase.py     # 667 行，语言题库引擎（180 万题）★
│   │   ├── genbase.py      # 技术题引擎基类
│   │   ├── gen_*.py        # 各科目生成器
│   │   ├── core.py         # BankError
│   │   ├── concept.py      # grade_concept（判分）
│   │   └── search.py       # 题库搜索索引
│   ├── engine/
│   │   ├── grader.py / progress.py / checkin.py / notes.py
│   │   ├── coach.py / report.py
│   │   ├── pdf_writer.py   # PDF 导出（自带字体子集）
│   │   ├── ttf_subset.py   # 字体子集化
│   │   ├── updater.py      # 版本检查/下载/安装（唯一联网处）
│   │   └── webproxy.py     # 1324 行，在线教程代理
│   ├── android_bridge/
│   │   ├── native.py       # Android 桥（返回键/文件选择/APK 安装）
│   │   ├── chrome.py       # WebChromeClient 扩展
│   │   └── download.py     # 下载处理
│   └── curriculum/         # 课程结构模型
├── data/
│   ├── lang/               # 11 类语言语料（4.6MB）
│   ├── bank/               # 技术题数据（268K）
│   └── curriculum/         # 课程数据（68K）
├── tests/                  # 15 个测试文件，432 项
├── scripts/
│   ├── make_icons_fanren.py  # 图标生成（支持命令行传源图）
│   ├── expand_lang.py        # 语料扩充到 4000 条 ★
│   └── gen_extra_lang.py     # 日/韩/谚语/诗词补充（当前源不足）
└── dist/                   # APK 产物 + archive/
```

### 3.2 路由表（`pylearn/server.py:24`）

加新页面/接口**只改这一个表**：`ROUTES: list[tuple[str, re.Pattern, Callable[..., None]]]`

```python
# 页面
("GET", re.compile(r"^/$"), pages.index),
("GET", re.compile(r"^/learn/(?P<lesson_id>[\w\-]+)$"), pages.lesson),
("GET", re.compile(r"^/practice$"), pages.practice),
("GET", re.compile(r"^/drill$"), pages.drill),
("GET", re.compile(r"^/console$"), pages.console),
("GET", re.compile(r"^/me$"), pages.me),
("GET", re.compile(r"^/search$"), pages.search_page),
("GET", re.compile(r"^/notes$"), pages.notes),
("GET", re.compile(r"^/notes/(?P<note_id>[\w\-]+)$"), pages.note_detail),
("GET", re.compile(r"^/report$"), pages.report),
("GET", re.compile(r"^/report/export\.(?P<fmt>md|html)$"), pages.report_export),
("GET", re.compile(r"^/checkin$"), checkin_routes.page),
("GET", re.compile(r"^/static/(?P<path>[\w./\-]+)$"), pages.static_file),
("GET", re.compile(r"^/favicon\.ico$"), pages.favicon),

# 代码执行
("POST", re.compile(r"^/api/run$"), api.run),
("POST", re.compile(r"^/api/submit$"), api.submit),
("GET",  re.compile(r"^/api/health$"), api.health),

# 版本更新
("GET",  re.compile(r"^/api/update/check$"), update_api.check),
("GET",  re.compile(r"^/api/update/status$"), update_api.status),
("POST", re.compile(r"^/api/update/download$"), update_api.download),
("POST", re.compile(r"^/api/update/install$"), update_api.install),

# 数据
("GET",  re.compile(r"^/api/progress$"), api.progress_get),
("POST", re.compile(r"^/api/progress$"), api.progress_post),
("GET",  re.compile(r"^/api/settings$"), api.settings_get),
("PUT",  re.compile(r"^/api/settings$"), api.settings_put),
("GET",  re.compile(r"^/api/search$"), api.search),
("GET",  re.compile(r"^/api/curriculum$"), api.curriculum),
("GET",  re.compile(r"^/api/bank/stats$"), api.bank_stats),
("GET",  re.compile(r"^/api/bank/subjects$"), api.bank_subjects),
("GET",  re.compile(r"^/api/bank/topics$"), api.bank_topics),
("GET",  re.compile(r"^/api/bank/item$"), api.bank_item),
("GET",  re.compile(r"^/api/bank/draw$"), api.bank_draw),
("POST", re.compile(r"^/api/bank/submit$"), api.bank_submit),

# 打卡
("GET",  re.compile(r"^/api/checkin$"), checkin_routes.state),
("POST", re.compile(r"^/api/checkin/start$"), checkin_routes.start),
("POST", re.compile(r"^/api/checkin/end$"), checkin_routes.end),

# 笔记 CRUD + 附件 + 导出（详见 notes_api.py）
("GET",  re.compile(r"^/api/notes$"), notes_api.list_notes),
...
# 在线教程
("GET",  re.compile(r"^/web/(?P<site>runoob|vbird)/(?P<path>.+)$"), web_routes.page),
```

**注意**：
- 正则里的命名组会作为 **kwargs 传给 handler
- handler 签名统一 `def xxx(handler) -> None`，用 `handler.send_json(...)` / `handler.read_json()` / `handler.query`
- 加路由后记得在 `tests/` 加断言（参考 `test_update.py` 的 `test_routes_registered`）

### 3.3 「我要改 X，该动哪些文件」对照表

| 需求 | 必改文件 | 必读章节 |
|---|---|---|
| 加一个 API / 页面 | `server.py` 的 ROUTES + `routes/*.py` + `templates/*.html` + 测试 | 3.2 |
| 改 UI 配色 / 加主题 | `static/app.css` 变量段 + `static/app.js` 的 `THEMES` + `templates/me.html` 圆点 + `routes/web_routes.py` 的 `THEME_KEYS` + `engine/webproxy.py` 的 `THEME_CSS` | 0.2.0 / 0.1.12 |
| 改动效 | `static/motion.js` + `static/app.css` 第 9~13 节 | 7 |
| **扩语言课数 / 语料** | `data/lang/<key>.json`（4000 条）+ `scripts/expand_lang.py` + `DATA_LICENSES.md` | **4** |
| 加语言类别 | `data/lang/<key>.json` + `bank/gen_*.py` 的 `CATEGORIES` + `DATA_LICENSES.md` + `me.html` 署名 | 4 |
| 改更新链路 | `engine/updater.py` ★ + `routes/update_api.py` + `app.js` 的 `initUpdate()` + `me.html` + `tests/test_update.py` | 3.4 |
| 改 Android 原生能力 | `android_bridge/*.py` + `build_apk.sh` 的 create 后注入 + Manifest / `file_paths.xml` | 5 |
| 发新版 | 版本号两处 + `RELEASE_NOTES_xxxx.md` + `build_apk.sh` + `git tag` + `gh release create` | **8.5** |

### 3.4 关键机制

**① 确定性枚举（最重要的设计）**

题号就是题目的唯一标识，同题号永远生成同一道题：

```
1.g_en_conversation.00042
│ │                 └─ idx：类别内 0..199999 的题号
│ └─ eid：`g_<类别key>`
└─ stage：全局课号（类别序号 × 该类课数 + 课内序号）
```

`idx → (lesson, slot, entry_idx)` 是**纯算术映射**，取题 O(1)：

```python
lesson  = idx // QUESTIONS_PER_LESSON + 1        # 第几课
slot_in = idx % QUESTIONS_PER_LESSON              # 课内第几题 (0..1999)
entry_i = slot_in // SLOTS_PER_ITEM               # 考哪个条目 (0..39)
slot    = slot_in % SLOTS_PER_ITEM                # 哪个题型槽 (0..49)
```

每课 40 个真实条目 × 50 个题型槽 = **2000 题**。10 个单条槽 + 40 个组合槽
（组合槽用 `j = (i + 1 + k) % n` 确定性配对）。

**② 课数由语料条数反推（0.2.7 改动）**

```python
MAX_LESSONS_PER_CATEGORY = 100
ITEMS_PER_LESSON = 40

def lessons_for(item_count: int) -> int:
    return max(1, min(MAX_LESSONS_PER_CATEGORY, item_count // ITEMS_PER_LESSON))
```

**不是全局常量**。4000 条 → 100 课，2000 条 → 50 课。

⚠️ **必须向下取整**：按 2100 条给 53 课，最后一课只有 20 条，
组合槽会取到同一条 → 题干退化成 `「X」和「X」的释义`，语义错误题。
**宁少一节课，不要半节课。**

**③ SSR 主题（防闪烁）**

```
pages._theme_from_cookie(handler)  →  base.html: <html data-theme="{{ theme }}">
```

`app.js` 的 `initTheme()` **只读 SSR 值**，不再用 localStorage 覆盖。
`THEME_KEYS = {"dark", "light", "celadon", "indigo", "graphite"}`（白名单）。

**为什么**：原来 `base.html` 硬编码 `data-theme="dark"` + JS 后改 →
浅色主题用户每次切页先渲染深色再跳变（闪一下）。

**④ 在线教程代理**

- **只读**：不翻译、不摘要、不改写内容
- 原站 `script`/广告位/`onclick` 一律不加载
- 只代理白名单域名（`ALLOWED_HOSTS`）
- 必须适配手机：单列、16px 字号，代码块/表格横向滚动不撑破页面

**⑤ APK 内更新**

```
[用户] 我的 → 版本更新
   ↓（只打本地 127.0.0.1:8770，前端不碰 GitHub）
app.js initUpdate() ── 600ms 轮询 /api/update/status
   ↓
server.py ROUTES ── 4 条 ──> routes/update_api.py
   ↓
engine/updater.py  ★ 唯一联网处，纯标准库
   ├─ check()      GitHub API /releases/latest，8s 超时，5 分钟缓存
   ├─ 状态机 idle → downloading → ready / error
   ├─ start_download()  后台 daemon 线程 → 64KB chunk → .part 原子改名
   └─ install_apk()     FileProvider content Uri + ACTION_VIEW
```

**SSRF 防护**：`APK_HOSTS` 域名白名单 + `.apk` 路径校验。

---

## 4. 语言题库引擎（180 万题，最容易踩坑的地方）

### 4.1 11 类语料现状

| 类别 | 条数 | 课数 | 模式 | 数据源 |
|---|---|---|---|---|
| `en_conversation` | 4000 | **100** | vocab | ECDICT 核心词 |
| `en_programming` | 4000 | **100** | vocab | ECDICT `[计]` 术语 |
| `en_ielts` | 4000 | **100** | vocab | ECDICT `ielts` tag |
| `en_abroad` | 4000 | **100** | vocab | ECDICT `toefl`/`gre` tag |
| `zh_common` | 4000 | **100** | lex | chinese-xinhua `word.json` |
| `zh_idiom` | 4000 | **100** | lex | chinese-xinhua `idiom.json` |
| `zh_four_char` | 4000 | **100** | lex | 同上，四字过滤 |
| `zh_poetry` | 2000 | 50 | poetry | 全唐诗（**源不足**） |
| `zh_proverb` | 2000 | 50 | lex | 增广贤文（**源不足**） |
| `ja_abroad` | 2000 | 50 | lex | 中日词典（**源不足**） |
| `ko_abroad` | 2000 | 50 | lex | 韩中词典（**源不足**） |

**合计 900 课 / 180 万题。**

### 4.2 三种题型模式

| 模式 | 字段 | 用法 |
|---|---|---|
| `vocab` | `w`/`p`/`t`/`pos` | 英语专用。有音标题（slot 3「听音选词」、slot 8「看词选音标」） |
| `lex` | `w`/`t`/`p`/`c` | 成语/谚语/日/韩。**无音标题**（没有读音数据） |
| `poetry` | `t`/`a`/`l` | 古诗词。`l` 必须是**至少 8 句**（slot 0-7 依赖 `lines[0..7]`） |

### 4.3 语料铁律（违反必出 bug）

**① 词形必须唯一（跨类、跨大小写）**

```python
# expand_lang.py 的三重去重
seen = {x.get("w","").lower() for x in items}       # 小写词形
seen_phon = {x.get("p") for x if x.get("p")}         # 音标
seen_t = {x["t"] for x in items}                     # 释义
```

| 问题 | 例子 | 去重键 |
|---|---|---|
| 大小写重复 | `american`/`American`、`arab`/`Arab` | **小写词形** |
| 异形同词 | `abridgement`/`abridgment`、`adjuster`/`adjustor`、`ail`/`ale` | **音标** |
| 释义相同 | `adrenalin`/`adrenaline`、`aeroplane`/`airplane`、`afterward`/`afterwards` | **释义** |

- 不按小写去重 → 题干「音标 /x/、首字母 A、共 N 个字母」撞车（首字母大写后一样）
- 不按音标去重 → 音标题题干重复
- 不按释义去重 → **一道题有两个正确答案**，判分对不上

**② 汉字类不能按拼音/释义去重**

- 同音字是汉语基本现象（一/衣/医/依都读 yī）→ 按拼音去重会砍掉 90% 字
- 不同汉字常同义 → 按释义去重会误杀
- 汉字唯一键就是**字本身**

**③ 释义必须规范化**

```python
t = re.sub(r"\s*\n\s*", "; ", t)        # ECDICT 有 `n. 肾上腺素\n 肾上腺素`
t = re.sub(r"\[[^\]]{1,8}\]", "", t)    # 去 [化] / [机] 学科标注
t = re.sub(r"\s+", " ", t).strip()
if t in _PLACEHOLDER_T: continue         # {"?", "？", "-", "—", "无", "None", "N/A", "..."}
```

不清的后果：
- 题干出现 `「n. 肾上腺素\n 肾上腺素」对应的单词是？`（带换行）
- chinese-xinhua 里 9 个生僻字 explanation 就是 `?` → 生成 `「?」对应的词语是？`

**④ 音标为空时不能出音标题**

217 条 ECDICT 词条 `phonetic` 是空串。硬用会让题干变成
`根据音标 //，选出对应的单词` ×217（完全重复）。

`_vocab_question()` 里的处理：

```python
has_phonetic = bool(p and p.strip())
if slot == 3:
    if not has_phonetic:
        return _phonetic_free_question(3)   # 换题型
# slot 8 同理，但 variant 必须是 8（否则 slot 3 和 8 题干相同）
```

**⑤ 同音词的题干必须靠释义区分**

`adjuster`/`adjustor` 音标、首字母、字母数**三者全同** —— 无论怎么叠线索，
问「音标 X 是哪个词」题干都必然重复。解法：**音标题改成问释义**
（同音词释义不同，天然区分）。

### 4.4 语料扩充脚本

```bash
# 需要原始词库在 /tmp/langraw（ecdict.csv / idiom.json / word.json）
cp -r data/lang /tmp/lang-backup        # ★ 先备份
PYTHONPATH= /tmp/iconenv/bin/python scripts/expand_lang.py --raw /tmp/langraw --out data/lang
```

脚本会打印每类状态（达标 / 源不足 / 已达标）。**「源不足」是正常的** —— 
说明该类找不到足够公开词库，脚本**不会编造**。

### 4.5 数据源获取（踩过的坑）

| 源 | 状态 | 地址 / 问题 |
|---|---|---|
| ECDICT | ✅ 66MB，77 万条 | `raw.githubusercontent.com/skywind3000/ECDICT/master/ecdict.csv` |
| chinese-xinhua | ✅ idiom.json 3 万成语、word.json 1.6 万汉字 | `pwxcoo/chinese-xinhua` |
| 全唐诗 | ⚠️ **32/313 分片**（15MB） | 文件名是 `poet.tang.<千位递增>.json`（1000/2000/...），**不是顺序索引** |
| JMdict（日语） | ❌ 本网络全 404 | `ftp.monash.edu`、`ftp.jaist.ac.jp`、`jmdict-simplified` 都 404 |
| 韩国语料 | ❌ 无中文释义公开库 | 需韩国国语院词库 + 翻译 |
| 谚语 | ❌ 无成对句源 | 增广贤文只有 2000 对 |

> ⚠️ **别再用 `poet.tang.0..219` 这种顺序索引** —— 那是 404。

**已下载的原始词库**：`/tmp/langraw/`（ecdict.csv / idiom.json / word.json / tang/）
⚠️ `/tmp` 会被系统清理，如果要做诗词扩充先确认还在。

---

## 5. Android 原生层（改这块前必读）

### 5.1 Toga 的 WebView 缺三样东西

| 缺什么 | 症状 | 补法 |
|---|---|---|
| `WebChromeClient` | `<input type="file">` 点了不弹选择器 | `android_bridge/chrome.py` |
| `DownloadListener` | 导出 PDF 点了毫无反应 | `android_bridge/download.py` |
| `OnBackPressedCallback` | 返回键直接退出 App | `android_bridge/native.py` |

### 5.2 踩过的坑（每条都是真机验证出来的）

1. **`WebChromeClient` 是抽象类**，`dynamic_proxy` 继承不了。必须 `static_proxy` + `pyproject.toml` 的 `build_gradle_extra_content` 声明。
2. **`@Override` 参数必须是 Java 类型**。写 `object`/`str` 报 `cannot resolve 'object'`；要写精确的 `WebView`。
3. **原始类型用 `jlong` 不是 `java.lang.Long`**（后者是装箱类型）。
4. **`onReceiveValue` 必须主线程调用**，否则 WebView 静默丢弃（不抛异常、不打日志）。
5. **`<input type="file">` 不能加 `hidden`**。Android WebView 里这种 input 回传 Uri 后**不触发 `change`**。用 off-screen + 1×1 + `opacity:0`。
6. **`btoa(String.fromCharCode(...new Uint8Array(buf)))` 对 1MB+ 文件栈溢出**。改用 `FileReader.readAsDataURL()`。
7. **文件选择回调必须注册进 `app._impl.running_intents[code]`**：`start_activity(intent, on_complete=cb)` 的 `cb` 会被丢掉。要自己 `activity.startActivityForResult()` + 注册 `running_intents`。
8. **`'App' object has no attribute '_impl'`** → 用 `app._impl.native` 拿真 Activity。
9. **WebView 包装层级**：`toga.WebView` → `._impl` → `.native`（`android.webkit.WebView`）。要剥到 `.native.native`。
10. **`briefcase package` 不会重新拷贝 `sources/`**。`build_apk.sh` 里的 `rsync` **不能删**。

### 5.3 WebView 下载管线为什么不通（三条路都试过）

| 做法 | 结果 |
|---|---|
| 直接导航到导出 URL | WebView 读进内存 → 给原生层 `blob:` URL → 原生层抓不到 → **0 字节文件** |
| `fetch` + `URL.createObjectURL()` + `<a download>` | blob URL 走内部通道，**不触发 DownloadListener** |
| `fetch` + `FileReader` → data URL + `<a download>` | WebView 又把 data URL 转成 blob URL，回到第一种 |

**最终方案**：前端 `fetch` → base64 → `POST /api/notes/save` → Python 写
`getExternalFilesDir(DIRECTORY_DOWNLOADS)`（不需要存储权限）。

---

## 6. 题库设计（技术题部分）

### 6.1 为什么不能靠模板凑数

概念题没有可替换的数字。「`--no-cache` 有什么作用」翻来覆去只有一个正确答案。
硬套模板凑到 2 万道只会得到大量**重复题**。

### 6.2 解法：答案由代码算出来

| 科目 | 可计算的题 | 例子 |
|---|---|---|
| Linux | 权限位运算、umask 相与、算术展开、字段切分、cron 时刻 | `chmod 754` → `rwxr-xr--` |
| Docker | 端口映射方向、镜像分层数、层大小求和、单位换算 | `-p 宿主:容器` |
| K8s | QoS 判定、调度可行性、HPA 副本数、探针耗时、DNS 拼接 | requests == limits → Guaranteed |
| 驾照 | 记分累加、超速百分比、停车距离、酒精浓度、续航 | 停车距离 = 反应距离 + 制动距离 |

### 6.3 五个踩过的坑

**① 随机采样会碰撞**
第一版用 `rng.randint` 造数值，声明容量 512 的族实测只能产出 81 道唯一题。
→ **改成 idx 确定性映射**：`decompose(idx, [dims])`。

**② 手写 capacity 必错**
维度组合有隐藏约束（「未就绪数不能超过总数」等）→ 多组 idx 被截断落到同一题。
→ **改成 `finalize()` 实测容量**。Linux 实测发现 69 个族容量虚高。

**③ 内置 `hash()` 跨进程会变**
同一个题号每次生成的题干不同，用户提交的答案就对不上了。
→ **用 slug 的 `sum(ord(c))` 稳定摘要**。

**④ 线性族容量无限大**
题干里带 idx 的族实测永远不重复，`allocate` 会把额度全塞给它们。
→ **`MEASURE_LIMIT = 3000` + `finalize(per_family=600)` 双重限制**。

**⑤ 各章容量悬殊会让刷题体验劣化**
Linux 第 9 章曾只有 18 道，第 2 章有 1.1 万道。
→ **`allocate(floor_per_stage=300)` 保底** + 给弱章补族。

### 6.4 低变体族的外壳机制（`variant_dim`）

有些知识点变体确实很少（「9 号信号是什么」只有 8 个信号）。
这类族用 `variant_dim` 加一个**不影响答案的外壳**（换文件名/用户名/服务名）：

```python
GenFamily(6, "kill_signal", "进程管理", "记住常见信号编号",
          ["9 强制终止", "15 优雅终止", "1 重载配置"],
          5, 2, 8, _build_kill_signal, variant_dim=20)
# capacity = 真实基数 8 × 20 = 160
```

题干变成「`kill -9` 发送的是哪个信号？（对象：`app03.log`）」。
真实题库也这么干，不是拿同一道题糊弄人。

---

## 7. 动效层（改动画必读）

### 7.1 代码组织

```
pylearn/static/motion.js      1064 行 —— 11 个 init* 函数，统一在 boot() 里启动
pylearn/static/app.css        第 9~13 节 —— 全部动效样式
```

`initTilt / initMorph / initSheet / initChart / initCascade / initSharedElement /
initLiquidBar / initCoverGlow / initDepth / initCylinder`

> 0.2.3 删掉了 `initLiquidDrag`（装饰性拖拽，没有落点且干扰滚动手势）。

### 7.2 性能纪律（写在 motion.js 开头）

1. **只动画 `transform` / `opacity` / `filter`** —— 前两者走合成器（GPU），
   `width`/`height`/`top`/`left` 触发重排重绘，Android WebView 上差一个数量级
2. **指针移动用 rAF 节流** —— 触屏 `pointermove` 能到 120Hz
3. **所有 `pointermove`/`scroll` 监听加 `{passive: true}`**
4. **滚动驱动的动效统一在一个 rAF 循环**
5. **`will-change` 用完撤掉** —— 长期挂着占显存
6. **尊重 `prefers-reduced-motion`** —— 关动效但保留 1ms 过渡
   （完全移除会让按压反馈消失，看起来像按钮坏了）

### 7.3 三条弹簧曲线

```css
--ease-spring:   cubic-bezier(.34, 1.56, .64, 1);   /* 轻微超调 4% —— 按下去弹回来 */
--ease-fluid:    cubic-bezier(.22, 1, .36, 1);      /* 高阻尼无超调 —— morph 专用 */
--ease-out-expo: cubic-bezier(.16, 1, .3, 1);       /* 入场：快起步长尾巴 */
```

### 7.4 真机调出来的 6 个坑（**每条都写进了测试**）

| 坑 | 症状 | 修法 |
|---|---|---|
| `setPointerCapture` 对合成事件抛 `NotFoundError` | **打断整个 pointerdown handler** → 幽灵出现但拖不动 | 必须 `try/catch` |
| 缺 `touch-action: none` | Android WebView 把触摸当滚动，**甚至不派发 `pointermove`** | `[data-drag] { touch-action: none; }` |
| `@property {inherits: false}` | 模板设了 5 种科目色相，渲染出来全是同一个蓝紫 | `inherits: true` |
| SVG 不设 `width`/`height` | 内部坐标系锁死在 **300×150** | 显式设 `100%`，**不要设 viewBox** |
| `perspective` 太小 | 900px 配 358px 宽卡片（2.5 倍），7° 倾斜就明显变形 | ≥ 元素宽度的 5~8 倍（现 2400/2600px） |
| 景深模糊 > 1.5px | 真机实测「页面下半屏突然花了，文字全部不可读」 | 上限 1.4px，只作用于热力图 |

### 7.5 折线图的三个细节

**① 磁吸用 CSS `scroll-snap`，不用 JS**
JS 设 `scrollLeft` 会和浏览器惯性滚动打架。
用 `scroll-snap-type: x proximity` + `scroll-snap-align: center`。
**`proximity` 不是 `mandatory`** —— mandatory 会让用户稍微一滑就被强行吸走。

**② 滚动计数器**
每位数字竖排 0-9，`translateY` 滚过去。**位数按最大值定**。
**前导零淡化到 5%**（直接补零会显示成「0900 分钟」，不补零会让宽度抖动）。
`digits` 数组存 `{scroll, wrap}` 两层 —— 内层做滚动、外层做透明度。

**③ 初始化分两步**
设 `scrollLeft` 后要**等一个宏任务**再 `activate`。否则 `scroll` 事件异步触发，
里面的「找最近点」按当时的 `scrollLeft` 重算，把选中项改回去。

### 7.6 数据传递：JSON 别放 `data-*` 属性

```html
<!-- ✗ |tojson 输出的双引号会提前终结 HTML 属性 -->
<div data-points="{{ data|tojson }}">

<!-- ✓ script 内容不参与属性解析 -->
<script type="application/json" class="chart-data">{{ data|tojson }}</script>
```

---

## 8. 怎么跑（命令清单，可直接复制）

```bash
cd /Users/armyseven/Downloads/baidutongbu/tools_for_python_own/101-learnpythonapk

# ---------- 测试 ----------
uv run pytest -q --basetemp=/tmp/pylearn-pytest   # 432 项，约 6 分钟
uv run pytest tests/test_lang_bank.py -q --basetemp=/tmp/pylearn-pytest
uv run pytest tests/test_ui_polish.py -q --basetemp=/tmp/pylearn-pytest
uv run pytest tests/test_webproxy.py -q --basetemp=/tmp/pylearn-pytest   # 81 项，不打网络
uv run pytest tests/test_update.py -q --basetemp=/tmp/pylearn-pytest     # 14 项

# ---------- 本地跑 ----------
./start.sh                                    # → http://127.0.0.1:8770
# 后台 + 独立数据目录（调试时别污染真库）
#   terminal(background=true): XDG_DATA_HOME=/tmp/pylearn-preview uv run python -m pylearn

# ---------- 更新链路自测 ----------
curl -s http://127.0.0.1:8770/api/update/status
curl -s 'http://127.0.0.1:8770/api/update/check?force=1'   # 真连 GitHub，8s 超时
curl -s -X POST http://127.0.0.1:8770/api/update/download -H 'Content-Type: application/json' -d '{}'
curl -s -X POST http://127.0.0.1:8770/api/update/install  -H 'Content-Type: application/json' -d '{}'

# ---------- 构建 APK（必须 macOS arm64 或 Linux x86_64，需 JDK 17）----------
export JAVA_HOME=$(ls -d ~/.local/share/mise/installs/java/17*/ 2>/dev/null | head -1)
export PATH="$HOME/.local/share/mise/installs/python/3.12.16/bin:$JAVA_HOME/bin:$PATH"
export ANDROID_HOME="$HOME/Library/Caches/org.beeware.briefcase/tools/android_sdk"
bash build_apk.sh

# ⚠️ 改了 static/*.js 或 *.css 之后必须清 Chaquopy 的 app 缓存
rm -rf build/pylearn/android/gradle/app/build/python/assets/app
bash build_apk.sh

# 构建失败 OutputDirExistsException 时
rm -rf build/pylearn/android/gradle && bash build_apk.sh

# ---------- 装机 + 调试 ----------
ADB=~/Library/Caches/org.beeware.briefcase/tools/android_sdk/platform-tools/adb
$ADB devices
$ADB install -r dist/PyLearn-0.2.7-arm64-v8a-debug.apk
$ADB shell am force-stop com.pylearn.pylearn
$ADB shell am start -n com.pylearn.pylearn/org.beeware.android.MainActivity
$ADB logcat -s python.stdout python.stderr

# 后端端口转发（就能 curl 真机里的服务）
$ADB forward tcp:8799 tcp:8770
curl -s http://127.0.0.1:8799/api/health
$ADB forward --remove-all

# ---------- DevTools 断言（比截图可靠）----------
PID=$($ADB shell pidof com.pylearn.pylearn | tr -d '\r')
$ADB forward tcp:9222 localabstract:webview_devtools_remote_$PID
curl -s http://127.0.0.1:9222/json | python3 -c "
import sys,json
for p in json.load(sys.stdin):
    if '127.0.0.1:8770' in p.get('url',''): print(p['webSocketDebuggerUrl']); break
"
# 然后用 node 连这个 ws，执行 Runtime.evaluate 拿 getBoundingClientRect/getComputedStyle 数值

# ---------- 图标 ----------
PYTHONPATH= /tmp/iconenv/bin/python scripts/make_icons_fanren.py fanren13.ico

# ---------- 语料扩充 ----------
cp -r data/lang /tmp/lang-backup
PYTHONPATH= /tmp/iconenv/bin/python scripts/expand_lang.py --raw /tmp/langraw --out data/lang

# ---------- 查当前课数 ----------
uv run python -c "
from pylearn.bank import gen_en, gen_zh, gen_ko, gen_ja
for n,m in (('en',gen_en),('zh',gen_zh),('ko',gen_ko),('ja',gen_ja)):
    b=m.bank; print(f'{n}: {len(b.stages())} 课 / {b.total():,} 题')
"
```

### 模拟器坐标（**1440×2560**，`input tap X Y`）

| 位置 | 坐标 |
|---|---|
| 底部 5 Tab | y≈**2440**，x = 144 / 432 / 720 / 1008 / 1296 |

> ⚠️ 之前文档记的是 1080×2400（y≈2255），那是另一台设备。当前模拟器是 1440×2560。

### 真机塞测试数据

```bash
ADB=~/Library/Caches/org.beeware.briefcase/tools/android_sdk/platform-tools/adb
P=/data/user/0/com.pylearn.pylearn/files/pylearn/progress.db

$ADB shell "run-as com.pylearn.pylearn cat $P" > /tmp/db
sqlite3 /tmp/db "INSERT INTO checkin_session (day,start_at,end_at,subject,subject_name,content,mastery,minutes,note,created_at) VALUES ('2026-12-20','2026-12-20 20:00:00','2026-12-20 21:00:00','py','Python','练习','熟练',60,'','2026-12-20 20:00:00')"
$ADB push /tmp/db /data/local/tmp/db
$ADB shell "run-as com.pylearn.pylearn sh -c 'cat /data/local/tmp/db > $P'"
$ADB shell am force-stop com.pylearn.pylearn && $ADB shell am start -n com.pylearn.pylearn/org.beeware.android.MainActivity
```

**打卡表结构** `checkin_session`：`id / day / start_at / end_at / subject /
subject_name / content / mastery / minutes / note / created_at`。
`end_at IS NULL` = 仍在学习中（聚合查询会跳过这些行）。

### 8.5 发布一个新版的标准流程（**只有用户明确说「打包发布」才执行**）

**Step 1 — 版本号同步（两处，漏一处「检查更新」就永远说没新版）**

| 文件 | 改成 | 说明 |
|---|---|---|
| `pyproject.toml:3` 和 `:26` | `version = "0.2.8"` | **两处都要改** |
| `build/pylearn/android/gradle/app/build.gradle:13-14` | `versionCode 20800` / `versionName "0.2.8"` | `briefcase create` 可能重建该文件，**构建后回来复核** |
| `pylearn/build_info.py` | **不要手改** | 闸门 4 自动从 `pyproject.toml` 写 |
| `RELEASE_NOTES_0XX.md` / `HANDOFF.md` | 状态改成已发布 | 发版完成后回写，附 APK 字节数与 MD5 |

> `versionCode` 规则：`主版本×10000 + 次版本×100 + 修订×100`（0.2.8 → 20800）
> `updater.current_version()` 优先读 `build_info.VERSION`，回退解析 `BUILD_ID` 前缀；
> `updater.check()` 拿它和 GitHub `tag_name` 比 `is_newer()`。

**Step 2 — 测试 + 构建**

```bash
uv run pytest -q --basetemp=/tmp/pylearn-pytest    # 必须 432 passed

export JAVA_HOME=$(ls -d ~/.local/share/mise/installs/java/17*/ 2>/dev/null | head -1)
export PATH="$HOME/.local/share/mise/installs/python/3.12.16/bin:$JAVA_HOME/bin:$PATH"
export ANDROID_HOME="$HOME/Library/Caches/org.beeware.briefcase/tools/android_sdk"
rm -rf build/pylearn/android/gradle/app/build/python/assets/app
bash build_apk.sh
```

**Step 3 — 验证 APK 真的含新代码（最容易踩的坑）**

```bash
APK=dist/PyLearn-0.2.8-arm64-v8a-debug.apk
stat -f '%z' "$APK"; md5 -q "$APK"
unzip -p "$APK" assets/chaquopy/app.imy > /tmp/app.imy
python3 -c "
import zipfile
z = zipfile.ZipFile('/tmp/app.imy')
names = set(z.namelist())
for p in ['pylearn/engine/updater.py','pylearn/static/app.js',
          'data/lang/en_conversation.json']:
    print(p, p in names)
js = z.read('pylearn/static/app.js').decode('utf-8','replace')
print('新标识符在吗:', '你刚加的标识符' in js)
"
# Manifest 权限查构建目录里的源文件（APK 内是二进制 AXML，直接 grep 会误判）
grep -n REQUEST_INSTALL_PACKAGES build/pylearn/android/gradle/app/src/main/AndroidManifest.xml
grep -n "versionCode\|versionName" build/pylearn/android/gradle/app/build.gradle
```

验收：`/api/health` 的 `build_id` 是 `0.2.8-<时间戳>`（不是 `dev`）、
`data/lang/*.json` 齐全（11 份，4 份是 4000 条）、`versionCode 20800`。

**Step 4 — 归档 + 提交 + tag**

```bash
cp dist/PyLearn-0.2.7-arm64-v8a-debug.apk dist/archive/    # 上一版归档
git add -A && git commit -m "feat: 0.2.8 — <一句话>"
git tag v0.2.8
git push origin main && git push origin v0.2.8
```

> ⚠️ `git push` 和 `gh` 都要走代理（直连 GitHub 会超时）：
> ```bash
> export https_proxy=http://127.0.0.1:7897 http_proxy=http://127.0.0.1:7897
> ```
> （Clash Verge 的系统代理端口是 **7897**，用 `scutil --proxy` 查。）

**Step 5 — 发 Release**

```bash
gh release create v0.2.8 dist/PyLearn-0.2.8-arm64-v8a-debug.apk \
  --title "0.2.8 — <标题>" --notes-file RELEASE_NOTES_028.md
gh release view v0.2.8 --json tagName,assets     # 确认 APK 资产 state=uploaded
```

⚠️ **Release 资产必须是当前构建的 APK** —— 曾出现过「Release 里是修复前的包，
本地是修复后的包」。对比字节数确认：
`gh release view v0.2.X --json assets --jq '.assets[].size'`

**Step 6 — 回写与终验**

- `HANDOFF.md` 的 `## 1` 当前状态、`## 0` 的版本章节改成已发布；
  `RELEASE_NOTES_0XX.md` 补 APK 字节数 / MD5 / versionCode
- 看 CI（`.github/workflows/test.yml`）是否 success
- 真机装新 APK → 「我的 → 版本更新 → 检查更新」应返回 `latest: v0.2.8`

### 构建顺序（**顺序错了 build_id 会是 "dev"**）

Briefcase 的 `create` 阶段会把 `sources` **整份拷贝**，之后再写 `build_info.py`
不会重新拷贝。`build_apk.sh` 已处理：**写 build_id → create → 注入图标 → package**。

`build_apk.sh` 有 4 道闸门（别删）：① 架构检查 ② JDK 17 ③ briefcase 存在
④ build_id 写入时机 + SDK 许可。

### ⭐ 为什么 `rsync` 不能删

`briefcase create` 会把 `sources`（`pylearn/` 和 `data/`）整份拷到
`build/.../python/sources/debug/`。之后改源文件，`briefcase package` **不会**重新拷贝。

表现极具迷惑性：
- 构建成功（BUILD SUCCESSFUL）
- 产物时间戳更新了
- 但 APK 里跑的还是旧代码

**本项目实际踩过**：改了 `app.js` 的导出逻辑、改了 `native.py` 的线程处理，
连着三次构建「成功」但真机上行为完全没变。

⚠️ **0.1.10 实测确认**：Chaquopy 打包读的是 `app/src/main/python/pylearn`，
**不是** `app/build/python/sources/debug/pylearn`（后者是 briefcase 的中间目录）。
`build_apk.sh` 已改为**两处都 rsync**，并清 `.pyc`。

另外 `data/` 也必须同步 —— 语言题库读的是 `data/lang/<key>.json`，
只同步 `pylearn/` 会让 APK 缺词库，启动时 `LanguageBank._load` 直接抛 `BankError`。

---

## 9. 已知限制（写进 README 了，别当 bug 修）

1. **APK 是 debug 签名**，不是 release。上架需要 keystore（用户尚未提供）。
2. **仅 arm64-v8a**。Python 3.12+ 不提供 32 位 ABI。
3. **题库是确定性生成**，不是从权威题库抓取。「最新、准确」靠的是：答案由代码算
   （可验证）、条目经人工核对。
4. **低变体族靠外壳机制扩量**（见 6.4）。这是设计选择，不是缺陷。
5. **PDF 中文靠自研字体子集化**（`ttf_subset.py` + `pdf_writer.py`），
   只支持 glyf 型 TTF，CFF/CFF2/OTF 会降级。
   Android 14+ 的 `NotoSansCJK-Regular.ttc` 正是 CFF2 → 所以自带 1.11MB 子集。
6. **`gen_*_dyn.py` 的 `TARGET = 20000` 是声明值**，实际以 `finalize()` 实测容量为准。
7. **热力图格子在小屏上很小**（手机约 4px）。这是「全年 53 周不横向滚动」的代价。
8. **代码块长行要横向滑动**。用 `pre-wrap` 会在字符串中间折行，破坏代码语义。
9. **景深只做暗示**，不做「虚化背景」（那需要给背景单独一个元素加滤镜）。
10. **共享元素转场是「视觉连续」不是真连续** —— 做的是旧页淡出 + 幽灵放大 → 新页淡入。
11. **笔记附件单文件上限 8MB**。
12. **代码执行是教学沙箱，不是安全沙箱**。
13. **桌面版不能自动装 APK**：`install()` 明确返回「请到发布页手动下载安装」并给链接。
14. **API 26+ 的「安装未知应用」授权由用户完成** —— 代码只能声明权限并调起系统安装界面。
15. **更新只在用户点按钮时联网**：检查/下载/安装都是显式操作，缓存 5 分钟；
    离线自学完全不受影响。**别改成启动自动联网**。
16. **韩语/日语语料没有罗马音或假名读音**：`phonetic` 只覆盖英语 `vocab` 类。
17. **Release 版 `check()` 只看 `releases/latest`**：草稿/预发布/旧 tag 不会成为更新目标。
18. **语言课数不是全部 100 课**：古诗词/谚语/日语/韩语仍是 50 课（语料源不足，见 4.1）。

---

## 10. 交给你（下一个 AI）的活

### P0：**无（0.2.5 / 0.2.6 / 0.2.7 已全部发布）**

三个版本的 APK / commit / tag / push / Release 全部完成。

**若用户提新需求** → 按 `## 3.3` 对照表定位文件，改完补测试并跑
`uv run pytest -q --basetemp=/tmp/pylearn-pytest`，保持 ≥432 passed。

### P0 之后：古诗词补到 100 课（最有希望）

`/tmp/langraw/tang/` 已有 **32 个有效分片（15MB）**。步骤：

1. **先统计**合格近体诗数量（≥8 句、每句 5 或 7 字）够不够 4000 条：
   ```bash
   PYTHONPATH= /tmp/iconenv/bin/python -c "
   import json, re, glob
   ok=0; total=0
   for p in sorted(glob.glob('/tmp/langraw/tang/poet.tang.*.json')):
       try: d=json.load(open(p))
       except Exception: continue
       total+=len(d)
       for it in d:
           title=(it.get('title') or '').strip()
           author=(it.get('author') or '').strip()
           lines=[x.strip() for x in (it.get('paragraphs') or []) if x.strip()]
           lines=[x for x in lines if not re.fullmatch(r'[（(].*[）)]', x)]
           if not title or not author or len(lines)<8: continue
           clean=[re.sub(r'[，。、；：？！「」『』（）()]','',x) for x in lines]
           if not all(len(c) in (5,7) for c in clean[:8]): continue
           ok+=1
   print(f'总诗数 {total}，合格近体诗 {ok}', '够' if ok>=4000 else f'差 {4000-ok}')
   "
   ```
2. 够 4000 → 跑 `scripts/gen_extra_lang.py` 的 `poetry()`（该函数已实现，见脚本）
3. 补完跑测试（`test_lang_bank.py` 会验证题干唯一）
4. 课数会自动变成 100（`lessons_for(4000)`）

### P1：日语 / 韩语 / 谚语补到 100 课（需要新数据源）

| 类别 | 需要什么 |
|---|---|
| 日语 | JMdict 完整包（约 60MB），本网络官方源全 404，需另找镜像或离线包 |
| 韩语 | 韩国国语院词库 + 中文释义（无现成公开库） |
| 谚语 | 更多成对句源：《名贤集》《朱子家训》《笠翁对韵》全文 |

### P2：真机细验未覆盖的路径

**已验**：首页/打卡/我的三页的动效挂载；主题 5 项完整无裁切；抽屉打开/文字清晰；
滚到底不遮挡；版本号显示正确。

**未验**：
- **浅色模式**（`data-theme="light"`）下所有动效/光晕是否正常
- **超宽屏（>1120px）** 下 morph 面板/热力图布局
- **`prefers-reduced-motion` 在真机上的实际表现**
- 笔记 ZIP 导出（含附件）
- **`motion.js` 液滴拖拽已被 0.2.3 删除**（原 P2 项作废）
- 共享元素转场全链路
- **低端真机（非模拟器）动效流畅度** —— 全部验证基于 `emulator-5554`

### P3：可选

- **APK 体积**：32MB 偏大（Python 运行时）。可查 `build/` 是否有重复资源。
- **教程页站内搜索**：现在只能一层层点目录。
- **教程收藏/继续阅读**：用户看完一篇关掉 App，下次要重新点进去。
- **代理离线缓存**：断网时教程全不可用。

---

## 11. 常见坑（给下一个 AI 的预警）

### 构建类

| 坑 | 症状 | 解法 |
|---|---|---|
| **改了 static/*.js 但 APK 里是旧的** | 构建成功、装机无变化 | `rm -rf build/pylearn/android/gradle/app/build/python/assets/app` 再构建 |
| `OutputDirExistsException: .../android/gradle already exists` | Briefcase 不覆盖 | `rm -rf build/pylearn/android/gradle` |
| **构建会删掉旧归档** | 曾把 `archive` 留 3 个，重建 0.2.5 时连带删掉 0.2.6/0.2.7 的包 | 已改成留 10 个（`build_apk.sh:167`）。**重建旧版前先把要保留的包 `cp` 到 `/tmp/apk-keep/`** |
| Gradle 报 `UP-TO-DATE` | 以为代码没打进去 | 解包 `app.imy` 核对 |
| Chaquopy 报 `Couldn't find Python 3.12` | `generateDebugPythonProxies` 失败 | PATH 加 Python 3.12.16 |
| `resource style/Theme.Material3.Dark not found` | 缺 gradle 依赖 | `pyproject.toml` 的 `build_gradle_dependencies` 要有 material 1.13.0 |
| Linux aarch64 无法构建 | Google 只发 linux-x86_64 的 build-tools | 在 macOS arm64 上构建 |
| `/api/health` 的 build_id 永远是 "dev" | build_id 在 `create` 之后才写 | 闸门 4：必须在 create **之前** |

### 环境类

| 坑 | 症状 | 解法 |
|---|---|---|
| pytest 报 `FileExistsError: /private/var/folders/.../pytest-of-root` | 沙箱临时目录 | 加 `--basetemp=/tmp/pylearn-pytest` |
| `import PIL` 失败 / 版本不对 | Hermes 环境 `PYTHONPATH` 污染 | `PYTHONPATH= /tmp/iconenv/bin/python ...`（独立 venv） |
| `uv run --with pillow` 失败 | uv 环境隔离 | `uv venv /tmp/iconenv` + `uv pip install pillow` |
| `patch` 报 `file was modified since last read` | 文件被外部改过 | 先 `read_file` 全量读，再 `write_file` |
| Android 装不上 | 首次要授权「未知来源」 | 只能用户手动开 |

### 前端 / UI 类

| 坑 | 症状 | 解法 |
|---|---|---|
| **抽屉类元素禁用 `will-change: transform`** | Android WebView（Chromium 124）上 `will-change`+`transition` 让 `.sidebar.is-open` 的 transform **永久停在起始值**（类加上了、规则匹配，但 `getComputedStyle` 始终返回 `translateX(-280px)`） | 去掉 `will-change`，性能靠 `translate3d`（已走 GPU 合成）。同坑：`contain: layout paint` + `position: fixed` 也让 transform 静默失效 |
| **胶囊容器不能装多行/多项内容** | 999px 胶囊 + `overflow:hidden` 把内容两端裁掉（主题 5 项右侧被切、更新说明首行只剩「.4 —」） | 多行/多项容器用**圆角矩形**（`--r-card` 20px 或 `--r-input`），单个选项自带圆角 |
| **`bottom: 0` 的 fixed 抽屉被 Tab 栏压住** | 课程树最后几项压在悬浮 Tab 栏下，滚到底也露不出来 | `bottom: var(--tabbar-h)`（70px = 栏高 62 + 上浮 8） |
| 滚动容器底部占位 | `padding-bottom` 在滚动末端会被折叠 | 用 `::after { content:""; display:block; height: 24px }` |
| 悬浮按钮压住内容 | 右下角固定胶囊盖住滚到底部的最后一个选项 | `.content` 底部留白 `calc(var(--tabbar-h) + 104px)`（Tab 70 + 胶囊 44） |
| **CSS 类写了但没定义样式** | `.sheet-launcher` 用浏览器默认 `<button>` 外观（左对齐、方角、右侧大片空白）→ 用户说「UI 显示异常」 | 新加的 class 一定确认 CSS 里有对应规则 |
| **`backdrop-filter` 动画文字重影** | 毛玻璃层每帧重算模糊，模糊层与文字层不同步 | 加 `.is-animating` 类，动画期间摘掉 `backdrop-filter`，240ms 后恢复 |
| 切换标签闪一下变色 | 主题非 SSR（`base.html` 硬编码 dark + JS 后改） | SSR 从 Cookie 读 `data-theme`（见 3.4） |
| 页面标题被裁 | `html,body{overflow-x:hidden}` + sticky topbar 盖内容 | `html{overflow-x:hidden; scroll-padding-top:var(--topbar-h)}` + `body{overflow-x:clip}` + `.topbar{position:relative}` |
| `[hidden]` 元素还显示 | `.btn{display:inline-flex}` 盖掉 UA 的 `[hidden]{display:none}` | 全局 `[hidden]{display:none !important}` |
| 背景花花绿绿 | `--ambient-1..4` 彩色径向光 | 只用白/灰/黑，`--ambient-1..4` 不得直接决定背景色相 |

### 题库类

| 坑 | 症状 | 解法 |
|---|---|---|
| 语料有同音词 | 音标题题干完全重复 | 按音标去重（数据层） |
| 语料有异形同词 | 一道题两个正确答案 | 按释义去重（数据层） |
| 语料有大小写重复 | `american`/`American` 题干撞车 | 按小写词形去重 |
| 释义含换行/学科标注 | 题干带 `\n`、`[化]` | `_normalize()` 规范化 |
| 释义是占位符 | `「?」对应的词语是？` | `_PLACEHOLDER_T` 丢弃 |
| 音标为空还出音标题 | `根据音标 //，选出对应的单词` ×217 | `has_phonetic` 判断，空则换题型 |
| 课数用四舍五入 | 最后一课只有 20 条，组合槽取到同一条 | `lessons_for()` **向下取整** |
| 测试硬编码课数 | 每次扩语料都要改一堆断言 | 用 `lessons_for(len(data))` 动态算 |
| 概念题硬凑模板 | 重复题 | 只扩「能算答案」的族；低变体用 `variant_dim` |
| 内置 `hash()` | 跨进程不稳定 | 用 `sum(ord(c))` 或 `hashlib` |

### 工具 / 流程类

| 坑 | 症状 | 解法 |
|---|---|---|
| `browser_exec` 合成 PointerEvent | 测不出拖拽 | 合成事件不派发 `pointermove`；`setPointerCapture` 抛 `NotFoundError` |
| `browser_exec` headless rAF 时序 | 初始化逻辑等于没执行（`window.__result` 永远 pending） | 真机验证；或用 `setTimeout(0)` 替代 rAF |
| `browser_exec` 反复超时 | daemon 无响应 | 换 `new_tab()`；必要时 `ensure_real_tab()` |
| `browser_exec` + `location.reload()` | 页面变 `about:blank` | 用 `new_tab(url)` |
| `vision_analyze` 图片太大 | `Image width exceeds maximum allowed size (5120px)` | `sips -Z 2800 <in> --out <out>` 先缩 |
| 截图时动画还在跑 | 数字重影、位置不对，误判为 bug | 等 2.5 秒（transition 620ms + 余量）再截 |
| `terminal` 里 `nohup ... &` | 被工具拒绝 | 改用 `terminal(background=true)` |
| 模拟器看不到 UI | `monkey` 起不来 | 用 `am start -n com.pylearn.pylearn/org.beeware.android.MainActivity` |
| 测试夹具 `client` 污染 | 前一个用例的「进行中签到」让后一个 409 | 有状态的功能不能共用全局 `client`，要写局部夹具 |
| `@url:` 前缀 | 用户粘的 URL 会带 `@url:`\`...\`` 进 shell | 执行前去掉前缀和反引号 |
| 用户纠正过：别凭截图断言「抄错」 | 长字符串 OCR 不可靠 | 让用户从服务端打印真值 |
| f-string 里的 CSS 注释含花括号 | `NameError` / SyntaxError | CSS 注释里不能出现 `{` `}` |
| `calc()` 里 `%` 乘除 | CSS 静默忽略整条声明 | CSS 不允许 `%` 参与乘除 |
| Jinja `loop.parent` | `'LoopContext' object has no attribute 'parent'` | Jinja 的 loop 没有 `.parent`，在后端算好索引 |
| 后台触发轮次不能跑脚本 | `BLOCKED: ... not by a user present to approve it` | 安全限制，留到用户在场时执行 |

---

## 12. 关键文件速查

```
★ pylearn/server.py                        209 行 —— ROUTES 路由表（加页面/接口只改这里）
★ pylearn/static/app.css                 3653 行 —— 全部样式（玻璃规范 + 1~13 节动效 + 更新面板）
★ pylearn/static/app.js                  1278 行 —— 业务逻辑（initTheme / initUpdate / initScrollTop）
★ pylearn/static/motion.js               1064 行 —— 11 组动效引擎（拖拽已删）
★ pylearn/bank/langbase.py                667 行 —— 语言题库引擎（180 万题，课数反推）
★ pylearn/engine/updater.py                       —— App 内更新引擎（唯一联网处）
★ pylearn/engine/webproxy.py             1324 行 —— 在线教程代理
★ pylearn/bank/genbase.py                        —— 技术题生成器基础设施

scripts/
  expand_lang.py                             —— ★ 语料扩充到 4000 条（0.2.7 新增）
  gen_extra_lang.py                          —— 日/韩/谚语/诗词补充（源不足，未生效）
  make_icons_fanren.py                       —— 图标生成（支持命令行传源图）

pylearn/routes/                              —— HTTP 处理器
  pages.py / api.py / update_api.py / checkin_routes.py / notes_api.py / web_routes.py
pylearn/templates/                           —— 15 个 SSR 模板（含 _macros.html）
pylearn/android_bridge/                      —— Android 原生桥接
  native.py / chrome.py / download.py
data/lang/*.json                             —— 11 份语料（7 份 4000 条，4 份 2000 条）
pylearn/assets/cjk-subset.ttf        1.11MB  —— 中文字体子集（PDF 用）
tests/                                       —— 432 项测试
  test_lang_bank.py（逐题验证 180 万语言题）/ test_ui_polish.py / test_webproxy.py（81）
  test_update.py（14）/ test_security.py / test_gen_dyn.py / test_checkin.py
  test_runner.py / test_subjects_notes.py / test_search_pdf.py / test_grader.py
  test_progress.py / test_smoke.py / test_bank_meta.py
build_apk.sh                                 —— 构建入口（4 道闸门 + rsync + 图标/权限注入）
DATA_LICENSES.md                             —— 语料来源与许可（改语料必须同步）
RELEASE_NOTES_025/026/027.md                 —— 最近三版发布说明
HANDOFF.md                                   —— 本文档
```

---

## 13. 用户偏好（必须遵守）

| 项 | 要求 |
|---|---|
| **语言** | 中文（文档、注释、提交信息全部中文） |
| **保留旧版本** | 每次发新版，旧 APK 归档到 `dist/archive/`，不覆盖 |
| **仅 arm64-v8a** | Python 3.12+ 无 32 位 ABI |
| **不重写 MainActivity** | Briefcase `create` 会整份覆盖原生 Java 源码 |
| **中文 PDF 必须真嵌字体** | 自带子集字体（`cjk-subset.ttf`），不靠系统字体 |
| **代理只读** | 不翻译/不摘要；原站 script/广告位/onclick 一律不加载；只代理白名单域名 |
| **代理适配手机** | 单列、16px 字号；代码块/表格横向滚动不撑破页面 |
| **动效不牺牲可读性** | 景深模糊、圆柱卷收等参数以真机可读性为准 |
| **背景禁用彩色光斑** | `--ambient-1..4` 不得直接决定背景色相（用户反感「花花绿绿的底色」） |
| **改 static 后清缓存** | `build/pylearn/android/gradle/app/build/python/assets/app` |
| **不臆造** | 文档数字必须与仓库核对；测试失败不许说「通过了」 |
| **不注水** | 课数不够就少给，不许重复语料凑数（用户会看出来） |

---

## 14. 协作约定

本项目**可能有另一个 AI agent 并行修改**（曾发生过：另一个 agent 重写了
`motion.js` 的拖拽逻辑并加 19 项测试；后来 0.2.3 又把整套拖拽删了）。

处理原则：
1. **不覆盖对方的工作** —— 先 `git status` / `git diff` 看有没有未提交改动
2. **验证对方的成果** —— 跑测试，确认它说的工作真的能通过
3. **只补自己发现的问题** —— 不重复实现对方已做的事
4. **提交时把双方改动一起提** —— 共享工作区，别只提自己那份导致对方的工作丢失

---

**接手第一件事**：跑 `uv run pytest -q --basetemp=/tmp/pylearn-pytest`
确认 **432 项全绿**，再看 `git log --oneline -1`（应为 `e431e76`）
与 `git status --short`（应无输出）。

**改任何东西之前**：读 `## 3.3` 对照表（改 X 该动哪些文件）+ `## 3` 项目全景，
再读你要改的那个模块的章节（`## 4` 语言题库 / `## 6` 技术题库 / `## 7` 动效）。

**要发版**：`### 8.5` 的 6 步 SOP，且必须先得到用户明确授权。

**本文档由 Hermes 维护。改动后请同步更新 `## 1` 的状态表和日期。**
