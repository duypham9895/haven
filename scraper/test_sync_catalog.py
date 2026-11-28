# -*- coding: utf-8 -*-
"""Unit and integration tests for scraper/classify.py and scraper/sync_catalog.py."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

SCRAPER_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRAPER_DIR.parent
sys.path.insert(0, str(SCRAPER_DIR))

import classify
import sync_catalog

SCHEMA_SQL = "\n".join(
    p.read_text(encoding="utf-8")
    for p in sorted((REPO_ROOT / "app" / "migrations").glob("*.sql"))
)


def make_sample_html(
    *,
    post_id: str = "12345",
    name: str = "Bé Minh An",
    episode: str = "Tập 105",
    published_date: str = "18-10-2026",
    story: str = "Gia đình em hiện sống tại tỉnh Đồng Tháp, cha mất sớm do tai nạn giao thông, mẹ đi làm thuê nuôi ba con nhỏ ăn học hằng ngày.",
    account_block: str = "<p>Chủ tài khoản: Nguyễn Thị Lan (Mẹ)</p><p>Số tài khoản: 0987654321012 - Vietcombank</p>",
) -> str:
    padding = " Nội dung hoàn cảnh chi tiết được ghi nhận để đảm bảo đủ độ dài tối thiểu của bài viết trên trang chính thức." * 95
    return f"""<!doctype html>
<html>
<head><title>{name} – Mái ấm gia đình Việt</title></head>
<body class="postid-{post_id}">
  <main>
    <p>{episode}</p>
    <p>{published_date}</p>
    <p>{story}</p>
    {account_block}
    <p>{padding}</p>
    <section><h2>Xem các hoàn cảnh khác</h2><p>01-01-2022</p></section>
  </main>
</body>
</html>"""


class ClassifyTest(unittest.TestCase):
    def test_normalization_maps(self) -> None:
        self.assertEqual(classify.normalize_province("TP. Hồ Chí Minh"), "Hồ Chí Minh")
        self.assertEqual(classify.normalize_province("Đăk Nông"), "Đắk Nông")
        self.assertEqual(classify.normalize_province("Bà Rịa – Vũng Tàu"), "Bà Rịa - Vũng Tàu")
        self.assertIsNone(classify.normalize_province("   "))
        self.assertEqual(classify.normalize_group("Mo coi"), "Mồ côi")
        self.assertEqual(classify.normalize_group("Benh hiem ngheo"), "Bệnh hiểm nghèo")
        self.assertIsNone(classify.normalize_group(""))
        self.assertEqual(classify.normalize_parent_status("Mo coi ca cha lan me"), "Mồ côi cả cha lẫn mẹ")
        self.assertEqual(classify.normalize_parent_status("Cha mẹ ly hôn / bỏ đi"), "Cha mẹ ly hôn / bỏ đi")
        self.assertIsNone(classify.normalize_parent_status("Khong ro"))
        self.assertEqual(classify.normalize_need("Hoc phi"), ("Học phí", None))
        self.assertEqual(classify.normalize_need("Xe dap di hoc"), ("Học phí", "Xe đạp đi học"))
        self.assertEqual(classify.normalize_need("Tiền thuốc cho mẹ"), ("Viện phí", "Tiền thuốc cho mẹ"))
        scrubbed = classify.scrub_text("Cần viện phí, Tài khoản: 123456 ACB hoặc STK 0123456789012 Vietcombank")
        assert scrubbed is not None
        self.assertNotIn("0123456789012", scrubbed)
        self.assertNotIn("123456", scrubbed)
        self.assertNotIn("acb", scrubbed.lower())
        self.assertNotIn("vietcombank", scrubbed.lower())
        self.assertEqual(classify.scrub_text("Cần hỗ trợ 500.000 đồng viện phí."), "Cần hỗ trợ 500.000 đồng viện phí.")

    def test_rule_inference(self) -> None:
        story = "Em 12 tuổi, sống tại tỉnh Nghệ An, cha mất vì bệnh nặng, mẹ làm thuê lo học phí nuôi hai em nhỏ."
        self.assertEqual(classify.infer_province(story), "Nghệ An")
        self.assertEqual(classify.infer_group(story), "Mồ côi")
        self.assertEqual(classify.infer_age(story, "2026-10-01"), (12, None))
        self.assertEqual(classify.infer_parent_status(story), "Mồ côi cha")
        self.assertEqual(classify.infer_need(story), "Học phí")
        self.assertIsNotNone(classify.infer_summary(story))
        ambiguous = "Em ở tỉnh Đồng Tháp nhưng phải lên bệnh viện ở TP. Hồ Chí Minh điều trị."
        self.assertIsNone(classify.infer_province(ambiguous))


class SyncCatalogTest(unittest.TestCase):
    def test_parse_case_html_allowlist_and_privacy(self) -> None:
        raw_acct = "0987654321012"
        html_doc = make_sample_html()
        key = os.urandom(32)
        rec, acct_hmac = sync_catalog.parse_case_html(
            html_doc,
            "https://maiamgiadinhviet.vn/hoan-canh/be-minh-an/",
            "2026-10-18T10:00:00+07:00",
            "2026-11-28T02:40:00Z",
            key,
        )
        self.assertEqual(set(rec.keys()), sync_catalog.ALLOWED_CASE_KEYS)
        self.assertEqual(rec["id"], "12345")
        self.assertEqual(rec["name"], "Bé Minh An")
        self.assertEqual(rec["episode"], 105)
        self.assertEqual(rec["date"], "2026-10-18")
        self.assertEqual(rec["province"], "Đồng Tháp")
        self.assertEqual(rec["group_name"], "Mồ côi")
        self.assertEqual(rec["has_bank_info"], 1)
        self.assertEqual(rec["account_count"], 1)
        self.assertEqual(rec["review"], 0)
        self.assertIsNone(rec["review_reason"])
        self.assertIsNotNone(acct_hmac)
        serialized = json.dumps(rec, ensure_ascii=False)
        self.assertNotIn(raw_acct, serialized)
        self.assertNotIn("Nguyễn Thị Lan", serialized)
        self.assertNotIn("Vietcombank", serialized)

    def test_review_flags_and_duplicate_account_hmac(self) -> None:
        key = os.urandom(32)
        shared_acct = "11223344556677"
        h1 = make_sample_html(
            post_id="101",
            name="Bé A",
            episode="Tập 10",
            account_block=f"<p>Chủ tài khoản: Trần Văn A</p><p>STK: {shared_acct} - BIDV</p>",
        )
        h2 = make_sample_html(
            post_id="102",
            name="Bé B",
            episode="Tập 11",
            account_block=f"<p>Chủ tài khoản: Trần Văn A</p><p>STK: {shared_acct} - BIDV</p>",
        )
        h_no_acct = make_sample_html(post_id="103", name="Bé C", account_block="<p>Chưa có tài khoản.</p>")

        r1, m1 = sync_catalog.parse_case_html(h1, "https://maiamgiadinhviet.vn/hoancanh/be-a", "", "2026-11-28T02:40:00Z", key)
        r2, m2 = sync_catalog.parse_case_html(h2, "https://maiamgiadinhviet.vn/hoancanh/be-b", "", "2026-11-28T02:40:00Z", key)
        r3, m3 = sync_catalog.parse_case_html(h_no_acct, "https://maiamgiadinhviet.vn/hoancanh/be-c", "", "2026-11-28T02:40:00Z", key)

        self.assertEqual(m1, m2)
        self.assertIsNone(m3)
        self.assertEqual(r3["review"], 1)
        self.assertEqual(r3["has_bank_info"], 0)
        self.assertEqual(r3["review_reason"], "no_account")
        self.assertEqual(r1["review"], 0)
        self.assertEqual(r2["review"], 0)

        index_xml = """<sitemapindex>
          <sitemap><loc>https://maiamgiadinhviet.vn/hoancanh-sitemap1.xml</loc></sitemap>
        </sitemapindex>"""
        sm1 = """<urlset>
          <url><loc>https://maiamgiadinhviet.vn/hoancanh/be-a/</loc></url>
          <url><loc>https://maiamgiadinhviet.vn/hoancanh/be-b/</loc></url>
        </urlset>"""
        pages = {
            sync_catalog.SITEMAP_INDEX: index_xml,
            "https://maiamgiadinhviet.vn/hoancanh-sitemap1.xml": sm1,
            "https://maiamgiadinhviet.vn/hoancanh/be-a/": h1,
            "https://maiamgiadinhviet.vn/hoancanh/be-b/": h2,
        }
        crawled, _, _ = sync_catalog.crawl_live_records(prev_active=0, bootstrap=True, fetcher=lambda u: (u, pages[u]))
        by_id = {c["id"]: c for c in crawled}
        self.assertEqual(by_id["101"]["review"], 1)
        self.assertEqual(by_id["101"]["review_reason"], "trung_stk")
        self.assertEqual(by_id["101"]["shared_case_note"], "Bé B (tập 11)")
        self.assertNotIn(shared_acct, json.dumps(crawled, ensure_ascii=False))

    def test_dynamic_sitemap_discovery_and_floor_abort(self) -> None:
        index_xml = """<sitemapindex>
          <sitemap><loc>https://maiamgiadinhviet.vn/hoancanh-sitemap1.xml</loc></sitemap>
          <sitemap><loc>https://maiamgiadinhviet.vn/hoancanh-sitemap5.xml</loc></sitemap>
          <sitemap><loc>https://maiamgiadinhviet.vn/post-sitemap.xml</loc></sitemap>
        </sitemapindex>"""
        sm1 = """<urlset>
          <url><loc>https://maiamgiadinhviet.vn/hoancanh/be-a/</loc><lastmod>2026-11-01</lastmod></url>
          <url><loc>https://maiamgiadinhviet.vn/hoancanh/be-b__trashed/</loc></url>
        </urlset>"""
        sm5 = """<urlset>
          <url><loc>https://maiamgiadinhviet.vn/hoan-canh/be-c/</loc><lastmod>2026-11-20</lastmod></url>
        </urlset>"""
        pages = {
            sync_catalog.SITEMAP_INDEX: index_xml,
            "https://maiamgiadinhviet.vn/hoancanh-sitemap1.xml": sm1,
            "https://maiamgiadinhviet.vn/hoancanh-sitemap5.xml": sm5,
        }

        urls, lastmod = sync_catalog.load_sitemap_urls(fetcher=lambda u: (u, pages[u]))
        self.assertEqual(urls, [
            "https://maiamgiadinhviet.vn/hoan-canh/be-c/",
            "https://maiamgiadinhviet.vn/hoancanh/be-a/",
        ])
        self.assertEqual(lastmod["https://maiamgiadinhviet.vn/hoan-canh/be-c/"], "2026-11-20")

        with self.assertRaises(SystemExit):
            sync_catalog.crawl_live_records(prev_active=100, bootstrap=False, fetcher=lambda u: (u, pages[u]))

    def test_sqlite_seed_preserve_and_vanish_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            db_path = tmp_path / "test.sqlite"
            conn = sqlite3.connect(db_path)
            conn.executescript(SCHEMA_SQL)
            conn.close()

            state_file = tmp_path / "state.json"
            state_file.write_text(json.dumps({
                "last_success_utc": "2026-11-27T02:43:12+00:00",
                "entries": {
                    "101": {
                        "slug": "be-a",
                        "name": "Bé A",
                        "episode_no": "12",
                        "published_date": "10-10-2025",
                        "status": "active",
                        "url": "https://maiamgiadinhviet.vn/hoancanh/be-a/",
                        "last_fetched_ok": "2026-11-27T02:43:12+00:00",
                        "accounts": [["999988887777", "Holder", "BIDV"]],
                        "render": {
                            "tuoi": "13",
                            "tinh_thanh": "TP. Hồ Chí Minh",
                            "dia_chi": "quận Bình Thạnh",
                            "nhom_hoan_canh": "Mo coi",
                            "tinh_trang_cha_me": "Mo coi cha",
                            "benh_tat": "Mẹ bệnh tim",
                            "nhu_cau": "Hoc phi",
                            "tom_tat": "Tóm tắt chuẩn từ seed.",
                            "muc_do": "5",
                            "has_bank_info": "Y",
                            "needs_review": "",
                        },
                    },
                    "102": {
                        "slug": "be-b",
                        "name": "Bé B",
                        "episode_no": "13",
                        "published_date": "11-10-2025",
                        "status": "active",
                        "url": "https://maiamgiadinhviet.vn/hoancanh/be-b/",
                        "last_fetched_ok": "2026-11-27T02:43:12+00:00",
                        "render": {
                            "tinh_thanh": "",
                            "nhom_hoan_canh": "",
                            "has_bank_info": "N",
                            "needs_review": "no_account",
                        },
                    },
                },
            }), encoding="utf-8")

            records, as_of = sync_catalog.records_from_state(state_file)
            self.assertNotIn("999988887777", json.dumps(records))
            client = sync_catalog.SqliteClient(db_path)
            try:
                summary = sync_catalog.sync_records(client, records, as_of, mark_missing_vanished=False)
                self.assertEqual(summary["active"], 2)

                # Daily crawl returns only 101 with rule-inferred Đồng Tháp & rule summary; seed must win.
                crawled = [{
                    "id": "101",
                    "slug": "be-a",
                    "name": "Bé A",
                    "episode": 12,
                    "date": "2025-10-10",
                    "province": "Đồng Tháp",
                    "province_source": "rule",
                    "group_name": "Bệnh hiểm nghèo",
                    "group_source": "rule",
                    "age": 10,
                    "birth_year": None,
                    "address": None,
                    "parent_status": "Mồ côi mẹ",
                    "illness": None,
                    "need": "Viện phí",
                    "need_detail": None,
                    "summary": "Tóm tắt rule không được ghi đè.",
                    "priority": None,
                    "context_source": "rule",
                    "has_bank_info": 1,
                    "review_reason": None,
                    "shared_case_note": None,
                    "account_count": 1,
                    "status": "active",
                    "review": 0,
                    "url": "https://maiamgiadinhviet.vn/hoancanh/be-a/",
                    "verified": "2026-11-28T02:40:00Z",
                    "lastmod": None,
                }]
                summary2 = sync_catalog.sync_records(
                    client,
                    crawled,
                    "2026-11-28T02:40:00Z",
                    mark_missing_vanished=True,
                )
                self.assertEqual(summary2["active"], 1)
                self.assertEqual(summary2["vanished"], 1)

                row101 = client.conn.execute(
                    "SELECT province, province_source, group_name, summary, priority, need, parent_status, illness, context_source FROM cases WHERE id = '101'"
                ).fetchone()
                self.assertEqual(row101["province"], "Hồ Chí Minh")
                self.assertEqual(row101["province_source"], "seed")
                self.assertEqual(row101["group_name"], "Mồ côi")
                self.assertEqual(row101["summary"], "Tóm tắt chuẩn từ seed.")
                self.assertEqual(row101["priority"], 5)
                self.assertEqual(row101["need"], "Học phí")
                self.assertEqual(row101["parent_status"], "Mồ côi cha")
                self.assertEqual(row101["illness"], "Mẹ bệnh tim")
                self.assertEqual(row101["context_source"], "seed")

                row102 = client.conn.execute("SELECT status FROM cases WHERE id = '102'").fetchone()
                self.assertEqual(row102["status"], "vanished")

                # Transient fetch failure for an active case in sitemap must NOT mark it vanished
                client.conn.execute("UPDATE cases SET status = 'active' WHERE id = '102'")
                client.conn.commit()
                summary3 = sync_catalog.sync_records(
                    client,
                    crawled,
                    "2026-11-28T03:40:00Z",
                    mark_missing_vanished=True,
                    seen_failed_slugs=["be-b"],
                )
                self.assertEqual(summary3["active"], 2)
                self.assertEqual(summary3["vanished"], 0)
            finally:
                client.close()

    def test_d1_param_limits_and_failure_handling(self) -> None:
        stmt = sync_catalog.build_upsert_statement(
            {
                "id": "101",
                "slug": "be-a",
                "name": "Bé A",
                "episode": 12,
                "date": "2025-10-10",
                "province": None,
                "province_source": None,
                "group_name": None,
                "group_source": None,
                "status": "active",
                "review": 0,
                "url": None,
                "verified": "2026-11-28T02:40:00Z",
                "lastmod": None,
            },
            "run-1",
            "2026-11-28T02:40:00Z",
        )
        self.assertLessEqual(len(stmt["params"]), sync_catalog.D1_MAX_PARAMS)
        self.assertTrue(all(isinstance(x, str) for x in stmt["params"]))

        client = sync_catalog.D1RestClient("acc", "db", "tok")

        class FakeResp:
            def __init__(self, payload: dict[str, object]) -> None:
                self._raw = json.dumps(payload).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self) -> bytes:
                return self._raw

        # HTTP 200 with success: false must raise RuntimeError
        with patch("urllib.request.urlopen", return_value=FakeResp({"success": False, "errors": [{"message": "bad sql"}]})):
            with self.assertRaises(RuntimeError):
                client.execute_batch([stmt], tries=1)

        # Partial upsert failure must prevent vanish/sync_meta execution
        calls: list[str] = []

        def failing_batch(stmts):
            calls.append(stmts[0]["sql"])
            if len(calls) == 2:
                raise RuntimeError("batch 2 failed")

        rec_list = [
            {
                "id": str(i),
                "slug": f"s-{i}",
                "name": f"N {i}",
                "episode": i,
                "date": "2025-01-01",
                "province": None,
                "province_source": None,
                "group_name": None,
                "group_source": None,
                "status": "active",
                "review": 0,
                "url": None,
                "verified": "2026-11-28T02:40:00Z",
                "lastmod": None,
            }
            for i in range(sync_catalog.D1_BATCH_SIZE + 5)
        ]

        class FakeClient:
            def execute_batch(self, stmts):
                failing_batch(stmts)

            def active_count(self):
                return 0

            def vanished_count(self):
                return 0

        with self.assertRaises(RuntimeError):
            sync_catalog.sync_records(FakeClient(), rec_list, "2026-11-28T02:40:00Z", mark_missing_vanished=True)  # type: ignore[arg-type]
        self.assertEqual(len(calls), 2)
        self.assertTrue(all("UPDATE cases\nSET status = 'vanished'" not in s for s in calls))


if __name__ == "__main__":
    unittest.main()
