"""ILCE-7RM2 v4.01. Missing real resources fail this suite. No installer access."""

from collections import Counter
import csv
import json
from pathlib import Path
import re
import struct
import tempfile
import unittest

from tools import p11_resources as ux


def snapshot():
    return {
        p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in ux.APP.iterdir() if p.is_file()
    }


def change(data, offset, replacement):
    # Negative controls are local byte slices only. Never write a changed resource.
    return data[:offset] + replacement + data[offset + len(replacement) :]


class RealResources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (ux.APP / "global.xdb").is_file():
            raise FileNotFoundError("Set A7R2_APP to your local 4.01 share/app directory")
        cls.before = snapshot()
        cls.data = ux.analyze(ux.APP)
        cls.meta = cls.data["summary"]
        cls.en = (ux.APP / ux.EN).read_bytes()
        cls.zh = (ux.APP / ux.ZH).read_bytes()
        cls.xdb = (ux.APP / "global.xdb").read_bytes()
        cls.boot = (ux.APP / "viewSnapShotBoot.uxc").read_bytes()

    @classmethod
    def tearDownClass(cls):
        if cls.before != snapshot():
            raise AssertionError("Input file names, lengths or modification times changed")

    def test_corpus_no_failures(self):
        self.assertEqual(self.meta["failures"], [])
        res = self.meta["uxc"]
        self.assertEqual((res["attempted"], res["parsed"], res["failed"]), (209, 209, 0))
        self.assertEqual(res["records"], 184428)
        self.assertEqual(res["formats"], {8: 187, 15: 22})
        self.assertEqual(
            res["files_by_group"], dict(view=164, text=34, image=8, color=1, font=1, style=1)
        )
        self.assertEqual(sum(res["records_by_group"].values()), res["records"])
        self.assertEqual(self.meta["uxb"]["blocks"], 36)

    def test_xdb_covers_ascii_names_exactly(self):
        rows = self.data["xdb"]
        self.assertEqual(len(rows), 244)
        self.assertEqual(
            [r["name"] for r in rows],
            [s.decode("ascii") for s in re.findall(rb"[\x20-\x7e]{3,}", self.xdb[824:])],
        )
        for r in rows:
            at = r["name_offset"]
            self.assertEqual(self.xdb[at - 1], 0x80)
            self.assertEqual(self.xdb[at : self.xdb.index(b"\0", at)].decode("ascii"), r["name"])
        self.assertEqual(len({(r["ns"], r["bank"]) for r in rows}), 244)
        self.assertEqual({r["ns"] for r in rows}, set(range(202)))
        self.assertEqual(self.meta["xdb"]["duplicates"], {})
        self.assertEqual(self.meta["xdb"]["duplicate_file_basenames"], {})

    def test_resolution_and_missing_are_separate(self):
        s = self.meta["xdb"]
        self.assertEqual(s["by_extension"], {"uxc": 222, "uxb": 3})
        self.assertEqual(
            s["by_match"], dict(direct=202, app_prefix=8, not_in_app=15, placeholder=19)
        )
        self.assertEqual((s["distinct_local_files"], s["local_unindexed"]), (210, []))
        self.assertEqual(sum(n.endswith(".uxc") for n in s["missing"]), 13)
        self.assertIn("style.uxb", s["missing"])
        self.assertIn("../../../tmp/images/image_For_DSLR.uxc", s["missing"])

    def test_duplicate_audit_and_prefix_is_not_a_path(self):
        rows = ux.parse_xdb(self.xdb)
        item = next(r for r in rows if r["name"] == "viewGlobalMenu.uxc")
        duplicate = dict(item, name="../" + item["name"])
        checked, s = ux.xdb_inventory([item, item, duplicate], {item["name"]})
        self.assertEqual(s["duplicates"], {item["name"]: 2})
        self.assertEqual(s["duplicate_file_basenames"], {item["name"]: 3})
        self.assertEqual(checked[-1]["match"], "not_in_app")

    def test_every_bilingual_record_against_original_bytes(self):
        # Independently read compact slot indices and all text bytes in both files.
        menu = self.data["menu"]
        self.assertEqual(len({r["id"] for r in menu}), 5084)
        for tag, b in (("zh", self.zh), ("en", self.en)):
            self.assertEqual(b[:4], b"uxc\x07")
            indices = struct.unpack_from("<6760H", b, 16)
            self.assertEqual(indices.count(65535), 1676)
            end = 13536
            for row in menu:
                i = row["slot"]
                start = row[tag + "_offset"]
                self.assertEqual(start, end)
                self.assertEqual(start, 13536 + 4 * indices[i])
                self.assertEqual(b[start : start + 4], int(row["id"], 16).to_bytes(4, "little"))
                self.assertEqual(int(row["id"], 16), 0x1E04E000 + i)
                text = row[tag].encode("utf8")
                self.assertEqual(len(text), row[tag + "_utf8"])
                end = start + row[tag + "_bytes"]
                self.assertEqual(b[start + 4 : end], text + bytes(4 - len(text) % 4))
            self.assertEqual(end, len(b))

    def test_languages_and_empty_records(self):
        self.assertEqual(self.meta["languages"]["files"], 34)
        self.assertEqual(self.meta["languages"]["same_ids_as_english"], 34)
        self.assertEqual(self.meta["uxc"]["records_by_group"]["text"], 172856)
        self.assertEqual(self.meta["menu"]["states"], {"双语": 5029, "中文空": 50, "均空": 5})
        self.assertEqual(self.meta["languages"]["selected"][ux.ZH]["empty"], 55)
        self.assertEqual(self.meta["languages"]["selected"][ux.EN]["empty"], 5)
        self.assertEqual(self.data["menu"][0]["id"], "0x1E04E000")
        self.assertEqual(self.data["menu"][0]["en"], "")
        self.assertTrue(any(r["en"].startswith("\ue08c") for r in self.data["menu"]))
        self.assertTrue(any("\n" in r["zh"] for r in self.data["menu"]))

    def test_exact_priority_pairs_no_normalization(self):
        expected = {
            ("对焦标准", "Focus Standard"): {0x1E04FA41},
            ("对焦设置", "Focus Settings"): {0x1E04EAE2},
            ("对焦区域", "Focus Area"): {0x1E04E006, 0x1E04E555},
            ("白平衡模式", "White Balance"): {0x1E04E130, 0x1E04E560, 0x1E04E78D},
            ("创意风格", "Creative Style"): {0x1E04E145},
            ("图片配置文件", "Picture Profile"): {0x1E04F6D9},
            ("版本", "Version"): {0x1E04E199},
        }
        hits = self.data["priority"]
        self.assertEqual(len(hits), 10)
        for pair, ids in expected.items():
            self.assertEqual({int(r["id"], 16) for r in hits if (r["zh"], r["en"]) == pair}, ids)
        self.assertFalse(any(r["zh"] in ("白平衡", "照片配置文件") for r in self.data["menu"]))

    def test_bilingual_join_refuses_different_id_sets(self):
        en = {r.rid: r for r in ux.parse_uxc(self.en)[1]}
        zh = {r.rid: r for r in ux.parse_uxc(self.zh)[1]}
        zh.pop(0x1E04FA41)
        with self.assertRaises(ux.ResourceError):
            ux.join_text(en, zh, {})

    def test_extended_offsets_into_original_japanese_file(self):
        b = (ux.APP / "string_japanese.uxc").read_bytes()
        info, rows, _ = ux.parse_uxc(b)
        self.assertEqual((info["format"], info["entries"]), (15, 5084))
        self.assertEqual(next(r.offset for r in rows if r.rid == 0x1E04FA41), 0x50EC4)
        with self.assertRaises(ux.ResourceError):
            ux.parse_uxc(change(b, 20 + 3387 * 2, b"\0\0"))

    def test_area_table_join(self):
        self.assertEqual(self.meta["area"], dict(names=5078, linked_rows=9253))
        rows = {r["id"]: r for r in self.data["menu"]}
        self.assertEqual(rows["0x1E04FA41"]["symbol"], "STRID_FUNC_FOCUS_STANDARD")
        self.assertEqual(rows["0x1E04F5EC"]["symbol"], "STRID_FUNC_BOOT_LOGO")
        self.assertEqual(sum(not r["symbol"] for r in rows.values()), 6)
        area = (ux.APP / "area_check_data.dat").read_bytes()
        with self.assertRaises(ux.ResourceError):
            ux.parse_area(area[:1024])

    def test_boot_and_menu_sublists(self):
        rows = self.data["views"]
        self.assertEqual(len(rows), 1316)
        count = Counter(r["file"] for r in rows)
        for stem, n in (
            ("viewSnapShotBoot", 1),
            ("viewRootPowerSw", 7),
            ("viewGlobalMenu", 4),
            ("viewSettingMenu", 8),
            ("viewFnMenu", 11),
            ("LayoutMaster_Menu", 15),
        ):
            self.assertEqual(count[stem + ".uxc"], n)
        r = next(r for r in rows if r["file"] == "viewSnapShotBoot.uxc")
        self.assertEqual(
            (r["id"], r["bytes"], r["list_a_items"], r["list_b_items"]), ("0x7E0D8000", 112, 1, 0)
        )
        self.assertEqual(self.meta["view_scan"]["unique_known_ids"], 16656)
        self.assertEqual(self.meta["view_scan"]["literal_id_hits"], 0)
        for damaged in [
            self.boot[:-4],
            change(self.boot, 81, b"\x00"),
            change(self.boot, 52, b"\xff"),
        ]:
            with self.assertRaises(ux.ResourceError):
                ux.parse_uxc(damaged)

    def test_image_descriptor_bounds(self):
        b = (ux.APP / "image_Fn_Menu_43.uxc").read_bytes()
        info, rows, _ = ux.parse_uxc(b)
        self.assertEqual((info["group"], info["entries"]), ("image", 37))
        self.assertEqual(ux.image_spans(b, rows)[0], (832, 2258, 82, 70))
        self.assertEqual(self.meta["uxc"]["records_by_group"]["image"], 10130)
        with self.assertRaises(ux.ResourceError):
            ux.parse_uxc(b[:-4])

    def test_bad_header_offset_id_utf8_padding(self):
        for bad in [
            b"",
            self.en[:16],
            change(self.en, 3, b"\x08"),
            change(self.en, 8, b"\x07"),
            change(self.en, 18, b"\0\0"),
            change(self.en, 13536, b"\x01"),
            change(self.en, 13548, b"\xff"),
            change(self.en, 13543, b"\x01"),
            self.en[:-4],
            self.xdb,
        ]:
            with self.subTest(length=len(bad)):
                with self.assertRaises(ux.ResourceError):
                    ux.parse_uxc(bad)
        for bad in [
            self.xdb[:12],
            self.xdb[:-4],
            change(self.xdb, 20, b"\0\0\0\0"),
            change(self.xdb, 836, b"\x81"),
            self.boot,
        ]:
            with self.assertRaises(ux.ResourceError):
                ux.parse_xdb(bad)

    def test_safe_reporting_and_lossless_roundtrip(self):
        with self.assertRaises(ux.ResourceError):
            ux.write_outputs(self.data, ux.APP, ux.APP)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            ux.write_outputs(self.data, out, ux.APP)
            rows = json.loads((out / "menu-zh-en.json").read_text("utf8"))
            self.assertEqual(rows, self.data["menu"])
            html = (out / "menu.html").read_text("utf8")
            block = html.split('id="data">', 1)[1].split("</script>", 1)[0]
            self.assertEqual(
                [x[:3] for x in json.loads(block)], [[r["id"], r["zh"], r["en"]] for r in rows]
            )
            with (out / "menu-zh-en.tsv").open(encoding="utf-8-sig", newline="") as fp:
                exported = list(csv.DictReader(fp, delimiter="\t"))
            self.assertEqual(len(exported), 5084)
            self.assertEqual([x["id"] for x in exported], [r["id"] for r in rows])
            for x, r in zip(exported, rows):
                for lang in ("zh", "en"):
                    self.assertEqual(x[lang], ux.safe_cell(r[lang]))
                    self.assertFalse(x[lang].lstrip().startswith(("=", "+", "-", "@")))


if __name__ == "__main__":
    unittest.main()
