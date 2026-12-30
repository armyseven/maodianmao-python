"""TrueType 字体子集化 —— 为了把中文嵌进 PDF。

为什么需要它：PDF 的 14 个内置字体（Helvetica 等）没有中文字形。要让 PDF 显示
中文，必须把字体文件嵌进 PDF，并且把字形描述（glyf）和字符映射（cmap）一起带上。

为什么不直接塞整个字体：一个中文 TTF 通常 5–20MB（STHeiti 13MB）。塞进一篇笔记
的 PDF 里，导出一份 5 行的笔记会得到 13MB 文件。所以必须**子集化**：只保留
这篇笔记实际用到的字。

为什么不用 fontTools：它是纯 Python 库但要装依赖，APK 里多一个包就多一分风险，
而子集化的逻辑对 TrueType 来说不算复杂（见下）。自己写能精确控制产出。

TrueType 子集化的最小必要集合（缺一不可）：
- `head` / `hhea` / `maxp` / `hmtx`：度量与头信息，PDF 里要用来算宽度和行高
- `cmap`：字符→字形 ID 的映射。PDF 用 CID 引用字形，阅读器靠 cmap 反查
- `glyf` + `loca`：字形轮廓。**这是体积大头**，只留用到的字形
- `post`：字形名（可选，但很多阅读器需要）
- `OS/2`：字体度量（可选，影响行距）

流程：
1. 读入 TTF，解析 table directory
2. 按 cmap 把需要的字符映射成 glyph id 集合
3. 重建 `loca`/`glyf`，只保留这些字形（composite glyph 要递归带上被引用的字形）
4. 重建 `cmap`（format 4），`hmtx` 按新顺序裁剪
5. 重新计算 checksum 和 `head.checkSumAdjustment`

限制（写清楚，免得以后以为支持更多）：
- 只处理 TrueType（`glyf` 表存在）。CFF/OTF（如 Android 的 NotoSansCJK.ttc）
  轮廓格式完全不同，这里不支持 —— 会遇到时返回 None，调用方降级到英文模式。
- 不做 hinting 指令重写（`fpgm`/`prep`/`cvt`），会丢掉但字形仍正确。
"""

from __future__ import annotations

import os
import struct
from dataclasses import dataclass, field
from pathlib import Path

__all__ = ["SubsetFont", "load_font", "find_cjk_font"]


# ---------------------------------------------------------------- 表解析
def _read_tables(data: bytes) -> dict[str, bytes]:
    """解析 sfnt table directory。"""
    if len(data) < 12:
        raise ValueError("字体文件太短")
    version = data[:4]
    if version not in (b"\x00\x01\x00\x00", b"true", b"ttcf"):
        raise ValueError(f"不是 TrueType 字体（sfnt 版本 {version!r}）")
    num_tables = struct.unpack(">H", data[4:6])[0]
    tables: dict[str, bytes] = {}
    for i in range(num_tables):
        off = 12 + i * 16
        if off + 16 > len(data):
            break
        tag = data[off:off + 4].decode("latin-1").strip()
        _, offset, length = struct.unpack(">III", data[off + 4:off + 16])
        if offset + length <= len(data):
            tables[tag] = data[offset:offset + length]
    return tables


def _checksum(data: bytes) -> int:
    """sfnt 校验和：按 4 字节大端累加，溢出取模 2^32。"""
    if len(data) % 4:
        data = data + b"\0" * (4 - len(data) % 4)
    total = 0
    for i in range(0, len(data), 4):
        total = (total + struct.unpack(">I", data[i:i + 4])[0]) & 0xFFFFFFFF
    return total


# ---------------------------------------------------------------- cmap
def _parse_cmap(cmap_data: bytes) -> dict[int, int]:
    """解析 cmap，返回 {unicode 码点: glyph id}。

    只处理 format 4（BMP）和 format 12（全 Unicode）。中文全在 BMP 内，
    format 4 够用；format 12 是给扩展区（如 emoji）准备的，顺手支持。
    """
    if len(cmap_data) < 4:
        return {}
    version, num = struct.unpack(">HH", cmap_data[:4])
    best: dict[int, int] = {}

    for i in range(num):
        off = 4 + i * 8
        if off + 8 > len(cmap_data):
            break
        platform, encoding, sub_off = struct.unpack(">HHI", cmap_data[off:off + 8])
        # 只认 Unicode 编码：platform 0 = Unicode，platform 3 + encoding 1/10 = Windows Unicode
        if not (platform == 0 or (platform == 3 and encoding in (1, 10))):
            continue
        if sub_off + 4 > len(cmap_data):
            continue
        fmt = struct.unpack(">H", cmap_data[sub_off:sub_off + 2])[0]
        mapping = _parse_cmap_subtable(cmap_data, sub_off, fmt)
        # 优先用覆盖面更大的（format 12 > format 4）
        if len(mapping) > len(best):
            best = mapping
    return best


def _parse_cmap_subtable(data: bytes, off: int, fmt: int) -> dict[int, int]:
    out: dict[int, int] = {}
    try:
        if fmt == 4:
            seg_x2 = struct.unpack(">H", data[off + 6:off + 8])[0]
            seg = seg_x2 // 2
            ends = struct.unpack(f">{seg}H", data[off + 14:off + 14 + seg_x2])
            starts_off = off + 16 + seg_x2
            starts = struct.unpack(f">{seg}H", data[starts_off:starts_off + seg_x2])
            deltas_off = starts_off + seg_x2
            deltas = struct.unpack(f">{seg}h", data[deltas_off:deltas_off + seg_x2])
            range_off = deltas_off + seg_x2
            ranges = struct.unpack(f">{seg}H", data[range_off:range_off + seg_x2])

            for i in range(seg):
                end, start = ends[i], starts[i]
                if start == 0xFFFF:
                    continue
                delta, ro = deltas[i], ranges[i]
                for cp in range(start, min(end, start + 2048) + 1):  # 限段长度防畸形字体
                    if ro == 0:
                        gid = (cp + delta) & 0xFFFF
                    else:
                        gi = range_off + i * 2 + ro + (cp - start) * 2
                        if gi + 2 > len(data):
                            continue
                        gid = struct.unpack(">H", data[gi:gi + 2])[0]
                        if gid:
                            gid = (gid + delta) & 0xFFFF
                    if gid:
                        out[cp] = gid
        elif fmt == 12:
            n_groups = struct.unpack(">I", data[off + 12:off + 16])[0]
            for i in range(min(n_groups, 65536)):
                g = off + 16 + i * 12
                if g + 12 > len(data):
                    break
                sc, ec, sg = struct.unpack(">III", data[g:g + 12])
                if ec - sc > 65536:  # 防畸形
                    continue
                for cp in range(sc, ec + 1):
                    out[cp] = sg + (cp - sc)
    except (struct.error, IndexError):
        pass
    return out


# ---------------------------------------------------------------- glyf/loca
def _parse_loca(loca_data: bytes, num_glyphs: int, long_format: bool) -> list[int]:
    if long_format:
        n = min(num_glyphs + 1, len(loca_data) // 4)
        return list(struct.unpack(f">{n}I", loca_data[:n * 4]))
    n = min(num_glyphs + 1, len(loca_data) // 2)
    return [x * 2 for x in struct.unpack(f">{n}H", loca_data[:n * 2])]


def _composite_parts(glyf_data: bytes, start: int, end: int) -> list[int]:
    """取合成字形引用的子字形 id（复合字形由多个简单字形拼成，必须一起保留）。"""
    out: list[int] = []
    if end - start < 10:
        return out
    try:
        num_contours = struct.unpack(">h", glyf_data[start:start + 2])[0]
        if num_contours >= 0:
            return out  # 简单字形
        pos = start + 10
        while pos + 4 <= end:
            flags, glyph_index = struct.unpack(">HH", glyf_data[pos:pos + 4])
            out.append(glyph_index)
            pos += 4
            # 跳过参数（偏移或点号）
            if flags & 0x0001:  # ARG_1_AND_2_ARE_WORDS
                pos += 4
            else:
                pos += 2
            if flags & 0x0008:  # WE_HAVE_A_SCALE
                pos += 2
            elif flags & 0x0040:  # WE_HAVE_AN_X_AND_Y_SCALE
                pos += 4
            elif flags & 0x0080:  # WE_HAVE_A_TWO_BY_TWO
                pos += 8
            if not flags & 0x0020:  # MORE_COMPONENTS
                break
    except struct.error:
        pass
    return out


# ---------------------------------------------------------------- 主类
@dataclass
class SubsetFont:
    """子集化后的字体，可被 pdf_writer 嵌入。"""

    name: str
    units_per_em: int
    ascent: int
    descent: int
    #: 字符 → 子集内字形索引（PDF 里当 CID 用）
    cmap: dict[int, int] = field(default_factory=dict)
    #: 子集内每个字形的宽度（1/1000 em）
    widths: list[int] = field(default_factory=list)
    #: 打包好的 TTF 字节（glyph 0 必须是 .notdef）
    data: bytes = b""
    missing: set[int] = field(default_factory=set)

    def has(self, ch: str) -> bool:
        return ord(ch) in self.cmap

    def width_of(self, ch: str) -> int:
        gid = self.cmap.get(ord(ch), 0)
        if 0 <= gid < len(self.widths):
            return self.widths[gid]
        return self.units_per_em // 2


def load_font(path: str, chars: str) -> SubsetFont | None:
    """从 TTF/TTC 加载并子集化，只保留 `chars` 里出现的字。

    返回 None 表示这个字体不支持（CFF 轮廓、损坏、找不到中文字形），
    调用方应降级处理而不是崩。
    """
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError:
        return None

    # TTC 集合：取第一个包含 glyf 的字体
    if raw[:4] == b"ttcf":
        data = _pick_from_collection(raw)
        if data is None:
            return None
    else:
        data = raw

    tables = _read_tables(data)
    if "glyf" not in tables or "loca" not in tables:
        return None  # CFF/OTF，本模块不支持

    cmap_all = _parse_cmap(tables.get("cmap", b""))
    if not cmap_all:
        return None

    # 需要的码点 → glyph id（保持首次出现顺序，输出稳定）
    needed: list[int] = []
    seen: dict[int, int] = {}
    missing: set[int] = set()
    for ch in chars:
        cp = ord(ch)
        if cp in seen or cp in missing:
            continue
        gid = cmap_all.get(cp)
        if gid is None or gid == 0:
            missing.add(cp)
        else:
            seen[cp] = gid
            needed.append(gid)

    # 合成字形要递归带上子字形
    glyf = tables["glyf"]
    head = tables["head"]
    index_to_loc = struct.unpack(">h", head[50:52])[0]
    num_glyphs = struct.unpack(">H", tables["maxp"][4:6])[0]
    loca = _parse_loca(tables["loca"], num_glyphs, index_to_loc == 1)

    keep = set(needed)
    queue = list(needed)
    while queue:
        gid = queue.pop()
        if gid + 1 >= len(loca):
            continue
        for child in _composite_parts(glyf, loca[gid], loca[gid + 1]):
            if child not in keep:
                keep.add(child)
                queue.append(child)

    # 0 号字形（.notdef）永远保留
    keep.add(0)
    order = sorted(keep)
    remap = {old: new for new, old in enumerate(order)}

    # ---- 重建 glyf / loca ----
    new_glyf = bytearray()
    new_loca = [0]
    for gid in order:
        if gid + 1 < len(loca):
            chunk = glyf[loca[gid]:loca[gid + 1]]
            # 复合字形里的 gid 要改写成新索引
            if len(chunk) >= 10 and struct.unpack(">h", chunk[:2])[0] < 0:
                chunk = _rewrite_composite(chunk, remap)
        else:
            chunk = b""
        new_glyf += chunk
        # 4 字节对齐
        while len(new_glyf) % 4:
            new_glyf += b"\0"
        new_loca.append(len(new_glyf))

    # ---- 重建 hmtx ----
    hhea = tables["hhea"]
    num_hmetrics = struct.unpack(">H", hhea[34:36])[0]
    hmtx = tables["hmtx"]
    new_hmtx = bytearray()
    widths: list[int] = []
    upm = struct.unpack(">H", head[18:20])[0] or 1000
    for gid in order:
        if gid < num_hmetrics:
            aw, _lsb = struct.unpack(">Hh", hmtx[gid * 4:gid * 4 + 4])
        elif num_hmetrics:
            aw, _lsb = struct.unpack(">Hh", hmtx[(num_hmetrics - 1) * 4:(num_hmetrics - 1) * 4 + 4])
        else:
            aw = upm // 2
        widths.append(round(aw * 1000 / upm))
        new_hmtx += struct.pack(">Hh", aw, 0)

    # ---- 重建 cmap（format 4，单段）----
    new_cmap = _build_cmap4({cp: remap[gid] for cp, gid in seen.items() if gid in remap})

    # ---- 组装新字体 ----
    new_tables: dict[str, bytes] = {
        "cmap": new_cmap,
        "glyf": bytes(new_glyf),
        "loca": _build_loca(new_loca),
        "hmtx": bytes(new_hmtx),
        "head": _patch_head(head, len(new_glyf), len(new_loca) - 1),
        "hhea": _patch_hhea(hhea, len(order)),
        "maxp": _patch_maxp(tables["maxp"], len(order)),
    }
    # ---- post 必须重建，不能原样复制 ----
    # post 表的 version 2.0 里带着**全部字形的名字**（Pascal 字符串）。
    # 文泉驿正黑这种 4 万字形的字体，post 表有 450KB —— 原样复制等于子集化白做
    # （实测 5 个汉字的 PDF 带出 455KB 字体，超出 200KB 上限）。
    # 这里直接换成 version 3.0：不含任何字形名，只有 32 字节，PostScript 打印机
    # 用不上字形名，屏幕和 PDF 渲染完全不受影响。
    new_tables["post"] = _build_post_v3()

    for tag in ("OS/2", "name", "cvt ", "fpgm", "prep"):
        if tag in tables:
            new_tables[tag] = tables[tag]

    packed = _pack_sfnt(new_tables)
    if packed is None:
        return None

    return SubsetFont(
        name=path.rsplit("/", 1)[-1],
        units_per_em=upm,
        ascent=struct.unpack(">h", hhea[4:6])[0],
        descent=struct.unpack(">h", hhea[6:8])[0],
        cmap={cp: remap[gid] for cp, gid in seen.items() if gid in remap},
        widths=widths,
        data=packed,
        missing=missing,
    )


def _pick_from_collection(raw: bytes) -> bytes | None:
    """从 TTC 里挑一个 TrueType（有 glyf）的字体。"""
    try:
        num = struct.unpack(">I", raw[8:12])[0]
        offsets = struct.unpack(f">{num}I", raw[12:12 + num * 4])
    except struct.error:
        return None
    for off in offsets:
        try:
            n = struct.unpack(">H", raw[off + 4:off + 6])[0]
            has_glyf = False
            for i in range(n):
                t = off + 12 + i * 16
                if raw[t:t + 4] == b"glyf":
                    has_glyf = True
                    break
            if has_glyf:
                # 把单个字体抽出来：重建 sfnt
                tables: dict[str, bytes] = {}
                for i in range(n):
                    t = off + 12 + i * 16
                    tag = raw[t:t + 4].decode("latin-1").strip()
                    _, o, l = struct.unpack(">III", raw[t + 4:t + 16])
                    tables[tag] = raw[o:o + l]
                packed = _pack_sfnt(tables)
                if packed:
                    return packed
        except struct.error:
            continue
    return None


def _rewrite_composite(chunk: bytes, remap: dict[int, int]) -> bytes:
    """把复合字形里的 glyph index 改写成新索引。"""
    buf = bytearray(chunk)
    pos = 10
    while pos + 4 <= len(buf):
        flags, gid = struct.unpack(">HH", buf[pos:pos + 4])
        new_gid = remap.get(gid, 0)
        buf[pos + 2:pos + 4] = struct.pack(">H", new_gid)
        pos += 4
        if flags & 0x0001:
            pos += 4
        else:
            pos += 2
        if flags & 0x0008:
            pos += 2
        elif flags & 0x0040:
            pos += 4
        elif flags & 0x0080:
            pos += 8
        if not flags & 0x0020:
            break
    return bytes(buf)


def _build_loca(offsets: list[int]) -> bytes:
    """loca：偏移都 < 65536*2 时用 short 格式省空间。"""
    if offsets[-1] < 0x20000:
        return struct.pack(f">{len(offsets)}H", *[o // 2 for o in offsets])
    return struct.pack(f">{len(offsets)}I", *offsets)


def _build_cmap4(mapping: dict[int, int]) -> bytes:
    """构造 format 4 cmap（只覆盖 BMP，够中文用）。

    format 4 用「段」表示连续码点区间。为简单起见这里每个码点一段 ——
    体积略大但逻辑简单可靠。200 个字的笔记大约 3KB，可以接受。
    """
    items = sorted(mapping.items())
    segs: list[tuple[int, int, int]] = []  # (start, end, delta)
    for cp, gid in items:
        if cp > 0xFFFF:
            continue
        delta = (gid - cp) & 0xFFFF
        if segs and segs[-1][1] + 1 == cp and segs[-1][2] == delta:
            segs[-1] = (segs[-1][0], cp, delta)
        else:
            segs.append((cp, cp, delta))
    segs.append((0xFFFF, 0xFFFF, 1))  # 必须的结束段

    seg_count = len(segs)
    seg_x2 = seg_count * 2
    ends = b"".join(struct.pack(">H", s[1]) for s in segs)
    starts = b"".join(struct.pack(">H", s[0]) for s in segs)
    deltas = b"".join(struct.pack(">H", s[2]) for s in segs)
    ranges = b"\0\0" * seg_count

    body = struct.pack(">HHHHHHH", 4, 16 + seg_x2 * 4, 0, seg_x2,
                       _pow2_floor(seg_count), seg_count * 2, 0)
    body += ends + b"\0\0" + starts + deltas + ranges

    # cmap 头 + 一个 encoding record（platform 3, encoding 1, offset 12）
    header = struct.pack(">HH", 0, 1) + struct.pack(">HHI", 3, 1, 12)
    return header + body


def _pow2_floor(n: int) -> int:
    p = 1
    while p * 2 <= n:
        p *= 2
    return p


def _patch_head(head: bytes, glyf_len: int, num_glyphs: int) -> bytes:
    """重设 indexToLocFormat 和 checkSumAdjustment（后者在最后统一算）。"""
    buf = bytearray(head)
    loc_format = 0 if glyf_len < 0x20000 else 1
    buf[50:52] = struct.pack(">h", loc_format)
    buf[8:12] = b"\0\0\0\0"  # checkSumAdjustment 稍后填
    return bytes(buf)


def _patch_hhea(hhea: bytes, num_glyphs: int) -> bytes:
    buf = bytearray(hhea)
    buf[34:36] = struct.pack(">H", num_glyphs)  # numberOfHMetrics
    return bytes(buf)


def _patch_maxp(maxp: bytes, num_glyphs: int) -> bytes:
    buf = bytearray(maxp)
    buf[4:6] = struct.pack(">H", num_glyphs)
    return bytes(buf)


def _build_post_v3() -> bytes:
    """post 表 version 3.0：只有表头，不含字形名。

    布局（全部大端）：
        Fixed version = 0x00030000
        Fixed italicAngle
        FWord underlinePosition
        FWord underlineThickness
        uint32 isFixedPitch
        uint32 minMemType42
        uint32 maxMemType42
        uint32 minMemType1
        uint32 maxMemType1
    共 32 字节。v3 的规范里没有字形名数组。
    """
    return struct.pack(">IIhhIIIII",
                       0x00030000,   # version 3.0
                       0,            # italicAngle = 0
                       -100,         # underlinePosition
                       50,           # underlineThickness
                       0,            # isFixedPitch = false
                       0, 0, 0, 0)   # mem usage，全 0


def _pack_sfnt(tables: dict[str, bytes]) -> bytes | None:
    """按 sfnt 规范打包：表按 tag 排序，4 字节对齐，写 checksum。"""
    tags = sorted(tables)
    if not tags:
        return None
    n = len(tags)
    # 搜索范围：16 的最大 2 的幂
    entry_selector = 0
    p = 1
    while p * 2 <= n:
        p *= 2
        entry_selector += 1
    search_range = p * 16
    range_shift = n * 16 - search_range

    header = struct.pack(">IHHHH", 0x00010000, n, search_range,
                         entry_selector, range_shift)
    offset = 12 + n * 16
    dirs = b""
    body = b""
    head_offset = None
    for tag in tags:
        data = tables[tag]
        dirs += tag.encode("latin-1").ljust(4)[:4]
        dirs += struct.pack(">III", _checksum(data), offset + len(body), len(data))
        if tag == "head":
            head_offset = offset + len(body)
        body += data
        while len(body) % 4:
            body += b"\0"

    out = bytearray(header + dirs + body)
    if head_offset is not None:
        # checkSumAdjustment = 0xB1B0AFBA - 整个文件的 checksum
        total = _checksum(bytes(out))
        adj = (0xB1B0AFBA - total) & 0xFFFFFFFF
        out[head_offset + 8:head_offset + 12] = struct.pack(">I", adj)
    return bytes(out)


# ---------------------------------------------------------------- 找字体
#: 候选字体路径。按平台列，第一个能用的就赢。
#: 优先 TTF（本模块只支持 glyf）；CFF 的会返回 None 然后试下一个。
FONT_CANDIDATES = (
    # ① App 自带的子集字体（首选）
    #    为什么必须自带：Android 14+ 的 /system/fonts/NotoSansCJK-Regular.ttc 是
    #    **CFF2 轮廓**，本模块只处理 glyf，于是设备上没有可用字体 ——
    #    PDF 导出会静默退化成 Helvetica，打开全是空白（真机实测踩过）。
    #    这是从文泉驿正黑取的 3755 个常用汉字 + 标点，约 1MB。
    str(Path(__file__).resolve().parent.parent / "assets" / "cjk-subset.ttf"),
    # ② 系统字体（Android 老版本 / 桌面）
    "/system/fonts/DroidSansFallback.ttf",
    "/system/fonts/NotoSansCJK-Regular.ttc",
    "/system/fonts/NotoSansSC-Regular.otf",
    # macOS
    "/System/Library/Fonts/STHeiti Light.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Supplemental/Songti.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
    # Windows。注意本模块只吃 TrueType（glyf），CFF/OTF 会返回 None 然后试下一个：
    #   simhei.ttf   黑体，纯 TrueType，最保险
    #   msyh.ttc     微软雅黑（TTC 容器，内部是 TrueType，能读）
    #   simsun.ttc   宋体（同上）
    #   Deng.ttf     等线
    # 首选仍是上面的 assets/cjk-subset.ttf，这些只是兜底（自带字体缺失时）。
    # Windows 上路径从 WINDIR 拼，不硬编码 C:\（系统盘不一定是 C）。
    str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "simhei.ttf"),
    str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "msyh.ttc"),
    str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "simsun.ttc"),
    str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "Deng.ttf"),
    str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "msyhbd.ttc"),
    # Linux。路径要覆盖不同发行版的实际安装位置：
    #   Debian/Ubuntu 的 fonts-wqy-zenhei → /usr/share/fonts/truetype/wqy/wqy-zenhei.ttc
    #   Debian/Ubuntu 的 fonts-noto-cjk   → /usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc
    #   Fedora/Rocky 的 wqy-zenhei         → /usr/share/fonts/wqy-zenhei/wqy-zenhei.ttc
    # 写漏一个路径，那个发行版上的 PDF 导出就会静默退化成不含中文（只有 Helvetica）。
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/wqy-zenhei/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc",
)


def find_cjk_font(chars: str) -> SubsetFont | None:
    """找一个能覆盖 `chars` 里中文字的字体并子集化。

    判定标准是**实际覆盖**而不是「路径看起来像中文字体」：有些系统里的
    「中文字体」其实只是名字带 CJK，字形不全。这里要求覆盖 >= 80% 的
    中文字符才算可用，否则换下一个。
    """
    import os

    cjk = {c for c in chars if ord(c) > 0x2E80}
    if not cjk:
        return None  # 没中文，不需要嵌字体

    for path in FONT_CANDIDATES:
        if not os.path.exists(path):
            continue
        font = load_font(path, chars)
        if font is None:
            continue
        covered = sum(1 for c in cjk if ord(c) in font.cmap)
        if covered / len(cjk) >= 0.8:
            return font
    return None
