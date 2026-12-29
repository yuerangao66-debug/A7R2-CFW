"""ILCE-7RM2 4.01 non-executable UX resources. Python 3.8+, offline, standard library.

All offsets are file-relative bytes. The profile is deliberately limited to
observed structures. Input paths are never constructed from XDB strings.
"""

import argparse
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from io import StringIO
import json
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
APP = Path(os.environ.get("A7R2_APP") or ROOT / "samples/share/app")
OUT = ROOT / "reports/p11"
LIMIT = 128 * 1024 * 1024
EN = "string_english.uxc"
ZH = "string_simplifiedchinese.uxc"
PREFIX = "../../../usr/share/app/"
TARGETS = (
    ("对焦标准", "Focus Standard"),
    ("对焦设置", "Focus Settings"),
    ("对焦区域", "Focus Area"),
    ("白平衡", "White Balance"),
    ("创意风格", "Creative Style"),
    ("照片配置文件", "Picture Profile"),
    ("版本", "Version"),
)


class ResourceError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise ResourceError(message)


def hexid(i):
    return "0x%08X" % i


def read_input(path, root):
    require(
        path.resolve().parent == root and path.is_file() and not path.is_symlink(),
        "not a regular file in share/app",
    )
    size = path.stat().st_size
    require(0 < size <= LIMIT, "file size outside allowed range")
    with path.open("rb") as f:
        data = f.read(size + 1)
    require(len(data) == size, "file length changed during read")
    return data


def u32(b, at):
    require(0 <= at <= len(b) - 4, "truncated u32 at %d" % at)
    return struct.unpack_from("<I", b, at)[0]


def head(b, allowed):
    require(16 <= len(b) <= LIMIT and len(b) % 4 == 0, "invalid size or alignment")
    require(b[:4] in allowed, "unrecognized UX signature/revision")
    require(
        b[4:8] == bytes(4)
        or (b[:4], u32(b, 4)) in ((b"uxd\x07", 0x04000000), (b"uxc\x07", 0x08000000)),
        "unrecognized header field at +4",
    )
    return struct.unpack_from("<HH", b, 8)


def array9(b, at, stop, namespace):
    """Observed 32-bit byte offsets relative to the end of the index."""
    require(at + 8 <= stop <= len(b), "truncated type-9 table")
    require(struct.unpack_from("<HH", b, at) == (9, namespace), "unexpected table header")
    packed = u32(b, at + 4)
    n = packed & 8191
    base = at + 8 + 4 * n
    require(0 < n == packed >> 13 and base < stop, "invalid type-9 count")
    offsets = [base + u32(b, at + 8 + 4 * i) for i in range(n)] + [stop]
    require(
        offsets[0] == base and all(x % 4 == 0 and x < y for x, y in zip(offsets, offsets[1:])),
        "invalid type-9 offsets",
    )
    return list(zip(offsets, offsets[1:]))


def parse_xdb(b):
    require(head(b, {b"uxa\x07"}) == (9, 0), "unsupported XDB root")
    rows = []
    for ns, (a, end) in enumerate(array9(b, 8, len(b), 0)):
        direct = b[a] == 0x80
        entries = [(a, end)] if direct else array9(b, a, end, ns)
        for bank, (offset, stop) in enumerate(entries):
            require(b[offset] == 0x80, "bad name marker")
            z = b.find(b"\0", offset + 1, stop)
            require(
                offset + 1 < z and 1 <= stop - z <= 4 and not any(b[z:stop]), "bad name boundary"
            )
            raw = b[offset + 1 : z]
            require(all(32 <= c <= 126 for c in raw), "non-ASCII XDB name")
            name = raw.decode("ascii")
            kind = (
                "placeholder"
                if "__Dummy_" in name
                else "file" if name.endswith((".uxc", ".uxb")) else "unknown"
            )
            rows.append(
                dict(
                    ns=ns,
                    bank=bank,
                    entry_offset=a,
                    name_offset=offset + 1,
                    form="direct" if direct else "array",
                    name=name,
                    kind=kind,
                )
            )
    return rows


def xdb_inventory(rows, local):
    """Audit exact names and the one observed /usr/share/app path prefix. No path traversal."""
    names = Counter(x["name"] for x in rows)
    leaves = Counter(x["name"].rsplit("/", 1)[-1] for x in rows if x["kind"] == "file")
    covered = set()
    result = []
    for item in rows:
        name = item["name"]
        leaf = name.rsplit("/", 1)[-1]
        match = item["kind"]
        if match == "file":
            if name == leaf and leaf in local:
                match = "direct"
            elif name == PREFIX + leaf and leaf in local:
                match = "app_prefix"
            else:
                match = "not_in_app"
        present = match in ("direct", "app_prefix")
        if present:
            covered.add(leaf)
        result.append(
            dict(
                item,
                occurrences=names[name],
                basename_occurrences=leaves.get(leaf, 0),
                match=match,
                local_file=leaf if present else "",
            )
        )

    def repeated(counts):
        return {s: n for s, n in counts.items() if n > 1}

    summary = dict(
        names=len(rows),
        distinct_names=len(names),
        namespaces=len({x["ns"] for x in rows}),
        duplicates=repeated(names),
        duplicate_file_basenames=repeated(leaves),
        by_match=dict(Counter(r["match"] for r in result)),
        by_extension=dict(Counter(r["name"][-3:] for r in result if r["kind"] == "file")),
        distinct_local_files=len(covered),
        local_unindexed=sorted(set(local) - covered),
        missing=[r["name"] for r in result if r["match"] == "not_in_app"],
    )
    return result, summary


@dataclass(frozen=True)
class Record:
    slot: int
    offset: int
    end: int
    rid: int
    text: Optional[str] = None


def index_slots(b, fmt):
    """Type 8 is compact, type 15 uses a split table of 16-bit and extended offsets."""
    require(fmt in (8, 15), "unsupported entry format")
    packed = u32(b, 12)
    n, words = packed & 8191, packed >> 13
    short = n if fmt == 8 else u32(b, 16)
    start = 16 if fmt == 8 else 20
    size = short * 2 + (n - short) * 4
    base = start + words * 4
    require(
        n > 0 and short <= n and (size + 3) // 4 == words and base < len(b), "invalid slot counts"
    )
    require(not any(b[start + size : base]), "nonzero table padding")
    items = []
    for i in range(n):
        if i < short:
            units = struct.unpack_from("<H", b, start + 2 * i)[0]
            if units == 65535:
                continue
        else:
            hi, lo = struct.unpack_from("<HH", b, start + 2 * short + 4 * (i - short))
            if hi == 65535:
                require(lo == 0, "bad empty extended slot")
                continue
            require(hi & 0x8000, "missing extended slot marker")
            units = ((hi & 0x7FFF) << 16) | lo
        pos = base + units * 4
        require(
            pos + 4 <= len(b) and (not items or pos > items[-1][1]), "invalid slot offset %d" % i
        )
        items.append((i, pos))
    require(items and items[0][1] == base, "empty table or uncovered start")
    return n, base, items


def sublist(data):
    require(len(data) > 0, "empty list span")
    n = data[0]
    if not n:
        require(len(data) == 1, "unexpected empty-list size")
        return 0
    require(1 + 2 * n < len(data), "truncated sublist")
    offsets = struct.unpack_from("<%dH" % n, data, 1)
    require(
        offsets[0] == 1 + 2 * n
        and offsets[-1] < len(data)
        and all(a < b for a, b in zip(offsets, offsets[1:])),
        "invalid sublist offsets",
    )
    return n


def view_span(b, r):
    a = r.offset + 4
    require(a + 56 <= r.end, "short view record")
    words = struct.unpack_from("<14I", b, a)
    require(words[:7] == (0, 0, 2, 0, 9, 0, 56) and not any(words[10:]), "unknown view prefix")
    x, y, z = words[7:10]
    require(
        56 < x < y == z and 1 <= r.end - (a + z) <= 4 and not any(b[a + z : r.end]),
        "invalid view boundaries",
    )
    return dict(
        id=hexid(r.rid),
        slot=r.slot,
        offset=r.offset,
        bytes=r.end - r.offset,
        list_a_offset=a + 56,
        list_a_items=sublist(b[a + 56 : a + x]),
        list_b_offset=a + x,
        list_b_items=sublist(b[a + x : a + y]),
        end_exclusive=a + z,
    )


def image_spans(b, records):
    """Only validate descriptor ranges. A dimension pair is not proof of pixel format."""
    spans = []
    end = records[0].offset
    for r in records:
        require(r.offset == end and end + 20 <= len(b), "bad UXD descriptor range")
        tag, w, h = struct.unpack_from("<IHH", b, r.offset + 4)
        require(tag in (0xE0000000, 0xE8000000, 0x80000000), "unknown UXD descriptor")
        end = r.offset + (40 if tag == 0xE8000000 else 20)
        require(end <= len(b), "short UXD descriptor")
        size, delta = struct.unpack_from("<II", b, end - 8)
        start = r.offset + 4 + delta
        require(size and start + size <= len(b) and start % 4 == 0, "bad UXD data span")
        spans.append((start, size, w, h))
    require(spans[0][0] >= end, "UXD descriptor overlaps data")
    for (pos, length, _, _), stop in zip(spans, [s[0] for s in spans[1:]] + [len(b)]):
        require(0 <= stop - pos - length <= 3, "overlap or gap in UXD spans")
    return spans


def parse_uxc(b):
    fmt, ns = head(b, {b"uxc\x07", b"uxd\x07"})
    require(ns < 2048, "namespace out of range")
    slots, base, offsets = index_slots(b, fmt)
    records = []
    for (i, p), q in zip(offsets, [x[1] for x in offsets[1:]] + [len(b)]):
        rid = u32(b, p)
        require((rid & 0xFFFFFF) == (ns << 13) | i, "namespace/slot mismatch at %d" % p)
        text = None
        if rid >> 24 == 0x1E:
            z = b.find(b"\0", p + 4, q)
            require(
                z >= p + 4 and 1 <= q - z <= 4 and not any(b[z:q]), "bad text boundary at %d" % p
            )
            try:
                text = b[p + 4 : z].decode("utf-8", errors="strict")
            except UnicodeDecodeError as ex:
                raise ResourceError("invalid UTF-8 at %d" % (p + 4 + ex.start)) from ex
        records.append(Record(i, p, q, rid, text))
    tags = {r.rid >> 24 for r in records}
    views = []
    evidence = ""
    if b[:3] == b"uxd":
        require(tags == {0x1A}, "unknown UXD tags")
        spans = image_spans(b, records)
        group = "image"
        evidence = "描述表及分离数据区间通过检查，前一对数值为 %d × %d" % spans[0][2:]
    elif tags == {0x1E}:
        group = "text"
        evidence = "逐条 UTF-8 解码，ID 与槽位一致，尾部 1 至 4 个零字节"
    elif tags == {0x7E}:
        views = [view_span(b, r) for r in records]
        group = "view"
        evidence = "每条记录含 56 字节固定结构及两组可按偏移分段的子表"
    elif tags == {0x3A}:
        group = "color"
        evidence = "0x3A 记录，颜色语义待核对"
    elif tags in ({0x26}, {0x26, 0x36}):
        group = "style" if len(tags) == 1 else "font"
        evidence = (
            "0x26 记录"
            if len(tags) == 1
            else "0x26 和 0x36，含 FONT_ 名称" if b"FONT_" in b else "记录类型混合"
        )
    else:
        raise ResourceError("unknown record tags " + repr(sorted(tags)))
    stats = dict(
        ns=ns,
        signature=b[:4].hex(),
        field04=hexid(u32(b, 4)),
        format=fmt,
        tags=" ".join("0x%02X" % v for v in sorted(tags)),
        slots=slots,
        entries=len(records),
        holes=slots - len(records),
        data_offset=base,
        group=group,
        evidence=evidence,
    )
    return stats, records, views


def parse_area(b):
    """Optional UXAC table. Only read numeric joins, names and ranges, never box semantics."""
    require(len(b) >= 24 and b[:8] == b"UXAC\x01\0\0\0", "unsupported UXAC")
    n, nrows = struct.unpack_from("<II", b, 8)
    start = 24 + 16 * n
    strings = start + 24 * nrows
    require(0 < n <= 8192 and strings < len(b) <= LIMIT, "invalid UXAC counts")
    labels = {}
    cursor = start
    for i in range(n):
        key, ref, count, off = struct.unpack_from("<4I", b, 24 + 16 * i)
        require(
            key >> 24 == 2
            and key not in labels
            and start <= ref <= strings
            and strings <= off < len(b),
            "bad UXAC entry",
        )
        cursor += count * 24
        require(ref == cursor - count * 24 and cursor <= strings, "invalid UXAC row span")
        require(all(u32(b, a) == key for a in range(ref, cursor, 24)), "UXAC row key mismatch")
        z = b.find(b"\0", off, min(off + 512, len(b)))
        require(z > off and re.fullmatch(rb"[ -~]+", b[off:z]), "bad UXAC name")
        labels[key] = b[off:z].decode("ascii")
    require(cursor == strings, "uncovered UXAC rows")
    return labels, nrows


def text_stats(rows, stats):
    lens = [r.end - r.offset for r in rows]
    tails = Counter(r.end - r.offset - 4 - len(r.text.encode("utf-8")) for r in rows)
    return dict(
        slots=stats["slots"],
        holes=stats["holes"],
        records=len(rows),
        data_offset=stats["data_offset"],
        empty=sum(not r.text for r in rows),
        distinct_texts=len({r.text for r in rows}),
        multiline=sum("\n" in r.text for r in rows),
        record_bytes_min=min(lens),
        record_bytes_max=max(lens),
        trailing_zeros=dict(tails),
    )


def join_text(en, zh, labels):
    require(en and en.keys() == zh.keys(), "Chinese and English IDs do not match")
    rows = []
    for k in sorted(en):
        a, c = en[k], zh[k]
        key = 0x02000000 | (k & 0xFFFFFF)
        rows.append(
            dict(
                id=hexid(k),
                zh=c.text,
                en=a.text,
                state=(
                    "双语"
                    if c.text and a.text
                    else "中文空" if a.text else "英文空" if c.text else "均空"
                ),
                slot=c.slot,
                symbol=labels.get(key, ""),
                area_id=hexid(key) if key in labels else "",
                zh_offset=c.offset,
                zh_bytes=c.end - c.offset,
                zh_utf8=len(c.text.encode("utf-8")),
                en_offset=a.offset,
                en_bytes=a.end - a.offset,
                en_utf8=len(a.text.encode("utf-8")),
            )
        )
    return rows


def priority_rows(menu):
    result = []
    for term, english in TARGETS:
        hits = [r for r in menu if r["zh"] == term or r["en"] == english]
        if not hits:
            result.append(dict(requested=term, match="未命中", zh="", en="", id="", symbol=""))
        for row in hits:
            match = "中文精确" if row["zh"] == term else "英文精确，中文用词不同"
            result.append(
                dict(
                    requested=term,
                    match=match,
                    **{name: row[name] for name in ("zh", "en", "id", "symbol")}
                )
            )
    return result


def classify(name, group):
    if group == "text":
        return "语言文字", "已验证"
    if group == "image":
        return "图像候选", "合理推测"
    if group == "view":
        if name.startswith(("LayoutMaster", "master_")):
            return "公共布局候选", "合理推测"
        if name in ("viewSnapShotBoot.uxc", "viewRootPowerSw.uxc"):
            return "启动或电源视图候选", "合理推测"
        if "Menu" in name or name == "viewQuickNavi.uxc":
            return "菜单视图候选", "合理推测"
        return "视图或布局候选", "合理推测"
    return {"style": "样式候选", "color": "颜色候选", "font": "字体配置候选"}[group], "合理推测"


def analyze(app):
    app = Path(app).resolve(strict=True)
    require(app.is_dir(), "expected share/app")
    files = {p.name: p for p in app.iterdir() if p.suffix.lower() in (".uxc", ".uxb")}
    xdb = parse_xdb(read_input(app / "global.xdb", app))
    inventory, summary = xdb_inventory(xdb, files)
    expected = defaultdict(set)
    for row in inventory:
        if row["local_file"]:
            expected[row["local_file"]].add(row["ns"])
    errors = []
    resources = []
    layouts = []
    known_ids = set()
    view_words = {}
    languages = {}
    indexes = {}
    labels = {}
    meta = dict(
        profile="ILCE-7RM2 4.01 / uxa07 uxc07 uxd07",
        xdb=summary,
        offset_unit="bytes from beginning of file, zero based; ends exclusive",
        area=None,
        uxb=None,
        failures=errors,
    )

    def fail(name, why):
        errors.append(dict(file=name, error=str(why)))

    for name, path in sorted(files.items()):
        try:
            b = read_input(path, app)
            if path.suffix.lower() == ".uxb":
                fmt, ns = head(b, {b"uxb\x07"})
                blocks = array9(b, 8, len(b), ns)
                require(expected.get(name) == {ns}, "UXB namespace mismatch")
                meta["uxb"] = dict(name=name, blocks=len(blocks), ns=ns, scope="仅核对外层偏移")
                continue
            info, records, views = parse_uxc(b)
            require(expected.get(name) == {info["ns"]}, "missing or conflicting XDB entry")
            group = info["group"]
            known_ids.update(r.rid for r in records)
            category, level = classify(name, group)
            entry = dict(file=name, bytes=len(b), category=category, level=level, **info)
            if group == "view":
                # Look for unaligned, literal little-endian IDs only inside the
                # sublists, excluding each record's own header and alignment.
                words = Counter()
                markers = 0
                for view in views:
                    value = b[view["list_a_offset"] : view["end_exclusive"]]
                    words.update(
                        struct.unpack_from("<I", value, off)[0]
                        for off in range(len(value) - 3)
                        if value[off + 3] in (0x1A, 0x1E, 0x26, 0x36, 0x3A, 0x7E)
                    )
                    markers += sum(
                        value.count(sig) for sig in (b".uxc", b".uxb", b".xdb", b"logo.bin")
                    )
                view_words[name] = words
                entry["name_marker_hits"] = markers
            if group == "text":
                indexes[name] = {r.rid for r in records}
                if name in (EN, ZH):
                    languages[name] = {r.rid: r for r in records}
                entry.update(text_stats(records, info))
            for view in views:
                layouts.append(dict(file=name, **view))
            resources.append(entry)
        except (ValueError, OSError, struct.error) as ex:
            fail(name, ex)
    for row in resources:
        if row["group"] == "view":
            row["literal_id_hits"] = sum(
                n for k, n in view_words[row["file"]].items() if k in known_ids
            )
    meta["view_scan"] = dict(
        unique_known_ids=len(known_ids),
        literal_id_hits=sum(r.get("literal_id_hits", 0) for r in resources),
        name_marker_hits=sum(r.get("name_marker_hits", 0) for r in resources),
        scope="A/B 子表内已知小端四字节 ID 与 .uxc、.uxb、.xdb、logo.bin 字节串。未判断间接引用",
    )
    if (app / "area_check_data.dat").is_file():
        try:
            labels, count = parse_area(read_input(app / "area_check_data.dat", app))
            meta["area"] = dict(names=len(labels), linked_rows=count)
        except (ValueError, OSError, struct.error) as ex:
            fail("area_check_data.dat", ex)
    for name in (EN, ZH):
        if name not in languages and not any(x["file"] == name for x in errors):
            fail(name, "required language table unavailable")
    for name, keys in indexes.items():
        if EN in indexes and keys != indexes[EN]:
            fail(name, "language ID set differs from English")
    menu = []
    if EN in languages and ZH in languages and indexes[EN] == indexes[ZH]:
        menu = join_text(languages[EN], languages[ZH], labels)
    priority = priority_rows(menu)

    def grouped(field, weight):
        counts = Counter()
        for entry in resources:
            counts[entry[field]] += entry[weight] if weight else 1
        return dict(counts)

    nuxc = sum(p.suffix.lower() == ".uxc" for p in files.values())
    meta["uxc"] = dict(
        attempted=nuxc,
        parsed=len(resources),
        failed=nuxc - len(resources),
        records=sum(row["entries"] for row in resources),
        files_by_group=grouped("group", None),
        records_by_group=grouped("group", "entries"),
        formats=grouped("format", None),
        signatures=grouped("signature", None),
    )
    meta["languages"] = dict(
        files=len(indexes),
        same_ids_as_english=sum(keys == indexes.get(EN) for keys in indexes.values()),
        selected={x["file"]: x for x in resources if x["file"] in (EN, ZH)},
    )
    meta["menu"] = dict(
        ids=len(menu),
        states=dict(Counter(row["state"] for row in menu)),
        with_symbol=sum(bool(row["symbol"]) for row in menu),
        priority_requests=len(TARGETS),
        priority_hits=sum(bool(x["id"]) for x in priority),
    )
    meta["unknown"] = [
        "文件头 +4 的非零字段、格式号和高位标记的官方含义",
        "占位名称、缺少同名文件的原因及不同语言表的选择条件",
        "视图子表的控件语义、运行时资源引用与事件绑定",
        "图像数据的像素格式、编码及显示时序",
        "UXAC 附属行的具体用途，未命名文本和空文本的运行时处理",
        "菜单在具体机身、模式和语言下是否可见，其他机型是否兼容",
    ]
    return dict(
        summary=meta,
        xdb=inventory,
        resources=resources,
        views=layouts,
        menu=menu,
        priority=priority,
    )


# TSV is a display export, one physical line per record. JSON preserves originals.
def safe_cell(value):
    s = (
        str(value)
        .replace("\\", "\\\\")
        .replace("\r", "\\r")
        .replace("\n", "\\n")
        .replace("\t", "\\t")
    )
    if s.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + s
    return s


def tsv(rows):
    buf = StringIO()
    fields = list(dict.fromkeys(k for row in rows for k in row))
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    writer.writerow(fields)
    for row in rows:
        writer.writerow(safe_cell(row.get(k, "")) for k in fields)
    return "\ufeff" + buf.getvalue()


def json_data(data):
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def html_table(menu, priority):
    hit = {r["id"]: r["requested"] for r in priority if r["id"]}
    data = [
        [
            r["id"],
            r["zh"],
            r["en"],
            r["symbol"],
            r["zh_offset"],
            r["en_offset"],
            hit.get(r["id"], ""),
        ]
        for r in menu
    ]
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return HTML.replace("<!--rows-->", payload)


HTML = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>ILCE-7RM2 · 中英文资源对照</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f1f3f4;color:#20292e;font:15px/1.55 system-ui,"Microsoft YaHei",sans-serif}
header{background:#172228;color:white;border-top:4px solid #fc8348;padding:24px 0 20px}main,section{width:min(1210px,94%);margin:auto}
small,code,.meta{font:13px/1.6 Consolas,monospace}small{color:#ffad7a;letter-spacing:.06em}h1{font-size:clamp(22px,3vw,30px);margin:6px 0}
header p{color:#c0ced4;margin:0;font-size:14px}.bar,footer,.topics{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.bar{margin:22px 0 10px}
input,button,select{font:inherit;color:inherit;border:1px solid #bcc6ca;border-radius:5px;background:white;padding:8px 12px}
input{flex:1;min-width:190px}button,select{cursor:pointer}button:hover,button[aria-pressed=true]{background:#283941;color:white}
button:disabled{opacity:.45;cursor:default}.topics button{font-size:14px;padding:4px 10px}
#count{margin:14px 0 8px;font-size:14px;color:#415963}.box{background:white;border:1px solid #d6dddf;border-radius:6px;overflow:auto;max-height:64vh}
table{border-collapse:separate;border-spacing:0;table-layout:fixed;text-align:left;width:100%;min-width:780px}
th,td{padding:11px 14px;vertical-align:top;overflow-wrap:anywhere;border-bottom:1px solid #e6e9eb;white-space:pre-wrap}
th{position:sticky;top:0;background:#e5ebed;font-size:14px}th:first-child{width:145px}th:last-child{width:24%}
tr:hover{background:#fff6ed}code{color:#19536b}strong{color:#a53c09;font-size:13px;display:block}
.empty,.meta{color:#667980;font-size:12px}.meta{display:block;margin-top:5px}footer{justify-content:flex-end;margin:14px 0 24px}footer span{margin-right:auto}
@media(max-width:650px){input{flex-basis:100%}.box{max-height:58vh}th,td{padding:8px}table{min-width:665px}}
</style>
<header><section><small>ILCE-7RM2 &nbsp; / &nbsp; 4.01 &nbsp; / &nbsp; P1.1</small>
<h1>原生界面 · 中英文资源对照</h1>
<p>按同一文字 ID 配对，包含菜单、提示和帮助。空文本保留原位。偏移为各语言文件内的十进制记录起点。</p></section></header>
<main><div class="bar"><input id="query" type="search" aria-label="搜索" placeholder="搜索中文、英文、ID 或符号名">
<select id="filter" aria-label="选择范围"><option value="all">全部记录</option><option value="key">七个重点词</option>
<option value="empty">含空文本</option><option value="symbol">未匹配符号名</option></select>
<button id="reset">重置</button></div><div class="topics" id="topics"></div>
<div id="count" role="status"></div><div class="box" id="box"><table>
<thead><tr><th>文字 ID</th><th>简体中文</th><th>English</th><th>关联符号与偏移</th></tr></thead>
<tbody id="rows"></tbody></table></div><footer><span id="page"></span><button id="prev">上一页</button><button id="next">下一页</button></footer></main>
<script type="application/json" id="data"><!--rows--></script>
<script>
const $=id=>document.getElementById(id),all=JSON.parse($('data').textContent),size=60;
const order=['对焦标准','对焦设置','对焦区域','白平衡','创意风格','照片配置文件','版本'];
const text=(parent,tag,value,cls='')=>{const e=document.createElement(tag);e.textContent=value;e.className=cls;parent.append(e);return e};
let index=0,topic='',filtered=[];
function render(){
 const table=$('rows');table.replaceChildren();
 for(const [id,zh,en,sym,zoff,eoff,requested] of filtered.slice(index*size,(index+1)*size)){
   const tr=table.insertRow(),idcell=tr.insertCell();text(idcell,'code',id);
   if(requested)text(idcell,'strong',requested===zh?'重点词':'检索词 · '+requested);
   for(const value of [zh,en])text(tr.insertCell(),'span',value||'空文本',value?'':'empty');
   const detail=tr.insertCell();text(detail,'code',sym||'—');text(detail,'span','中 '+zoff+'   EN '+eoff,'meta');
 }
 $('count').textContent='匹配 '+filtered.length.toLocaleString('zh-CN')+' 条，共 '+all.length.toLocaleString('zh-CN')+' 条。重点词优先显示，同名记录按 ID 分列。';
 $('page').textContent=filtered.length?('第 '+(index+1)+' / '+Math.ceil(filtered.length/size)+' 页'):'没有匹配记录';
 $('prev').disabled=index===0;$('next').disabled=(index+1)*size>=filtered.length;$('box').scrollTop=0;
}
function search(){
 const q=$('query').value.trim().toLowerCase(),f=$('filter').value;
 filtered=all.filter(r=>(!topic||r[6]===topic)&&(f==='all'||(f==='key'&&r[6])||(f==='empty'&&(!r[1]||!r[2]))||(f==='symbol'&&!r[3]))&&
    (!q||[...r.slice(0,4),r[6]].some(v=>v.toLowerCase().includes(q))));
 filtered.sort((a,b)=>(a[6]?order.indexOf(a[6]):99)-(b[6]?order.indexOf(b[6]):99));
 for(const b of $('topics').children)b.setAttribute('aria-pressed',String(b.textContent===topic));
 index=0;render();
}
function choose(t){topic=t;$('query').value='';$('filter').value='all';search()}
for(const t of order)text($('topics'),'button',t).onclick=()=>choose(topic===t?'':t);
$('reset').onclick=()=>choose('');$('query').oninput=$('filter').onchange=()=>{topic='';search()};
$('prev').onclick=()=>{if(index>0){index--;render()}};$('next').onclick=()=>{if((index+1)*size<filtered.length){index++;render()}};
search();
</script></html>
"""


def write_outputs(data, folder, app):
    folder = Path(folder).resolve()
    app = Path(app).resolve()
    require(
        folder != app and app not in folder.parents and folder not in app.parents,
        "keep reports separate from the input directory",
    )
    files = {
        "summary.json": json_data(data["summary"]),
        "xdb.tsv": tsv(data["xdb"]),
        "resources.tsv": tsv(data["resources"]),
        "views.tsv": tsv(data["views"]),
        "menu-zh-en.tsv": tsv(data["menu"]),
        "menu-zh-en.json": json_data(data["menu"]),
        "priority.tsv": tsv(data["priority"]),
        "menu.html": html_table(data["menu"], data["priority"]),
    }
    folder.mkdir(exist_ok=True, parents=True)
    # Replace only generated products. No file in share/app is ever opened for writing.
    for name, text in files.items():
        dest = folder / name
        require(
            not dest.is_symlink() and (not dest.exists() or dest.is_file()), "invalid output path"
        )
        with tempfile.NamedTemporaryFile(
            dir=folder, mode="w", encoding="utf-8", newline="", delete=False
        ) as fp:
            fp.write(text)
        Path(fp.name).replace(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", type=Path, default=APP, help="local extracted share/app directory")
    parser.add_argument(
        "--out", type=Path, default=OUT, help="separate directory for generated reports"
    )
    args = parser.parse_args()
    try:
        data = analyze(args.app)
        write_outputs(data, args.out, args.app)
        meta = data["summary"]
        print(
            json.dumps(
                {k: meta[k] for k in ("uxc", "menu", "failures")}, ensure_ascii=False, indent=2
            )
        )
        return 1 if meta["failures"] else 0
    except (OSError, ValueError, struct.error) as ex:
        print("STOP", ex, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
