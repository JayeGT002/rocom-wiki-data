from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from openpyxl import Workbook, load_workbook

import s5_sync
import sync_wiki
from workbook_sync import KEY_SHEET, sync_workbook


class WikiTests(unittest.TestCase):
    def test_bad_responses_fail(self):
        title = "模块:Pets/EditableCatalog"
        for data in ({"error": {"code": "badrequest"}}, {}, {"query": {}},
                     {"query": {"pages": []}},
                     {"query": {"pages": [{"title": "别的标题"}]}},
                     {"query": {"pages": [{"title": title}]}},
                     {"query": {"pages": [{"title": title, "missing": True}]}}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                sync_wiki.validate_batch([title], data)

    def test_missing_content_fails(self):
        title = "模块:Pets/EditableCatalog"
        revision = {"revid": 1, "size": 7, "timestamp": "2026-12-21T00:00:00Z",
                    "slots": {"main": {}}}
        with self.assertRaises(ValueError):
            sync_wiki.validate_batch([title], {"query": {"pages": [
                {"title": title, "revisions": [revision]},
            ]}})

    def test_explicit_historical_missing_retained(self):
        title = "模块:Pets/SeasonConfig"
        data = {"query": {"pages": [{"title": title, "missing": True}]}}
        self.assertEqual(sync_wiki.validate_batch([title], data), {title: {"missing": True}})

    def test_pinned_transport_fallback_and_revision_mismatch(self):
        title = "模块:Pets/Test"
        info = {"query": {"pages": [{"title": title, "lastrevid": 42}]}}
        content = "return {}"
        version = {"revid": 42, "size": len(content), "timestamp": "2026-12-21T00:00:00Z",
                   "slots": {"main": {"content": content}}}
        response = {"query": {"pages": [{"title": title, "revisions": [version]}]}}
        with patch.object(sync_wiki.time, "sleep"), patch.object(
            sync_wiki, "api", side_effect=[RuntimeError("transport"), info, response]
        ):
            self.assertEqual(sync_wiki.fetch_batch([title])[title]["content"], content)
        version["revid"] = 43
        with patch.object(sync_wiki.time, "sleep"), patch.object(
            sync_wiki, "api", side_effect=[info, response]
        ), self.assertRaises(ValueError):
            sync_wiki.fetch_pinned([title])

    def test_later_api_error_does_not_write_first_batch(self):
        def page(title):
            body = "return {}"
            return {"title": title, "revisions": [{"revid": 1, "size": len(body),
                    "timestamp": "2026-12-21T00:00:00Z",
                    "slots": {"main": {"content": body}}}]}

        titles = [f"模块:Pets/Test{i}" for i in range(4)]
        with TemporaryDirectory() as work, patch.object(sync_wiki, "OUT_DIR", work), \
                patch.object(sync_wiki, "MODULE_TITLES", titles), \
                patch.object(sync_wiki.time, "sleep"), \
                patch.object(sys, "argv", ["sync_wiki.py", "--apply"]), \
                patch.object(sync_wiki, "api", side_effect=[
                    {"query": {"pages": [page(t) for t in titles[:3]]}}, {"error": {"code": "bad"}},
                ]):
            with self.assertRaises(ValueError):
                sync_wiki.main()
            self.assertEqual(list(Path(work).iterdir()), [])


class WorkbookTests(unittest.TestCase):
    def test_stable_id_retains_distinct_forms_and_updates_fields(self):
        with TemporaryDirectory() as work:
            path = Path(work) / "test.xlsx"
            book = Workbook()
            sheet = book.active
            sheet.title = "工作表1"
            sheet.append(["编号", "名称"] + [None] * 22 + ["布局"])
            sheet.append([493, "阿布", "阿布家族", "龙", 80, "=E2*75"])
            sheet.append([493, "超能阿布", "阿布家族", "龙", 80, 6000])
            sheet.append([999, "未匹配历史形态", None, None, 23, 1725])
            sheet["N2"] = "5:5"
            sheet["N2"].number_format = "@"
            book.save(path)
            pets = {"pet_000710": {"id": "pet_000710", "number": 493, "title": "阿布",
                                   "starlight": 42, "height": "0.6~0.8M", "weight": "4.3~6.2KG"},
                    "pet_000714": {"id": "pet_000714", "number": 493, "title": "超能阿布"}}
            sync_workbook(path, pets, {}, {}, {})
            pets["pet_000710"]["title"] = "阿布（改名）"
            sync_workbook(path, pets, {}, {"pet_000710": [493, "阿布（改名）"]}, {})
            book = load_workbook(path)
            sheet = book["工作表1"]
            self.assertEqual((sheet.max_row, sheet.max_column), (4, 25))
            self.assertEqual(sheet["B2"].value, "阿布（改名）")
            self.assertEqual(sheet["B3"].value, "超能阿布")
            self.assertEqual(sheet["E2"].value, 42)
            self.assertEqual(sheet["E3"].value, 80)
            self.assertEqual(sheet["E4"].value, 23)
            self.assertEqual(sheet["F2"].value, "=E2*75")
            self.assertEqual(sheet["N2"].value, "5:5")
            self.assertEqual(sheet["N2"].number_format, "@")
            self.assertEqual([sheet.cell(2, c).value for c in range(15, 19)], [0.8, 0.6, 6.2, 4.3])
            self.assertEqual(book[KEY_SHEET].sheet_state, "hidden")
            before = path.read_bytes()
            sync_workbook(path, pets, {}, {}, {})
            self.assertEqual(path.read_bytes(), before)

    def test_real_s5_wiki_priority_and_unknown_fields(self):
        rows, roster = s5_sync.build_rows()
        catalog = s5_sync.read_catalog()
        wiki = catalog["pet_000650"]
        self.assertEqual(rows["pet_000650"][4:6], [wiki["starlight"], wiki["starlight"] * 75])
        self.assertEqual(roster["pet_000650"]["review_gold"], wiki["starlight"] * 50)
        for pid in ("pet_000710", "pet_000714"):
            wiki = catalog[pid]
            height = s5_sync.parse_range(wiki["height"])
            weight = s5_sync.parse_range(wiki["weight"])
            self.assertEqual(rows[pid][14:18], [height[1], height[0], weight[1], weight[0]])
        for n in range(715, 724):
            pid = f"pet_{n:06d}"
            pet = roster[pid]
            self.assertEqual(pet.get("starlight"), catalog[pid].get("starlight"))
            self.assertEqual(pet.get("gender_ratio"), catalog[pid].get("gender_ratio"))



if __name__ == "__main__":
    unittest.main()
