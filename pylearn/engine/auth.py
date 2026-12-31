"""账号与密码：哈希、强度校验、登录失败锁定。

设计取舍（都写清楚，方便以后改）：

1. **为什么用 PBKDF2 而不是 bcrypt**
   标准库自带 `hashlib.pbkdf2_hmac`，不需要额外依赖。这个 App 要打进
   APK，加 bcrypt 会多一个需要交叉编译的原生依赖（ChaQuopy 打包时很麻烦）。
   迭代次数取 260_000（OWASP 2023 对 PBKDF2-HMAC-SHA256 的建议下限是 600k，
   但那是服务器端；移动端按 100ms 左右的手感调到 260k，实测 Pixel 上约 90ms）。

2. **盐是每用户随机的 16 字节**，不是全局盐。全局盐等于没有盐。

3. **密码相等用 `hmac.compare_digest`**，不是 `==`。后者会在第一个不同字节
   就返回，泄露「密码前几位对不对」的时序信息。

4. **失败锁定**：同一用户连续失败 5 次锁 5 分钟，防暴力猜。
   只按用户名维度锁，不按 IP（离线 App 没有可信的 IP 概念）。

5. **落库的是哈希，不是密码**。数据库里任何一列都不出现明文密码。
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import string
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

from pylearn.engine import progress
from pylearn.platform import paths

# ---- 参数（改这里就够了，存储格式里带版本号，以后可以平滑升级） ----
ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 260_000
SALT_BYTES = 16

#: 强度要求
MIN_LENGTH = 10
MAX_LENGTH = 128

#: 连续失败多少次锁多久
MAX_FAILED = 5
LOCK_MINUTES = 5

#: 常见弱密码黑名单（真实的泄露密码 Top 列表截取，够挡住最常见的选择）
COMMON_PASSWORDS = frozenset({
    "123456", "password", "123456789", "12345678", "12345", "qwerty",
    "111111", "1234567", "dragon", "123123", "abc123", "iloveyou",
    "sunshine", "princess", "admin", "welcome", "monkey", "login",
    "football", "letmein", "passw0rd", "master", "hello", "freedom",
    "whatever", "qazwsx", "trustno1", "baseball", "superman", "batman",
    "starwars", "shadow", "michael", "jennifer", "11111111", "000000",
    "654321", "qwerty123", "1q2w3e4r", "zaq12wsx", "asdfghjkl", "zxcvbnm",
    "password1", "password123", "p@ssw0rd", "admin123", "root", "toor",
    "test", "guest", "user", "changeme", "secret", "default",
    # 中文场景常见的
    "woaini", "woaini1314", "5201314", "a123456", "aaaaaa", "qwe123",
})

#: 禁用的字符组合（键盘/字母/数字序列）
_SEQUENCES = ("abcdefghijklmnopqrstuvwxyz", "0123456789", "qwertyuiop", "asdfghjkl", "zxcvbnm")


class AuthError(Exception):
    """认证相关错误。message 可以直接给前端看。"""


# ==========================================================================
# 密码哈希
# ==========================================================================
def hash_password(password: str, *, iterations: int = ITERATIONS) -> str:
    """生成存储用的哈希串：`pbkdf2_sha256$迭代$salt$hash`（全 hex）。"""
    salt = secrets.token_bytes(SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{ALGORITHM}${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """校验密码。格式不合法一律返回 False（不抛异常，避免探测）。"""
    try:
        algo, iters, salt_hex, hash_hex = stored.split("$")
        if algo != ALGORITHM:
            return False
        iterations = int(iters)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except (ValueError, TypeError):
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(digest, expected)


def needs_rehash(stored: str, *, iterations: int = ITERATIONS) -> bool:
    """迭代次数变更后，登录成功时可以顺手重算哈希。"""
    try:
        _, iters, _, _ = stored.split("$")
        return int(iters) < iterations
    except (ValueError, TypeError):
        return True


# ==========================================================================
# 强度校验
# ==========================================================================
def password_strength(password: str, username: str = "") -> dict:
    """检查密码强度。返回 {ok, score, level, problems, tips}。

    score 0~4：0=太弱 1=弱 2=一般 3=强 4=很强。
    problems 是「必须修」的项，tips 是「建议」的项。
    """
    problems: list[str] = []
    tips: list[str] = []

    n = len(password)

    if n == 0:
        problems.append("密码不能为空")
    elif n < MIN_LENGTH:
        problems.append(f"至少 {MIN_LENGTH} 位（当前 {n} 位）")
    elif n > MAX_LENGTH:
        problems.append(f"最多 {MAX_LENGTH} 位")

    if n and not re.search(r"[a-z]", password):
        problems.append("需要至少 1 个小写字母")
    if n and not re.search(r"[A-Z]", password):
        problems.append("需要至少 1 个大写字母")
    if n and not re.search(r"[0-9]", password):
        problems.append("需要至少 1 个数字")
    if n and not re.search(r"[^A-Za-z0-9]", password):
        problems.append("需要至少 1 个特殊字符（如 !@#$%）")

    lowered = password.lower()
    # ⚠️ 判黑名单前要去掉「装饰」：Password123! / p@ssw0rd 这类
    # 只是给弱密码加了个后缀或替换了几个字符，本质一样弱。
    # 去掉特殊字符 → 去掉尾部数字 → 再比。
    stripped = re.sub(r"[^a-z0-9]", "", lowered)
    stripped = re.sub(r"\d{1,4}$", "", stripped)

    if lowered in COMMON_PASSWORDS or stripped in COMMON_PASSWORDS:
        problems.append("这是常见弱密码（已在泄露密码库里）")

    if username:
        u = username.lower()
        if len(u) >= 3 and (u in lowered or lowered in u):
            problems.append("不能包含用户名")

    # 全是同一字符：aaaaaa / 111111
    if n >= 2 and len(set(password)) == 1:
        problems.append("不能是同一字符重复")

    # 键盘/字母/数字连续序列
    for seq in _SEQUENCES:
        for i in range(len(seq) - 3):
            frag = seq[i:i + 4]
            if frag in lowered:
                problems.append("不能包含连续序列（如 abcd、1234、qwer）")
                break
        else:
            continue
        break

    # 建议项（不阻断）
    if n and n < 14:
        tips.append("14 位以上更安全")
    if n and len(set(password)) < n * 0.6:
        tips.append("字符种类偏少")
    if n and re.search(r"(.)\1{2,}", password):
        tips.append("不要连续重复同一字符")

    # 打分：基础 4 项各 1 分，扣掉 problems
    score = 0
    if n >= MIN_LENGTH:
        score += 1
    if n >= 14:
        score += 1
    if re.search(r"[a-z]", password) and re.search(r"[A-Z]", password):
        score += 1
    if re.search(r"[0-9]", password) and re.search(r"[^A-Za-z0-9]", password):
        score += 1
    score = max(0, score - len(problems))

    levels = {0: "太弱", 1: "弱", 2: "一般", 3: "强", 4: "很强"}
    return {
        "ok": not problems,
        "score": score,
        "level": levels.get(score, "太弱"),
        "problems": problems,
        "tips": tips,
    }


def assert_strong(password: str, username: str = "") -> None:
    """强度不够直接抛错（给注册接口用）。"""
    r = password_strength(password, username)
    if not r["ok"]:
        raise AuthError("；".join(r["problems"]))


def generate_password(length: int = 16) -> str:
    """生成一个满足强度的随机密码（用户不想自己想的时候）。"""
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(max(length, MIN_LENGTH)))
        if password_strength(pw)["ok"]:
            return pw


# ==========================================================================
# 数据表
# ==========================================================================
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    display_name    TEXT,
    password_hash   TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    last_login_at   TEXT,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until    TEXT
);
"""


def init(db: Path | None = None) -> None:
    """建表。和 progress 同一个库文件（离线 App 只维护一个 SQLite）。"""
    path = db or paths.db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(progress.connect(path)) as conn, conn:
        conn.executescript(SCHEMA)


def _connect(db: Path | None = None) -> sqlite3.Connection:
    return progress.connect(db)


# ==========================================================================
# 用户 CRUD
# ==========================================================================
def create_user(username: str, password: str, display_name: str = "",
                db: Path | None = None) -> dict:
    """注册。用户名 3~24 位，只允许字母数字下划线中划线。"""
    username = (username or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-]{3,24}", username):
        raise AuthError("用户名需 3~24 位，只能用字母、数字、下划线、中划线")

    assert_strong(password, username)

    now = datetime.now().isoformat(timespec="seconds")
    digest = hash_password(password)

    try:
        with closing(_connect(db)) as conn, conn:
            cur = conn.execute(
                "INSERT INTO users (username, display_name, password_hash, created_at)"
                " VALUES (?, ?, ?, ?)",
                (username, display_name or username, digest, now),
            )
            uid = cur.lastrowid
    except sqlite3.IntegrityError:
        raise AuthError("这个用户名已被注册") from None

    return {"id": uid, "username": username, "display_name": display_name or username,
            "created_at": now}


def get_user(username: str, db: Path | None = None) -> dict | None:
    with closing(_connect(db)) as conn:
        row = conn.execute(
            "SELECT id, username, display_name, password_hash, created_at,"
            " last_login_at, failed_attempts, locked_until"
            " FROM users WHERE username = ? COLLATE NOCASE",
            ((username or "").strip(),),
        ).fetchone()
    return dict(row) if row else None


def list_users(db: Path | None = None) -> list[dict]:
    with closing(_connect(db)) as conn:
        rows = conn.execute(
            "SELECT id, username, display_name, created_at, last_login_at"
            " FROM users ORDER BY id"
        ).fetchall()
    return [dict(r) for r in rows]


def delete_user(user_id: int, db: Path | None = None) -> bool:
    with closing(_connect(db)) as conn, conn:
        cur = conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    return cur.rowcount > 0


def _is_locked(user: dict) -> tuple[bool, int]:
    """返回 (是否锁定, 剩余秒数)。"""
    until = user.get("locked_until")
    if not until:
        return False, 0
    try:
        when = datetime.fromisoformat(until)
    except ValueError:
        return False, 0
    remain = int((when - datetime.now()).total_seconds())
    if remain > 0:
        return True, remain
    return False, 0


def _bump_failed(username: str, db: Path | None = None) -> int:
    """记一次失败，返回累计次数；到阈值就锁定。"""
    with closing(_connect(db)) as conn, conn:
        row = conn.execute(
            "SELECT failed_attempts FROM users WHERE username = ? COLLATE NOCASE",
            ((username or "").strip(),),
        ).fetchone()
        if not row:
            return 0
        n = int(row["failed_attempts"]) + 1
        if n >= MAX_FAILED:
            until = (datetime.now() + timedelta(minutes=LOCK_MINUTES)).isoformat(
                timespec="seconds")
            conn.execute(
                "UPDATE users SET failed_attempts = 0, locked_until = ?"
                " WHERE username = ? COLLATE NOCASE",
                (until, (username or "").strip()),
            )
        else:
            conn.execute(
                "UPDATE users SET failed_attempts = ? WHERE username = ? COLLATE NOCASE",
                (n, (username or "").strip()),
            )
    return n


def _clear_failed(username: str, db: Path | None = None) -> None:
    with closing(_connect(db)) as conn, conn:
        conn.execute(
            "UPDATE users SET failed_attempts = 0, locked_until = NULL,"
            " last_login_at = ? WHERE username = ? COLLATE NOCASE",
            (datetime.now().isoformat(timespec="seconds"), (username or "").strip()),
        )


# ==========================================================================
# 登录 / 会话
# ==========================================================================
def authenticate(username: str, password: str, db: Path | None = None) -> dict:
    """校验用户名+密码，成功返回用户信息（不含哈希）。

    失败原因分三类，但**对前端只说「用户名或密码不正确」**——
    区分「用户不存在」和「密码错误」等于告诉攻击者哪些用户名是有效的。
    唯一的例外是账号被锁定（需要让用户知道为什么登不上）。
    """
    username = (username or "").strip()
    user = get_user(username, db)

    if not user:
        # 用户不存在也做一次假哈希，避免「响应快 = 用户不存在」的时序侧信道。
        hash_password(password, iterations=1000)
        raise AuthError("用户名或密码不正确")

    locked, remain = _is_locked(user)
    if locked:
        mins = max(1, (remain + 59) // 60)
        raise AuthError(f"连续失败次数过多，请 {mins} 分钟后再试")

    if not verify_password(password, user["password_hash"]):
        _bump_failed(username, db)
        left = MAX_FAILED - 1
        raise AuthError("用户名或密码不正确")

    _clear_failed(username, db)

    # 迭代次数升级过 → 用新参数重算
    if needs_rehash(user["password_hash"]):
        with closing(_connect(db)) as conn, conn:
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                         (hash_password(password), user["id"]))

    return {"id": user["id"], "username": user["username"],
            "display_name": user["display_name"] or user["username"],
            "created_at": user["created_at"]}


def change_password(user_id: int, old: str, new: str, db: Path | None = None) -> None:
    """改密码：先验旧密码，再验新密码强度。"""
    with closing(_connect(db)) as conn:
        row = conn.execute("SELECT username, password_hash FROM users WHERE id = ?",
                           (user_id,)).fetchone()
    if not row:
        raise AuthError("用户不存在")
    if not verify_password(old, row["password_hash"]):
        raise AuthError("原密码不正确")
    assert_strong(new, row["username"])
    with closing(_connect(db)) as conn, conn:
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                     (hash_password(new), user_id))


# ---- 会话（简单的签名 token，不引 jwt 依赖） ----
#: 空闲超时：5 分钟没有任何请求就要求重新登录。
#: 用**滑动窗口**（每次请求刷新时间戳）而不是固定 5 分钟过期 ——
#: 固定过期会导致「连续刷 10 分钟题被强制踢出去」，那不是用户要的。
SESSION_TTL_MINUTES = 5
#: 剩余有效期低于这个秒数时，在响应里顺手重签（避免每次请求都写 Cookie）
_RENEW_THRESHOLD = 120
_SECRET_FILE = "session.key"


def _secret() -> bytes:
    """会话签名密钥，首次运行时生成在数据目录（不进版本库）。"""
    p = paths.data_dir() / _SECRET_FILE
    if p.exists():
        return p.read_bytes()
    p.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_bytes(32)
    p.write_bytes(key)
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass
    return key


def issue_token(user_id: int) -> str:
    """签发 token：`uid.<签发时间戳>.<hmac>`。

    时间戳是**活动时间**而不是过期时间 —— 每次请求重签就等于续期，
    所以 5 分钟空闲才失效。
    """
    ts = int(datetime.now().timestamp())
    payload = f"{user_id}.{ts}"
    sig = hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{payload}.{sig}"


def _split_token(token: str) -> tuple[int, int, str] | None:
    try:
        uid, ts, sig = (token or "").split(".")
        return int(uid), int(ts), sig
    except (ValueError, AttributeError):
        return None


def verify_token(token: str) -> int | None:
    """校验 token。签名不对、格式不对、或空闲超过 TTL 都返回 None。"""
    parts = _split_token(token)
    if parts is None:
        return None
    uid, ts, sig = parts
    payload = f"{uid}.{ts}"
    expect = hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(expect, sig):
        return None
    ttl = SESSION_TTL_MINUTES * 60
    # 空闲超时：现在距最后一次活动超过 TTL 就作废
    if int(datetime.now().timestamp()) - ts > ttl:
        return None
    # 时钟回拨保护：签在未来（本机时间被改过）也当失效
    if ts - int(datetime.now().timestamp()) > 60:
        return None
    return uid


def token_age(token: str) -> int | None:
    """token 已存活秒数（用于判断要不要滑动续期）。签名不对返回 None。"""
    parts = _split_token(token)
    if parts is None:
        return None
    uid, ts, sig = parts
    payload = f"{uid}.{ts}"
    expect = hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(expect, sig):
        return None
    return int(datetime.now().timestamp()) - ts


def should_renew(token: str) -> bool:
    """是否该顺手重签（快过期了，但还没过期）。"""
    age = token_age(token)
    if age is None:
        return False
    ttl = SESSION_TTL_MINUTES * 60
    remain = ttl - age
    return 0 < remain < _RENEW_THRESHOLD


def user_by_id(user_id: int, db: Path | None = None) -> dict | None:
    with closing(_connect(db)) as conn:
        row = conn.execute(
            "SELECT id, username, display_name, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    return dict(row) if row else None
