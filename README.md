# 锚点猫 · 离线自学 App

一款**完全离线**的自学刷题 App，用 Python 写成，通过 Briefcase 打包成 Android APK。
十门科目、一百九十万道题，全部在本地运行——不联网、无账号、无后端。

<p align="center">
  <img src="assets/icons/icon-512.png" width="128" height="128" alt="App 图标">
</p>

<p align="center">
  <a href="#科目">科目</a> ·
  <a href="#功能">功能</a> ·
  <a href="#安装">安装</a> ·
  <a href="#从源码构建">从源码构建</a> ·
  <a href="#项目结构">项目结构</a> ·
  <a href="#开发约定">开发约定</a>
</p>

---

## 科目

| 科目 | 题量 | 说明 |
|------|------|------|
| 🐍 **Python 修仙编程** | 11007 | 十重境界，从第一个 `print` 到能独立写 200 行小项目 |
| 🐧 **Linux 运维** | 26154 | 命令、权限、进程、网络、Shell，运维日常的那点事 |
| 🐳 **Docker 容器** | 16122 | 镜像、容器、网络、存储、Compose，写一次到处跑 |
| ☸️ **K8s 编排** | 22154 | Pod、Service、探针、调度、故障排查，集群运维核心 |
| 🦀 **Rust 系统编程** | 26060 | 所有权、借用、生命周期、并发，写安全的系统级代码 |
| 🚗 **驾照刷题** | 24238 | 科目一 / 科目四，交规、标志、灯光、应急处置 |
| 🗣️ **英语学习** | 800000 | 交流 / 编程 / 雅思 / 出国英语，4 类共 400 课 |
| 📜 **汉语学习** | 800000 | 古诗词 / 常用词 / 成语 / 四字成语 / 谚语，5 类共 400 课 |
| 한 **韩语学习** | 100000 | 出国韩语，韩中词义对应，50 课 |
| あ **日语学习** | 100000 | 出国日语，日中词义对应，50 课 |

**合计 1,925,735 道。**

> **关于题量是怎么来的**：技术科目用的是同一套机制——**答案由代码算出来，
> 不是手写常量**。
>
> - Python：模板换数字（`print(3+5)` 和 `print(7+2)` 是两道题）
> - Linux：`chmod 754` → `rwxr-xr--`（按位算）、umask 相与、`$(( ))` 整数运算、
>   cron 下次触发时刻、`cut -f2` 取哪个字段
> - Docker：`-p 宿主:容器` 的方向、Dockerfile 产生几层、镜像层大小求和
> - K8s：requests/limits 组合判 QoS、节点剩余核数够不够调度、HPA 目标副本数、
>   探针「间隔 × 阈值」判失败耗时、Service DNS 名拼接
> - 驾照：记分累加、`(实际-限速)/限速` 算超速百分比、停车距离 = 反应 + 制动、
>   饮酒量换算血液酒精浓度判酒驾/醉驾、满油续航 = 油量 ÷ 油耗 × 100
>
> 每个族声明 `capacity`（能产出多少道**互不相同**的题），`check_capacity()`
> 会真的把容量跑满、断言题干全部唯一。**超了会直接报错，而不是悄悄出重复题。**
>
> 少数知识点本身变体很少（「9 号信号是什么」只有 8 个信号）。这类族用
> `variant_dim` 加一个**不影响答案的外壳**——换文件名/用户名/服务名，
> 考察的仍是同一个知识点。真实题库里也这么干（「`app.log` 的权限」「`nginx.conf`
> 的权限」），不是拿同一道题糊弄人。


---

## 功能

### 📚 刷题

- **顺序学习**：按章节推进，每章抽题
- **随机刷题**：跨章节随机抽取（`?random=1`），或一次 10 道
- **题号直达**：`?qid=B1.print_hello.0000` 精确打开某一道
- **错题本**：答错自动收集，重做正确后标记「已攻克」

### 🔍 搜索

全站搜索，支持四种查询方式：

| 查询 | 示例 | 说明 |
|------|------|------|
| 题号 | `B1.print_hello.0000` | 精确定位。也支持省略序号 `B1.print_hello`、省略阶段 `print_hello`、省略前缀 `1.print_hello` |
| 主题 | `切片` | 按主题名匹配 |
| 知识点 | `花括号` | 匹配「学什么」和知识点条目 |
| 关键字 | `探针`、`卷` | 匹配题干、答案、解析 |

题号命中永远排第一。搜索结果点进去**直达该题**，不是打开随机列表。

### ✅ 学习打卡

学习前先签到，学完签退，系统自动累计当天时长并铺成一年的热力图。

- **签到 / 签退**：一次签到对应一次签退，中间忘记签退也不丢数据（下次打开会显示「学习中」）
- **秒表**：以服务端时刻为基准，锁屏、切后台、休眠都算数，不会停摆
- **学习记录**：每次记录科目、学习内容、掌握程度（没懂 / 有点懵 / 一般 / 基本掌握 / 很熟练）
- **年度热力图**：7 行 × 53 列，按当日累计时长分 5 档着色；点方块看当天记录
- **学习活动**：按月分组的时间线，每条带时间区间、科目、掌握程度、时长、内容
- **统计**：连续天数、最长连续、本月时长、累计时长、科目分布条形图

> 时长 = 签退时刻 − 签到时刻，向上取整到分钟。签到后立刻签退记 0 分。

### 📝 笔记

- Markdown 编辑，左右实时预览
- 插入**图片和文件**（自动插入 Markdown 语法）
- 导出 **Markdown / HTML / PDF / ZIP**（ZIP 含附件）
- 导入 Markdown 和 ZIP（导出格式就是导入格式，能回环）

PDF 导出的中文通过**嵌入子集化字体**实现——把 13MB 的系统字体裁到只含本文用到的
字（实测 29 个字 → 16KB），不依赖 reportlab 或任何外部工具。

### 🌐 在线教程

内置两个中文技术站的全文代理，在 App 内重新排版后阅读（入口在「我的 → 在线教程」）：

| 站点 | 内容 | 收录 |
|---|---|---|
| [菜鸟教程](https://www.runoob.com/) | Python / 前端 / 后端 / 数据库 / 运维等 | 152 篇教程 |
| [鸟哥私房菜](https://linux.vbird.org/) | Linux 基础、服务器架设、环工应用 | 79 篇长文，分 5 个分类 |

**为什么不是直接嵌网页**：原站都是桌面宽度设计（多列 + 侧边广告），塞进手机 WebView
要横向滚动、字被压到 11px。代理做了三件事：

1. **提取正文**：按站点配置抓 `div.article-body` / `div.col-lg-9`，去掉导航、广告、页脚
2. **重排成单列**：套用 App 的深色主题、16px 字号、`overflow-x: hidden`；
   代码块和表格自己横向滚动，不撑破页面
3. **资源走代理**：图片、字体、CSS 全部改写成 `/web/<site>/...` 相对路径，
   原站的 CSP 和反爬都绕开了

其他细节：

- **不翻译、不摘要、不改写** —— 页面是什么就显示什么
- 看过过的页面缓存在本地（正文 1 天 / 目录 7 天），断网也能重开
- 原站的 `script`、广告位、`onclick` 一律不加载
- 只代理白名单域名（`ALLOWED_HOSTS`），不是任意的 SSRF 跳板

### 🗣️ 语言学习（11 类已铺满）

按「类别 → 50 课 → 每课 2000 题」组织，每个细分类别 **100,000 道**，合计 **110 万道**：

| 科目 | 类别 | 数据源 |
|---|---|---|
| 英语 | 交流英语 / 编程英语 / 雅思英语 / 出国英语 | ECDICT（MIT），分别取核心词、`[计]` 术语、`ielts` 与 `toefl/gre` 标签词 |
| 汉语 | 古诗词 / 常用词 / 成语 / 四字成语 / 谚语 · 歇后语 | chinese-poetry、chinese-xinhua（MIT），繁体经 OpenCC 转简体 |
| 韩语 | 出国韩语 | wordcam-dict zh-ko / Wiktionary（CC BY-SA 4.0） |
| 日语 | 出国日语 | Japanese-Chinese-thesaurus（Unlicense） |

题库由 `pylearn/bank/langbase.py` 确定性枚举：每类 2000 条真实条目分成 50 课，每课 40 条 × 50 个题型槽
（10 个单条槽 + 40 个双条/三条组合槽），题干全部唯一，选项与答案均由真实语料计算得出，同题号永远同题。
英语四类与成语类带音标/拼音读音提示（题干下与选项旁），音标题不提前泄答案。
词库来源、作者与许可（含 CC BY-SA 4.0 衍生词库以相同许可共享）见 `DATA_LICENSES.md`。

### 🎨 界面

- **五套液态玻璃主题一键替换**：暮紫暖橙 / 宣纸暖白 / 青瓷墨绿 / 星夜靛蓝 / 石墨玻璃，顶栏「主题」循环切换、「我的 → 设置」直选，自动记忆（含在线教程页跟随换色）。默认采用暮紫暖橙霓虹 + clear / thin / low-tint 玻璃规范：上缘细亮高光、仅边缘微弱色散、平滑柔光渐变
- **App 内检测更新 / 一键升级**：「我的 → 版本更新」或首页「检测更新 / 升级安装」入口，检查 GitHub 官方 Release、显示版本说明、流式下载 APK 并调起系统安装器（含进度条）；只放行 GitHub Release 资产域名，离线时给发布页链接
- 液态玻璃风格：半透明 + 背景模糊 + 顶部高光 + 环境光斑
- 响应式三栏布局，手机上自动收为单栏 + 底部 Tab（5 个：课程 / 刷题 / 打卡 / 笔记 / 我的）
- 热力图格子随窗口宽度自适应（grid `1fr` + 下限 8px/4px），全年 53 周始终不横向滚动

---

## 动效

**13 组**交互动效（原始需求 8 组 + 追加 5 组），全部集中在
`pylearn/static/motion.js`（约 1100 行）和 `app.css` 的第 9~13 节。
**不引入任何第三方动画库** —— 13 个效果里只有「松手回弹」需要真弹簧，
CSS 的 `cubic-bezier` 已经能近似（见 `--ease-spring`），
引入弹簧库要多 15KB + 一个依赖，在离线 App 里不值得。

> 表格按「效果分组」列，13 组对应 15 行 —— 因为「Card 光效」是一组
> 包含 4 个叠加层（3D 倾斜 / 流光 / 描边 / 背光），「卡片光晕」横跨
> 取色和纯 CSS 两条路径。

| 效果 | 位置 | 实现要点 |
|---|---|---|
| Card 3D 透视倾斜 | 所有卡片 | 父元素 `perspective: 900px`；`--rx`/`--ry` 由触摸位置算；松手走 `--ease-spring` 回正 |
| 径向反射流光 | 卡片 `::before` | `radial-gradient` 圆心跟到手指位置，`mix-blend-mode: overlay` 叠加 |
| 旋转渐变描边 | 卡片边框 | `@property --border-angle` + 双层背景法（`padding-box` / `border-box` clip），悬停才转 |
| 呼吸弥散背光 | 卡片 `::after` | 底部径向光晕 + `filter: blur(14px)`，4.6s 呼吸 |
| 按压弹性压缩 | 按钮 | `scale(.96)` + 双层内阴影；非 active 态挂弹簧曲线 → 松手自动过冲 |
| 胶囊 → 面板流体形变 | 「我的」页 | 同一个 DOM 元素改尺寸/圆角/位置，`--ease-fluid`（高阻尼，无超调） |
| 底部抽屉 | 「我的」页 | 三锚点（peek/half/full）；松手按**速度**吸附（0.55 px/ms 阈值）；越界橡皮筋 |
| 折线图磁吸 + 滚动计数器 | 打卡页 | `scroll-snap-type: x proximity`；每位数字竖排 0-9，`translateY` 滚动 |
| 列表交错入场 | 课程/工具列表 | `--i` 变量 + `animation-delay: calc(var(--i) * 46ms)`；入场后撤 `will-change` |
| 共享元素转场 | 科目卡 → 详情 | `sessionStorage` 传 rect，幽灵 div 从卡片位置放大到目标位置 |
| 液态玻璃栏 | 顶栏/Tab 栏 | `backdrop-filter: blur(20px) saturate(220%)`；`--glint-x` 随滚动平移；文字色按下方内容亮度自适应 |
| 封面取色光晕 | 科目卡 | canvas 降采样到 1×1 取平均色 + 补色；`@property --glow-a` 做色值插值 |
| 景深分层滚动 | 打卡页 | 三层不同 `--depth`；模糊/亮度由滚动进度驱动，只在视区边缘加 |
| 圆柱卷收列表 | 打卡页活动列表 | 按到视区中心距离算 `rotateY` / `scale` / `opacity`；两侧渐隐 |
| 液滴粘连拖拽 | 科目卡 | SVG 贝塞尔路径画连接桥，颈宽随距离变细；超 320px 断开并回弹 |

### 性能纪律

这些约定写在 `motion.js` 开头，改动时务必遵守：

1. **只动画 `transform` / `opacity` / `filter`** —— 前两者走合成器（GPU），
   `width`/`height`/`top`/`left` 会触发重排重绘，在 Android WebView 上差一个数量级。
2. **指针移动用 rAF 节流**，`pointermove` 在触屏上能到 120Hz。
3. **所有 `pointermove`/`scroll` 监听加 `{passive: true}`** —— 不加会让浏览器
   等你的回调决定要不要滚动，滚动直接掉帧。
4. **滚动驱动的动效统一在一个 rAF 循环**，不要每个效果各起一个循环。
5. **`will-change` 用完要撤** —— 长期挂着占显存，列表项多了掉帧。
6. **尊重 `prefers-reduced-motion`** —— 关闭动效，但保留 1ms 过渡
   （完全移除会让按压反馈消失，看起来像按钮坏了）。

实测：打卡页整屏滚动 8 次，`PerformanceObserver` 记录的 long task（>50ms）为 0。

---

## 安装

1. 到 [Releases](https://github.com/armyseven/maodianmao-python/releases) 下载
   `PyLearn-<版本>-arm64-v8a-debug.apk`
2. 传到手机，允许「未知来源」后安装
3. 打开即可用，**不需要任何网络权限**

> **仅提供 arm64-v8a**。Python 3.12+ 不再提供 32 位 ABI 支持，所以没有 32 位包。

---

## 从源码构建

### 方式一：Windows 本机开发 + 云端打包（推荐，不依赖 Mac）

日常开发、跑测试、起本地服务全部在 Windows 完成；**只把打包交给
GitHub Actions**（Linux runner 自带 JDK 17 + Android SDK）。

详见 **[`WINDOWS.md`](WINDOWS.md)**，一条命令自检：`.\doctor.ps1`

```powershell
.\start.ps1        # 起服务（或双击 start.bat）
.\test.ps1         # 跑测试
.\build_apk.ps1    # push → 云端构建 → 下载 APK 到 .\dist\
```

> 为什么 Windows 本机不打 APK：Briefcase + Chaquopy 只支持 macOS arm64 /
> Linux x86_64。Windows 上缺 JDK 17 + Android SDK + NDK（约 2GB），且
> Chaquopy 的 native 构建脚本是 bash。本机硬装能试，但维护成本远高于用 CI。

### 方式二：本机直接打包（macOS arm64 / Linux x86_64）

| 项 | 版本 |
|----|------|
| 操作系统 | macOS arm64 **或** Linux x86_64 |
| JDK | 17 |
| Python | 3.12 |
| uv | 最新 |

> ⚠️ **Linux aarch64 无法构建**。Google 只发布 linux-x86_64 的 build-tools，
> ARM 服务器跑不了 gradle。请在 Mac 上构建，或把代码同步过去。
>
> Windows 请用上面的方式一（云端构建）。

```bash
uv sync                                        # 安装依赖
uv run --with pillow python scripts/make_icons_art.py   # 生成图标
bash build_apk.sh                              # 一键打包
```

产物在 `dist/PyLearn-<版本>-arm64-v8a-debug.apk`。旧版本会归档到
`dist/archive/`（保留最近 3 版）。

### 构建流程为什么是这个顺序

Briefcase 的四个阶段会**互相覆盖**，顺序错了会出现「构建成功但手机上行为不对」
这种极难排查的问题：

```
写 build_info → briefcase create → 注入图标 → briefcase package
```

- **build_info 必须在 create 之前**：`create` 会把 `sources` 目录整份拷贝到
  bundle，之后再写 `pylearn/build_info.py` 不会重新拷贝，`/api/health` 的
  build_id 永远是 `dev`
- **图标必须在 create 之后**：`create` 会用自己的默认图标覆盖 `res/mipmap-*`，
  手改 `android/` 目录在下次 create 时全部失效
- **package 最后**：这是唯一真正打包的环节

---

## 运行测试

```bash
uv run pytest                                # 346 项（约 70 秒）
uv run python scripts/check_bank.py          # 题库抽查
uv run python scripts/check_bank.py --full   # 全量逐题复验（约 5 分钟）
```

`check_bank.py` 守四条不变量：

1. 每道题都能生成，`expectedStdout` 与真跑结果**逐字节一致**
2. 同题号两次生成结果相同（确定性）
3. 选项题的答案下标在范围内，且选项无重复
4. 阶段题量总和等于预期值

外加 `check_meta()`：207 个 Python 主题必须都有学习目的和知识点。

---

## 项目结构

```
pylearn/
├── bank/                  题库
│   ├── core.py            Python 题库引擎（真实唯一题 11,007 道）
│   ├── meta.py            207 个主题的学习目的与知识点
│   ├── concept.py         概念题引擎（Linux/Docker/K8s/驾照共用）
│   ├── subjects.py        科目注册表 + 题号路由
│   ├── search.py          跨科目搜索
│   └── gen_stage01..10.py 十个阶段的出题模板
├── curriculum/            课程内容（JSON → 模型）
├── engine/
│   ├── grader.py          代码判分（比对 stdout）
│   ├── progress.py        进度与错题本（sqlite3 + WAL）
│   ├── checkin.py         学习打卡：签到/签退、时长、连续天数、年度热力图
│   ├── notes.py           Markdown 笔记 + 附件 + 导入导出
│   ├── pdf_writer.py      手写 PDF 生成器（零依赖）
│   ├── ttf_subset.py      TrueType 字体子集化（中文 PDF 用）
│   └── webproxy.py        在线教程代理（抓取/提取/改写/缓存）
├── platform/              路径与平台判定
├── routes/                HTTP 路由（pages = SSR，api = JSON，checkin_routes = 打卡，
│                          web_routes = 在线教程）
├── runner/                Python 代码执行后端
├── static/                CSS / JS（无框架、无构建步骤）
├── templates/             Jinja2 模板
└── server.py              HTTP 服务器（标准库）
```

### 题号规则

```
Python    B1.print_hello.0000        B<阶段>.<主题>.<序号>
Docker    docker:1.image_vs_container.0
K8s       k8s:5.liveness_probe.0
驾照       driving:1.red_light.0
```

Python 的题号**不带前缀**（向后兼容），其他科目带 `科目:` 前缀。

Python 题号稳定：改出题权重不会让其他题的题号整体位移。种子是
`random.Random(f"{SALT}|{stage}|{slug}|{idx:04d}")`——Python 对字符串种子用
sha512 哈希，跨进程跨版本稳定（不像 `hash()` 每次进程都不同）。

---

## 开发约定

这些是从实际踩坑里总结的，改代码前建议读一遍。

### 题库

- **预期输出必须真跑出来，不能手写**。`cf()` 会执行补全后的代码，把真实
  stdout 存进 `expectedStdout`。手写常量迟早和实现不一致
- **`cf()` 遇到空输出会抛异常**。空 stdout 会让判分器跳过比对（`if expected_stdout:`），
  等于这题只检查「不报错」——几乎从不是出题人的本意
- **生成题目不能有副作用**。不用 `redirect_stdout`（改全局 `sys.stdout`，
  多线程会串台）；`open()` 相对路径重定向到临时目录；`os.chdir` 禁用
- **选项里不能有重复**。`ConceptBank._validate()` 会在加载时就报错
- **加主题必须同步写 `meta.py`**。缺元数据会抛 `BankError`，不会静默显示空白

### 判分

- **Python 题走 `grader`，概念题走 `grade_concept`**。两者绝不能混用：
  `grader` 对 `expected_stdout` 为空的题是**跳过比对**的，概念题没有 stdout，
  塞进 grader 会**全部判对**
- 判分器的 stdout 归一化规则：去掉每行尾部空白、压缩连续空行、整体 strip

### 签到页的布局

热力图是这一页最容易写歪的地方，几条硬约束：

- **月份标签、星期标签、格子必须共用同一份 `grid-template-columns`**。任何一边
  靠手算 margin/padding 去对齐，都会在某个月份或某个字号下错开半格
- **星期标签字号必须小于格子**。11px 的字在 10px 的格子里会把行撑高，
  于是标签逐行往下漂 —— 这是「一二三行对齐、五六行错位」的唯一原因
- **格子宽度用 `minmax(下限, 1fr)`，不要写死像素**。写死的话窄屏要横向滚动、
  宽屏又空一大片；热力图一滚动，「全年」这个整体就没了
- **单元格高度靠 `aspect-ratio: 1` 跟随宽度**，否则窗口变宽会变成扁方块
- 后端给每个格子算好 `row`/`col`，模板只做 `grid-area: row / col`。
  Jinja 的 `loop` **没有 `.parent`**，嵌套循环里拿不到外层索引

### PDF 与中文字体

- 手写 PDF 必须**显式设置颜色和背景**，否则部分阅读器渲染成全黑
- Type0 + Identity-H 下文本必须是 **2 字节 CID**，不是 UTF-16BE
- 嵌入字体需要三层对象：`Type0` → `CIDFontType2` → `FontDescriptor` + `FontFile2`
- Android 的 `NotoSansCJK-Regular.ttc` 是 **CFF 轮廓**，`ttf_subset` 只支持
  TrueType（glyf）。候选列表里 `DroidSansFallback.ttf` 排第一

### Android 打包

- 必须显式声明 `toga-android`。只写 `toga` 会得到 toga-core，运行时
  `No Toga backend could be found`
- `target_os_version` 必须 `< 36`，否则模板的 edge-to-edge 关闭逻辑失效
- `base_theme` 必须是 Material3 系列，AppCompat 会报 `attr/colorOnPrimary not found`
- 构建前确认 JDK 17。版本不对会在 gradle 深处报一个看起来毫不相关的错误

### WebView 的原生能力

Toga 的 Android WebView **只设了 `WebViewClient`**，缺三样东西，表现是三个
「点了没反应」的功能。都在 `pylearn/android_bridge/` 里补齐：

| 缺什么 | 症状 | 补法 |
|---|---|---|
| `WebChromeClient` | `<input type="file">` 点了不弹选择器 | `chrome.py` 的 `FileChooserClient` |
| `DownloadListener` | 导出 PDF 点了毫无反应 | `download.py` 的 `SavingDownloadListener` |
| `OnBackPressedCallback`（enabled） | 返回键直接退出 App | `native.py` 的 `_install_back` |
| `REQUEST_INSTALL_PACKAGES` + FileProvider | 应用内升级装不上新 APK | `native.py` 的 `install_apk`，权限由 `build_apk.sh` 在 create 后注入 Manifest |

两条硬约束：

1. **`WebChromeClient` 是抽象类，`dynamic_proxy` 继承不了**
   （报 `is not a Java interface`）。必须用 `static_proxy`，且要在
   `pyproject.toml` 的 `build_gradle_extra_content` 里声明：

   ```toml
   build_gradle_extra_content = """
   android.defaultConfig.python {
       staticProxy "pylearn.android_bridge.chrome"
       staticProxy "pylearn.android_bridge.download"
   }
   """
   ```

   漏了这一条，运行时不会崩，而是静默退回「没有 WebChromeClient」——
   又变成点了没反应，极难排查。

2. **不要改 `MainActivity.java`**。Briefcase 的 `create` 阶段会整份覆盖
   `src/main/java/org/beeware/android/`，手改的代码活不过下一次构建
   （图标注入也是同一个道理）。所有原生能力都用 `dynamic_proxy` /
   `static_proxy` 在 Python 侧挂。

### 字号系统

字号一律用 `rem`，基准是 `html { font-size: 16px }`，由「我的 → 设置 → 字号」
改写。**不要写死 px** —— 那样设置按钮点了没有任何元素跟随（0.1.5 就是这个 bug）。

`--fs-11` 到 `--fs-20` 是唯一的字号来源，手机端在 media query 里整体抬一档。

---

## 已知限制

- **PDF 中文字体**：App 自带一份 1.1MB 的中文子集字体（`pylearn/assets/cjk-subset.ttf`），
  优先于系统字体。Android 14+ 的 `NotoSansCJK-Regular.ttc` 是 CFF2 轮廓，
  `ttf_subset` 只处理 glyf，所以必须自带
- **笔记附件单文件上限 8MB**
- **代码执行是教学沙箱，不是安全沙箱**。手机上你的代码和 App 跑在同一个进程里，
  恶意代码理论上能读 App 的私有数据——不要运行来历不明的代码
- **在线教程需要联网**。没网时只能重开已缓存过的页面（正文 1 天 / 目录 7 天）
- **只支持 arm64-v8a**

---

## 贡献

欢迎补题目。加一条概念题只需要往对应的 JSON 里加一项：

```json
{
  "id": "my_topic_example",
  "stage": 3,
  "topic": "网络",
  "prompt": "查看监听端口和对应进程应使用？",
  "answer": "ss -lntp",
  "distractors": ["netstat -a", "ss -a", "lsof -i"],
  "explain": "ss 是 netstat 的现代替代：-l 监听、-n 数字、-t TCP、-p 进程。",
  "type": "choice"
}
```

要求：

- `id` 在本科目内唯一
- 选项无重复、至少 3 个
- `explain` 说明**为什么**，不是重复题干
- 改完跑 `uv run python scripts/check_bank.py` 验证

---

## 许可证

MIT

---

## 作者

**armyseven** · [army.seven@outlook.com](mailto:army.seven@outlook.com) ·
[github.com/armyseven](https://github.com/armyseven)
