"""题库体检：结构完整性 + 选项合法性 + 题干重复度。

分三层：
  L1 结构 —— prompt/answer/选项/explain 是否齐全，答案是否落在选项里
  L2 一致性 —— 选项内是否有重复项、答案与干扰项是否撞车
  L3 重复度 —— 题干哈希冲突（同科目内）

用法：.venv-win/Scripts/python.exe check_bank.py [每 stage 抽样数]
"""
from __future__ import annotations

import hashlib
import sys
from collections import Counter, defaultdict

sys.path.insert(0, ".")

from pylearn.bank import subjects  # noqa: E402

SAMPLE_PER_STAGE = int(sys.argv[1]) if len(sys.argv) > 1 else 60


def norm(text: str) -> str:
    """归一化题干：去空白/多余符号，便于判重。"""
    return " ".join(str(text).split())


def check_subject(key: str, subj) -> dict:
    mod = subjects.bank_of(key)
    total = mod.total()
    issues = defaultdict(list)
    prompts: Counter = Counter()
    checked = 0

    # 先拿到章节列表
    stages = sorted({it["stage"] for it in (mod.entries() if hasattr(mod, "entries") else [])})
    if not stages:
        stages = list(range(1, 13))
    # 动态科目靠 topics 探章节
    try:
        st_titles = {}
        for st in range(1, 16):
            try:
                size = mod.stage_size(st)
                if size:
                    st_titles[st] = size
            except Exception:
                break
        if st_titles:
            stages = sorted(st_titles)
    except Exception:
        pass

    for st in stages:
        try:
            size = mod.stage_size(st)
        except Exception:
            continue
        n = min(SAMPLE_PER_STAGE, max(size, 1))
        try:
            items = mod.sample(st, n)
        except Exception as exc:
            issues["sample_failed"].append(f"stage{st}: {exc}")
            continue
        for it in items:
            checked += 1
            prompt = norm(it.get("prompt", ""))
            ans_raw = str(it.get("answer", "")).strip()
            options = [str(x).strip() for x in (it.get("options") or [])]
            explain = str(it.get("explain", "")).strip()

            # 答案字段存的是**选项序号**（字符串数字），不是答案文本。
            # 先按索引解析，解析不了再当文本处理。
            real_answer = ans_raw
            idx_mode = False
            if ans_raw.lstrip("-").isdigit() and options:
                k = int(ans_raw)
                if 0 <= k < len(options):
                    real_answer = options[k]
                    idx_mode = True
                else:
                    issues["answer_index_out_of_range"].append(
                        f"{it.get('id')} idx={k} n_opts={len(options)}")

            if not prompt:
                issues["empty_prompt"].append(it.get("id"))
            if not ans_raw:
                issues["empty_answer"].append(it.get("id"))
            if not options:
                issues["no_options"].append(it.get("id"))
            elif len(set(options)) != len(options):
                issues["dup_options"].append(f"{it.get('id')} {options}")
            if options and real_answer and not idx_mode and real_answer not in options:
                issues["answer_not_in_options"].append(
                    f"{it.get('id')} ans={real_answer[:20]!r} opts={options[:4]}")
            if not explain:
                issues["no_explain"].append(it.get("id"))
            if prompt:
                prompts[hashlib.md5(prompt.encode()).hexdigest()] += 1

    dup = sum(c - 1 for c in prompts.values() if c > 1)
    return {
        "key": key, "name": subj.name, "total": total, "checked": checked,
        "issues": dict(issues), "dup": dup,
        "unique_prompts": len(prompts),
    }


def main() -> int:
    rows = []
    for subj in subjects.subjects():
        key = subj["key"]
        try:
            rows.append(check_subject(key, subjects.get_subject(key)))
        except Exception as exc:
            rows.append({"key": key, "name": subj["name"], "error": f"{type(exc).__name__}: {exc}"})

    print("\n" + "=" * 100)
    print(f"{'科目':<8} {'总题数':>9} {'抽检':>6} {'唯一题干':>8} {'重复':>5}  问题")
    print("-" * 100)
    for r in rows:
        if "error" in r:
            print(f"{r['key']:<8} {'ERROR':>9}  {r['error']}")
            continue
        iss = r["issues"]
        summary = ", ".join(f"{k}×{len(v)}" for k, v in iss.items()) or "—"
        print(f"{r['key']:<8} {r['total']:>9,} {r['checked']:>6} {r['unique_prompts']:>8} "
              f"{r['dup']:>5}  {summary}")
    print("-" * 100)

    # 明细：把每类问题的前 3 条打出来
    print("\n问题明细（每类最多 3 条）：")
    for r in rows:
        for kind, items in r.get("issues", {}).items():
            print(f"  [{r['key']}] {kind}:")
            for it in items[:3]:
                print(f"      {it}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
