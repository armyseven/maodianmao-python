"""多科目题库路由：把「科目」提到题库之外。

为什么要有这一层：0.1.1 的题库只有一门 Python，`bank.core` 里的 `stage`/`slug`
直接就是 Python 的十重境界。加到 linux / docker / k8s / 驾照之后，如果继续让
所有科目共用一套 stage 编号，`B1.print_hello.0000` 这种题号就会歧义 —— 每个
科目都有 B1。所以题号前面加科目前缀：

    py:B1.print_hello.0000        Python 第 1 重
    docker:C1.volume_mount.0003   Docker 第 1 章
    k8s:B2.pod_probe.0012         K8s 第 2 章

旧题号（无冒号）默认按 Python 解释，0.1.1 存下来的错题记录不会失效。

科目注册表用**惰性导入**：`SPEC` 只存模块路径字符串，真到用的时候才 import。
这样加一个科目不需要动 core，也不会让「启动时把 5 门课的生成器全加载」拖慢首屏
—— 手机上冷启动慢一秒，用户是会卸载的。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pylearn.bank.core import BankError


@dataclass(frozen=True)
class Subject:
    """一门科目（专栏）。

    `key` 进题号（如 `py:B1.x.0000`），必须短且是 ASCII；
    `icon` 是 emoji，界面里当标识用，不引入图标字体。
    """

    key: str
    name: str
    subtitle: str
    module: str
    icon: str = "📘"
    tags: tuple[str, ...] = field(default_factory=tuple)


#: 科目注册表。顺序就是界面上的展示顺序。
SUBJECTS: dict[str, Subject] = {
    "py": Subject(
        key="py",
        name="Python 修仙编程",
        subtitle="十重境界，从第一个 print 到能独立写 200 行小项目。",
        module="pylearn.bank.core",
        icon="🐍",
        tags=("编程", "入门到进阶"),
    ),
    "linux": Subject(
        key="linux",
        name="Linux 运维",
        subtitle="命令、权限、进程、网络、Shell，运维日常的那点事。",
        module="pylearn.bank.gen_linux",
        icon="🐧",
        tags=("运维", "命令"),
    ),
    "docker": Subject(
        key="docker",
        name="Docker 容器",
        subtitle="镜像、容器、网络、存储、Compose，写一次到处跑。",
        module="pylearn.bank.gen_docker",
        icon="🐳",
        tags=("容器", "部署"),
    ),
    "k8s": Subject(
        key="k8s",
        name="K8s 编排",
        subtitle="Pod、Service、探针、调度、故障排查，集群运维核心。",
        module="pylearn.bank.gen_k8s",
        icon="☸️",
        tags=("容器", "集群"),
    ),
    "rust": Subject(
        key="rust",
        name="Rust 系统编程",
        subtitle="所有权、借用、生命周期、并发，写安全的系统级代码。",
        module="pylearn.bank.gen_rust",
        icon="🦀",
        tags=("编程", "系统级"),
    ),
    "driving": Subject(
        key="driving",
        name="驾照刷题",
        subtitle="科目一 / 科目四，交规、标志、灯光、应急处置。",
        module="pylearn.bank.gen_driving",
        icon="🚗",
        tags=("考试", "交规"),
    ),
    "en": Subject(
        key="en",
        name="英语学习",
        subtitle="交流 / 编程 / 雅思 / 出国英语，4 类共 400 课。",
        module="pylearn.bank.gen_en",
        icon="🗣️",
        tags=("语言", "英语"),
    ),
    "zh": Subject(
        key="zh",
        name="汉语学习",
        subtitle="古诗词 / 常用词 / 成语 / 四字成语 / 谚语，5 类共 400 课。",
        module="pylearn.bank.gen_zh",
        icon="📜",
        tags=("语言", "汉语"),
    ),
    "ko": Subject(
        key="ko",
        name="韩语学习",
        subtitle="出国韩语，韩中词义对应，50 课。",
        module="pylearn.bank.gen_ko",
        icon="한",
        tags=("语言", "韩语"),
    ),
    "ja": Subject(
        key="ja",
        name="日语学习",
        subtitle="出国日语，日中词义对应，50 课 10 万题。",
        module="pylearn.bank.gen_ja",
        icon="あ",
        tags=("语言", "日语"),
    ),
}

#: 默认科目。旧题号（不带前缀）按它解释。
DEFAULT_SUBJECT = "py"


def split_qid(qid: str) -> tuple[str, str]:
    """把题号拆成 (科目, 科目内题号)。无冒号时按默认科目。

    `B1.print_hello.0000` → ('py', 'B1.print_hello.0000')
    `docker:C1.a.0000`    → ('docker', 'C1.a.0000')
    """
    if ":" in qid:
        key, _, rest = qid.partition(":")
        if key not in SUBJECTS:
            raise BankError(f"未知科目：{key}")
        return key, rest
    return DEFAULT_SUBJECT, qid


def join_qid(subject: str, inner: str) -> str:
    """拼回带前缀的题号。默认科目不加前缀，保持与 0.1.1 的题号兼容。"""
    if subject == DEFAULT_SUBJECT:
        return inner
    return f"{subject}:{inner}"


def get_subject(key: str) -> Subject:
    try:
        return SUBJECTS[key]
    except KeyError:
        raise BankError(f"未知科目：{key}") from None


def subjects() -> list[dict]:
    """界面用的科目清单（带题量）。"""
    out = []
    for key, subj in SUBJECTS.items():
        out.append({
            "key": key,
            "name": subj.name,
            "subtitle": subj.subtitle,
            "icon": subj.icon,
            "tags": list(subj.tags),
            "total": _size_of(key),
        })
    return out


def _module_of(key: str):
    """取科目背后的题库模块。惰性导入，避免启动时全加载。"""
    import importlib

    subj = get_subject(key)
    return importlib.import_module(subj.module)


def _size_of(key: str) -> int:
    mod = _module_of(key)
    if key == DEFAULT_SUBJECT:
        return mod.total()
    return mod.total()


def bank_of(key: str):
    """返回该科目的题库模块。所有科目实现同一组接口：

        total() -> int
        stage_size(stage) -> int
        topics(stage) -> list[dict]
        get(inner_qid) -> dict
        sample(stage, n, topic, seed) -> list[dict]
        stats() -> dict
        to_exercise(item) -> Exercise
        stage_title(stage) -> str
    """
    return _module_of(key)


def safe_bank_of(key: str):
    """取模块；科目不存在或模块导入失败时返回 None。

    给「展示用」的路径用：界面少一门课可以降级显示，不该 500。
    但**判分路径不许用它** —— 那里必须让错误冒出来。
    """
    try:
        return _module_of(key)
    except Exception:  # noqa: BLE001
        return None
