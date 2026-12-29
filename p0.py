"""A7R II 4.01. Read-only, offline inventory. Python 3.8+, standard library."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
import xml.etree.ElementTree as ET

EXE = "Update_ILCE7RM2V401.exe"
SIZE = 274158784
DIGEST = "257690fc2a8e3cc81cc0bfb257de89de3c4cd30c846526fba20c8ebfe2210cb8"
DAT = "FirmwareData_ILCE7RM2V401.dat"
TERMS = {
    "en": ("Focus Standard", "Focus Settings"),
    "zh-Hans": ("对焦标准", "对焦设置"),
}
ENCODINGS = ("utf-8", "utf-16-le", "utf-16-be")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read_exact(fp, n):
    data = fp.read(n)
    check(len(data) == n, "Unexpected end of file")
    return data


def numbers(fp, fmt):
    return struct.unpack(fmt, read_exact(fp, struct.calcsize(fmt)))


def digest(fp, size):
    h = hashlib.sha256()
    while size:
        b = read_exact(fp, min(size, 1024 * 1024))
        h.update(b)
        size -= len(b)
    return h.hexdigest()


def read_catalog(fp):
    # This layout is only applied to the exact known sample after a hash match.
    fp.seek(60)
    pe, = numbers(fp, "<I")
    fp.seek(pe)
    check(read_exact(fp, 4) == b"PE\0\0", "Missing PE header")
    _, count, _, _, _, optional_size, _ = numbers(fp, "<HHIIIHH")
    fp.seek(optional_size, 1)
    sections = [numbers(fp, "<8sIIII16x") for _ in range(count)]
    fp.seek(max(s[3] + s[4] for s in sections))
    groups = numbers(fp, "<QQIII")[-1]
    rows = []
    for group in range(1, groups + 1):
        label_length, files = numbers(fp, "<II")
        read_exact(fp, label_length * 2)
        for _ in range(files):
            length, size = numbers(fp, "<II")
            name = read_exact(fp, length * 2).decode("utf-16-le")
            read_exact(fp, 8)
            rows.append(dict(group=group, name=name, bytes=size))
    return rows


def dat_inventory(fp, size):
    # Index only the top-level chunk directory. Do not inspect the FDAT payload.
    end = fp.tell() + size
    check(read_exact(fp, 8) == b"\x89UFU\r\n\x1a\n", "Unknown DAT header")
    chunks = []
    while fp.tell() < end:
        n, tag = numbers(fp, ">I4s")
        check(n <= end - fp.tell(), "Invalid chunk length")
        chunks.append(dict(tag=tag.decode("ascii"), bytes=n))
        fp.seek(n, 1)
    return chunks


def inventory(path):
    check(path.is_file(), "Provide a regular file")
    check(path.stat().st_size == SIZE, "Size mismatch. Expected 274158784 bytes.")
    with path.open("rb") as fp:
        sha = digest(fp, SIZE)
        check(sha == DIGEST, "Different sample. No catalog read. This alone does not imply tampering.")
        rows = read_catalog(fp)
        for row in rows:
            name, size = row["name"], row["bytes"]
            start = fp.tell()
            row["sha256"] = digest(fp, size)
            if name == DAT:
                fp.seek(start)
                row["chunks"] = dat_inventory(fp, size)
            elif name.lower().endswith(".xml"):
                fp.seek(start)
                root = ET.fromstring(read_exact(fp, size))
                row.update(xml_root=root.tag,
                           string_count=len(root.findall(".//STRING_TABLE/*")),
                           has_connect_prompt=root.find(".//IDS_ITEM_HARD_CONNECT") is not None)
            check(fp.tell() == start + size, "Entry size mismatch")
        check(digest_after_rewind(fp) == sha, "File changed during inspection")
    return {"model": "ILCE-7RM2", "version": "4.01", "reference_name": EXE,
            "bytes": SIZE, "sha256": sha, "digest_source": "locally measured on Sony download",
            "scope": "Windows installer entries and DAT outer chunks only",
            "groups": len({r["group"] for r in rows}), "entry_count": len(rows),
            "updater_xml_count": sum(r.get("xml_root") == "FIRMUP_RESOURCE" for r in rows),
            "entries": rows}


def digest_after_rewind(fp):
    fp.seek(0)
    return digest(fp, SIZE)


def labels(path):
    """Literal evidence only. No deductions about runtime bindings or menu IDs."""
    check(path.is_file() and path.suffix.lower() in (".uxc", ".xdb", ".xml"),
          "Provide a single local .uxc, .xdb or .xml resource")
    check(path.stat().st_size <= 128 * 1024**2, "Resource exceeds 128 MiB")
    data = path.read_bytes()
    updater = any("<FIRMUP_RESOURCE>".encode(enc) in data for enc in ENCODINGS)
    hits = []
    for lang, pair in TERMS.items():
        for enc in ENCODINGS:
            counts = [data.count(word.encode(enc)) for word in pair]
            if any(counts):
                hits.append(dict(language=lang, encoding=enc, counts=dict(zip(pair, counts)),
                                 both_seen=all(counts)))
    return {"name": path.name, "sha256": hashlib.sha256(data).hexdigest(),
            "updater_marker": updater, "matches": hits,
            "candidate_only": not updater and any(item["both_seen"] for item in hits),
            "runtime_binding": "unknown"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path, help="Sony Windows installer, or one resource with --labels")
    parser.add_argument("--labels", action="store_true", help="Count literal UI label pairs in a local text resource")
    args = parser.parse_args()
    try:
        if args.labels and not args.file:
            parser.error("--labels requires a file")
        result = labels(args.file) if args.labels else inventory(args.file or Path(__file__).with_name(EXE))
    except (OSError, ValueError, struct.error, ET.ParseError) as exc:
        print("STOP:", exc, file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
