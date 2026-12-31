"""`rust` 科目题库。

结构同 linux / docker / k8s：
- `data/bank/rust.json` 放人工精选的概念题（`entries` + `stageTitles`）
- `gen_rust_dyn.py` 放可计算出答案的动态生成题（`_build_*` + `FAMILIES`）
- 本模块只做转发，让 `subjects.py` 认同一组接口
"""

from __future__ import annotations

from pylearn.bank.concept import ConceptBank

STAGE_TITLES = {
    1: "基础入门", 2: "所有权与借用", 3: "类型系统", 4: "流程控制",
    5: "函数与闭包", 6: "结构体与枚举", 7: "集合", 8: "错误处理",
    9: "泛型与 trait", 10: "生命周期", 11: "模块与 crate", 12: "并发",
}

bank = ConceptBank("rust", STAGE_TITLES,
                   gen_module="pylearn.bank.gen_rust_dyn")


# 引擎接口转发：subjects.py 只认这几个名字
def total() -> int:
    return bank.total()


def stage_size(stage: int) -> int:
    return bank.stage_size(stage)


def stage_title(stage: int) -> str:
    return bank.stage_title(stage)


def topics(stage: int) -> list[dict]:
    return bank.topics(stage)


def get(qid: str) -> dict:
    return bank.get(qid)


def sample(stage: int, n: int, topic: str | None = None, seed=None) -> list[dict]:
    return bank.sample(stage, n, topic=topic, seed=seed)


def stats() -> dict:
    return bank.stats()


def to_exercise(item: dict):
    return bank.to_exercise(item)


def parse_id(qid: str):
    return bank.parse_id(qid)


def entries() -> list[dict]:
    """原始条目列表（搜索用）。"""
    return bank.entries()
