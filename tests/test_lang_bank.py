"""语言学习题库的回归测试（11 类）。

课数**不是固定值**，由各产权语料的真实条目数反推：
`lessons = min(100, 条目数 // 40)`。所以 4000 条的类是 100 课、
2000 条的类是 50 课 —— 测试全部按 `lessons_for(len(data))` 动态算，
不硬编码课数，否则加语料就得改一堆断言。

守住四条不变量：
1. 每类课数 = `lessons_for(条目数)`，每课 2000 题；
2. 该类全部题目的题干唯一（组合槽不撞车、语料关键字段已去重）；
3. 选项 4 个互不相同且包含正确答案，把正确答案填回去必须判对；
4. 同题号多次生成完全一致（判分对得上）。
"""


from __future__ import annotations

import json
from pathlib import Path

import pytest

from pylearn.bank import subjects
from pylearn.bank.concept import grade_concept
from pylearn.bank.langbase import (
    DATA_ROOT,
    ITEMS_PER_LESSON,
    MAX_LESSONS_PER_CATEGORY,
    QUESTIONS_PER_LESSON,
    lessons_for,
)
from pylearn.curriculum.models import Exercise


def _lessons(cat_key: str) -> int:
    data = json.loads((DATA_ROOT / f"{cat_key}.json").read_text(encoding="utf-8"))
    return lessons_for(len(data))


def _questions(cat_key: str) -> int:
    return _lessons(cat_key) * QUESTIONS_PER_LESSON

#: (科目, 类别 key, 类别名, 题型模式)，顺序就是题库内的课号顺序
CATALOG = [
    ("en", "en_conversation", "交流英语", "vocab"),
    ("en", "en_programming", "编程英语", "vocab"),
    ("en", "en_ielts", "雅思英语", "vocab"),
    ("en", "en_abroad", "出国英语", "vocab"),
    ("zh", "zh_poetry", "古诗词", "poetry"),
    ("zh", "zh_common", "常用词", "lex"),
    ("zh", "zh_idiom", "成语", "lex"),
    ("zh", "zh_four_char", "四字成语", "lex"),
    ("zh", "zh_proverb", "谚语 · 歇后语", "lex"),
    ("ko", "ko_abroad", "出国韩语", "lex"),
    ("ja", "ja_abroad", "出国日语", "lex"),
]

VOCAB_KEYS = [c for c in CATALOG if c[3] == "vocab"]


def _stage_range(subject: str, cat_key: str) -> tuple[int, int]:
    """该类在科目内的课号区间。各类课数不同，要按前面几类的实际课数累加。"""
    start = 1
    for s, k, _n, _m in CATALOG:
        if s != subject:
            continue
        if k == cat_key:
            return start, start + _lessons(k) - 1
        start += _lessons(k)
    raise AssertionError(f"{subject} 没有类别 {cat_key}")


@pytest.mark.parametrize("subject,cat_key,cat_name,mode", CATALOG)
def test_category_scale(subject, cat_key, cat_name, mode):
    mod = subjects.bank_of(subject)
    cats = [c for c in CATALOG if c[0] == subject]
    # 科目题量 = 该类各课数 × 每课题量之和，不是「类别数 × 固定 10 万」
    assert mod.total() == sum(_lessons(c[1]) for c in cats) * QUESTIONS_PER_LESSON
    assert len(mod.stages()) == sum(_lessons(c[1]) for c in cats)
    # 课数上限是 100（再多就需要 8000+ 条语料）
    assert _lessons(cat_key) <= MAX_LESSONS_PER_CATEGORY
    first, last = _stage_range(subject, cat_key)
    assert cat_name in mod.stage_title(first)
    assert cat_name in mod.stage_title(last)
    assert all(mod.stage_size(s) == QUESTIONS_PER_LESSON
               for s in range(first, last + 1))


@pytest.mark.parametrize("subject,cat_key,cat_name,mode", CATALOG)
def test_real_data_entries(subject, cat_key, cat_name, mode):
    data = json.loads((DATA_ROOT / f"{cat_key}.json").read_text(encoding="utf-8"))
    n = len(data)
    # 条数必须是 40 的整数倍（否则最后一课条目不足，组合槽会撞同一条）
    assert n % ITEMS_PER_LESSON == 0, f"{cat_key} 有 {n} 条，不是 40 的整数倍"
    # 至少够一节课，最多按 100 课封顶
    assert ITEMS_PER_LESSON <= n <= MAX_LESSONS_PER_CATEGORY * ITEMS_PER_LESSON
    if mode == "vocab":
        assert all(set(("w", "p", "t", "pos")) <= set(x) for x in data)
        # ⚠️ 只有**词形**必须唯一。音标和释义允许重复 ——
        # 同音词（cite/sight/site）共享音标，多词共享同一中文释义
        # （「到达」= arrive/reach/get to）都是语言事实，不是数据错误。
        assert len({x["w"] for x in data}) == n
    elif mode == "poetry":
        assert all(set(("t", "a", "l")) <= set(x) for x in data)
        assert len({x["t"] for x in data}) == n
        all_lines = [line for x in data for line in x["l"]]
        # 句数不强制等于 8×n：扩语料时可能取到 8~16 句，只要句内不重复
        assert len(all_lines) == len(set(all_lines)) == sum(len(x["l"]) for x in data)
        assert all(len(x["l"]) >= 8 for x in data)
    else:
        assert all(set(("w", "t", "p", "c")) <= set(x) for x in data)
        # 同样只有词形必须唯一：不同成语/谚语可能有相同释义
        # （如「同样」这种通用释义），这是语言事实。
        assert len({x["w"] for x in data}) == n


@pytest.mark.parametrize("subject,cat_key,cat_name,mode", CATALOG)
def test_all_prompts_unique(subject, cat_key, cat_name, mode):
    """该类每一道题逐题生成，题干必须互不相同。"""
    mod = subjects.bank_of(subject)
    first, _ = _stage_range(subject, cat_key)
    seen = set()
    for idx in range(_questions(cat_key)):
        stage = first + idx // QUESTIONS_PER_LESSON
        item = mod.get(f"{stage}.g_{cat_key}.{idx:05d}")
        assert item["prompt"] not in seen, f"重复题干：{item['prompt'][:60]}"
        seen.add(item["prompt"])


@pytest.mark.parametrize("subject,cat_key,cat_name,mode", CATALOG)
def test_options_grade_and_deterministic(subject, cat_key, cat_name, mode):
    mod = subjects.bank_of(subject)
    first, last = _stage_range(subject, cat_key)
    for stage in (first, (first + last) // 2, last):
        items = mod.sample(stage, 20, seed=42)
        assert len({i["id"] for i in items}) == 20
        for it in items:
            opts = it["options"]
            assert len(opts) == 4 and len(set(opts)) == 4
            assert it["correctText"] in opts
            assert grade_concept(it, it["answer"])["ok"]
            assert mod.get(it["id"]) == it
            ex = mod.to_exercise(it)
            assert isinstance(ex, Exercise)
            assert ex.options == opts
            assert ex.answer == it["answer"]


@pytest.mark.parametrize("subject,cat_key,cat_name,mode", CATALOG)
def test_lesson_metadata(subject, cat_key, cat_name, mode):
    mod = subjects.bank_of(subject)
    first, last = _stage_range(subject, cat_key)
    for stage in (first, (first + last) // 2, last):
        topics = mod.topics(stage)
        assert topics
        for t in topics:
            assert len(t["goal"]) >= 8
            assert len(t["points"]) >= 2


def test_poetry_metadata_not_reusing_vocab_text():
    """古诗词题不能套用英语词汇的「学什么 / 知识点」。"""
    mod = subjects.bank_of("zh")
    for it in mod.sample(1, 10, seed=7):
        assert "外语" not in it["goal"] and "词性" not in it["goal"]
        assert "诗句" in it["goal"] or "作品" in it["goal"] or "配对题" in it["goal"]


def test_language_subjects_registered():
    listed = {s["key"]: s for s in subjects.subjects()}
    assert len(listed) == 10
    for key in ("en", "zh", "ko", "ja", "rust"):
        assert key in listed
    for subject, count in (("en", 4), ("zh", 5), ("ko", 1), ("ja", 1)):
        cats = [c[1] for c in CATALOG if c[0] == subject]
        assert len(cats) == count
        assert listed[subject]["total"] == sum(
            _lessons(k) for k in cats) * QUESTIONS_PER_LESSON
    assert subjects.split_qid("en:37.g_en_conversation.00001") == ("en", "37.g_en_conversation.00001")
    assert subjects.join_qid("ko", "1.g_ko_abroad.00001") == "ko:1.g_ko_abroad.00001"


@pytest.mark.parametrize("subject,cat_key,cat_name,mode", VOCAB_KEYS)
def test_english_questions_carry_real_phonetics(subject, cat_key, cat_name, mode):
    """英语题每个英文选项都能查到真实音标；音标题不提前把答案摆出来。"""
    mod = subjects.bank_of(subject)
    data = json.loads((DATA_ROOT / f"{cat_key}.json").read_text(encoding="utf-8"))
    index = {x["w"]: x["p"] for x in data}
    first, _ = _stage_range(subject, cat_key)
    stem_seen = 0
    for idx in range(QUESTIONS_PER_LESSON):
        it = mod.get(f"{first}.g_{cat_key}.{idx:05d}")
        slot = idx % 50
        ph = it["optionPhonetics"]
        if slot in (3, 8):
            # 听音选词 / 看词选音标：再给音标等于泄题
            assert it["phonetic"] == "" and ph is None
            continue
        # ⚠️ `phonetic`（题干主词的音标）和 `optionPhonetics`（选项的音标）
        # 是**两件独立的事**，没有必然关联：
        #   · slot 0「「in」的中文意思是？」—— 主词有音标，但选项是中文释义，
        #     释义没有音标，所以 optionPhonetics 是 None（正确行为）。
        #   · slot 1「「在...期间」对应的英语单词是？」—— 主词是释义没音标，
        #     但选项是单词，**可以**有音标。
        # 所以这里只断言「不越界」和「有值就正确」，不断言两者的相关性。
        if it["phonetic"]:
            stem_seen += 1
            assert it["phonetic"] in {x["p"] for x in data}
        if ph is not None:
            assert len(ph) == len(it["options"]) == 4
        if ph is not None:
            for opt, p in zip(it["options"], ph):
                if not p:
                    continue
                words = [x.strip() for x in opt.split(" / ")]
                assert p == " / ".join(index[w] for w in words)
    assert stem_seen > 0


def test_non_phonetic_modes_have_no_phonetic_hints():
    """古诗词与无读音数据的韩/日语题不该出现音标提示。"""
    for subject, stage in (("zh", 1), ("ko", 1), ("ja", 1)):
        mod = subjects.bank_of(subject)
        for it in mod.sample(stage, 10, seed=3):
            assert it["phonetic"] == ""
            assert it["optionPhonetics"] is None


def test_data_licenses_documented():
    text = (Path(__file__).resolve().parents[1] / "DATA_LICENSES.md").read_text(encoding="utf-8")
    for source in ("ECDICT", "chinese-poetry", "chinese-xinhua",
                   "Japanese-Chinese-thesaurus", "wordcam-dict",
                   "MIT", "Unlicense", "CC BY-SA 4.0"):
        assert source in text
