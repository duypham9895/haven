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
import enrich_cloud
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

        # Coarsened address, kinship relation, both parents alive, illness, multi-paragraph story points
        self.assertEqual(
            classify.coarsen_address("Số 12, Thôn Thượng Phong, Xã Cao Phong, Tỉnh Phú Thọ"),
            "Xã Cao Phong, Phú Thọ",
        )
        self.assertEqual(classify.coarsen_address("123 Lê Lợi, Phường 1"), "Phường 1")
        self.assertEqual(
            classify.coarsen_address("Số 5, Xã Long Điền, Tỉnh Bà Rịa - Vũng Tàu"),
            "Xã Long Điền, Bà Rịa - Vũng Tàu",
        )
        self.assertIsNone(classify.coarsen_address("Số nhà 5, Xóm 2"))
        self.assertEqual(classify.normalize_holder_relation("(Bà nội)"), "Bà nội")
        self.assertEqual(classify.normalize_holder_relation("Ông"), "Ông")
        self.assertEqual(classify.normalize_holder_relation("Dượng"), "Dượng")
        self.assertEqual(classify.normalize_holder_relation("Mẹ ruột của em"), "Mẹ")
        self.assertIsNone(classify.normalize_holder_relation("Nguyễn Văn A"))

        both_parents_story = (
            "Em Bùi Thị Linh Đan sinh năm 2014 sống cùng bố 38 tuổi dị tật cánh tay và mẹ 37 tuổi đi làm thuê xa nhà tại xã Cao Phong, tỉnh Phú Thọ. "
            "Bà nội có khối bướu lớn trên mặt, bản thân em bị thoát vị bẹn chưa có tiền phẫu thuật. "
            "Nhà không có nhà tắm, em ước mơ sau này trở thành bác sĩ."
        )
        self.assertEqual(classify.infer_parent_status(both_parents_story), "Còn cả cha mẹ")
        self.assertEqual(classify.infer_coarsened_address(both_parents_story), "Xã Cao Phong, Phú Thọ")
        illness = classify.infer_illness(both_parents_story) or ""
        self.assertIn("Khối u / bướu", illness)
        self.assertIn("Thoát vị bẹn", illness)
        self.assertNotIn("U não", illness)
        pts = classify.infer_story_points(
            both_parents_story,
            exclude_text="Em Bùi Thị Linh Đan sinh năm 2014 sống cùng bố 38 tuổi dị tật cánh tay và mẹ 37 tuổi đi làm thuê xa nhà tại xã Cao Phong, tỉnh Phú Thọ.",
        )
        self.assertGreaterEqual(len(pts), 2)
        self.assertNotIn("làm thuê xa nhà tại xã Cao Phong", pts[0])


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

    def test_media_extraction_detail_upsert_and_mocked_gemini_enricher(self) -> None:
        html_doc = (
            '<!doctype html><html><head>'
            '<title>Em Đan – Mái ấm gia đình Việt</title>'
            '<meta property="og:image" content="https://maiamgiadinhviet.vn/wp-content/uploads/2026/11/linh-dan-1200x800.jpg">'
            '</head><body class="postid-14667"><main>'
            '<p>Tập 214</p><p>27-11-2026</p>'
            '<figcaption>MC Lâm Vỹ Dạ và khách mời đồng hành cùng gia đình em.</figcaption>'
            '<iframe src="https://www.youtube.com/embed/HM0Xid50D38"></iframe>'
            '<a href="https://maiamgiadinhviet.vn/tap/tap-214/">Xem tập</a>'
            '<p>Em 12 tuổi sống cùng bố 38 tuổi dị tật và mẹ 37 tuổi làm thuê xa nhà. Em bị thoát vị bẹn nhưng chưa có tiền mổ, ước mơ làm bác sĩ.</p>'
            '<p>Chủ tài khoản: Bùi Văn Quyền (Cha)</p><p>STK: 0123456789012 - Agribank</p>'
            '<p>' + ('Dữ kiện bổ sung đầy đủ cho bài viết. ' * 95) + '</p>'
            '</main></body></html>'
        )
        key = os.urandom(32)
        rec, detail, _, scrubbed_story = sync_catalog.parse_case_html_full(
            html_doc,
            "https://maiamgiadinhviet.vn/hoan-canh/bui-thi-linh-dan/",
            "",
            "2026-11-28T09:00:00Z",
            key,
        )
        self.assertEqual(rec["parent_status"], "Còn cả cha mẹ")
        self.assertEqual(detail["holder_relation"], "Cha")
        self.assertEqual(detail["youtube_id"], "HM0Xid50D38")
        self.assertEqual(detail["image_url"], "https://maiamgiadinhviet.vn/wp-content/uploads/2026/11/linh-dan-1200x800.jpg")
        self.assertIn("Lâm Vỹ Dạ", str(detail["episode_cast"]))
        self.assertTrue(str(detail["episode_cast"]).endswith("."))
        self.assertFalse(str(detail["episode_cast"]).endswith("…"))
        cast_trim = sync_catalog.extract_html_media_and_cast(
            "<p>Tập 214 – Mái ấm gia đình Việt với sự dẫn dắt của MC Lâm Vỹ Dạ, MC Thanh Thanh Huyền và Đức Anh đã cùng nhau vượt qua các thử thách để giúp đỡ 3 hoàn cảnh là em Đan.</p>"
        )
        self.assertEqual(
            cast_trim["episode_cast"],
            "Tập 214 – Mái ấm gia đình Việt với sự dẫn dắt của MC Lâm Vỹ Dạ, MC Thanh Thanh Huyền và Đức Anh.",
        )
        self.assertEqual(detail["episode_url"], "https://maiamgiadinhviet.vn/tap/tap-214/")
        self.assertGreaterEqual(len(detail["story_points"]), 2)  # type: ignore[arg-type]
        self.assertNotIn("0123456789012", scrubbed_story)

        # Reject banner fallback image
        banner = sync_catalog.extract_html_media_and_cast(
            '<meta property="og:image" content="https://maiamgiadinhviet.vn/wp-content/uploads/TRUY-CAP-HOA-SEN-HOME.png">'
        )
        self.assertIsNone(banner["image_url"])

        # Validate SQLite case_details roundtrip & AI preservation over subsequent rule runs
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "detail.sqlite"
            conn = sqlite3.connect(db_path)
            conn.executescript(SCHEMA_SQL)
            conn.close()
            client = sync_catalog.SqliteClient(db_path)
            try:
                fake_ai_calls = 0

                def mock_llm(_prompt: str, _schema: dict[str, object]) -> str:
                    nonlocal fake_ai_calls
                    fake_ai_calls += 1
                    return json.dumps({
                        "age": 12,
                        "birth_year": 2014,
                        "coarsened_address": "Thôn Tân Lập, Xã Cao Phong, Tỉnh Phú Thọ",
                        "parent_status": "Còn cả cha mẹ",
                        "illness": "Thoát vị bẹn; bố dị tật",
                        "need": "Viện phí",
                        "need_detail": "Phẫu thuật thoát vị bẹn",
                        "summary": "Em Đan 12 tuổi sống trong gia đình khó khăn ở Phú Thọ. STK 999988887777.",
                        "story_points": [
                            "Học sinh lớp 7 sống cùng cha dị tật và mẹ làm thuê xa nhà.",
                            "Bị thoát vị bẹn chưa đủ tiền mổ; ước mơ trở thành bác sĩ.",
                        ],
                        "priority": 5,
                        "priority_reason": "Bệnh lý cần phẫu thuật sớm trong hoàn cảnh đa tầng khó khăn.",
                        "holder_relation": "Cha",
                    }, ensure_ascii=False)

                enricher = enrich_cloud.GeminiEnricher(client_fn=mock_llm, min_interval_sec=0.0)
                details_map = {str(rec["id"]): (detail, scrubbed_story)}
                cnt1 = sync_catalog.apply_ai_enrichment(client, [rec], details_map, enricher=enricher)
                self.assertEqual(cnt1, 1)
                self.assertEqual(fake_ai_calls, 1)
                self.assertEqual(rec["address"], "Xã Cao Phong, Phú Thọ")
                self.assertNotIn("999988887777", str(rec["summary"]))
                self.assertEqual(detail["detail_source"], "ai")

                detail_stmt = sync_catalog.build_detail_upsert_statement(detail, "run-1", "2026-11-28T09:00:00Z")
                self.assertEqual(len(detail_stmt["params"]), 13)
                sync_catalog.sync_records(client, [rec], "2026-11-28T09:00:00Z", mark_missing_vanished=False, details=[detail])

                # Unchanged story_sha1 with detail_source='ai' should skip LLM on next run
                rec2, detail2, _, story2 = sync_catalog.parse_case_html_full(
                    html_doc,
                    "https://maiamgiadinhviet.vn/hoan-canh/bui-thi-linh-dan/",
                    "",
                    "2026-11-29T09:00:00Z",
                    key,
                )
                cnt2 = sync_catalog.apply_ai_enrichment(client, [rec2], {str(rec2["id"]): (detail2, story2)}, enricher=enricher)
                self.assertEqual(cnt2, 0)
                self.assertEqual(fake_ai_calls, 1)

                # Plain rule-only sync afterwards must NOT overwrite AI story_points_json or priority_reason
                sync_catalog.sync_records(client, [rec2], "2026-11-29T09:00:00Z", mark_missing_vanished=False, details=[detail2])
                row = client.conn.execute("SELECT priority_reason, detail_source FROM case_details WHERE case_id = ?", ("14667",)).fetchone()
                self.assertEqual(row["detail_source"], "ai")
                self.assertIn("phẫu thuật", row["priority_reason"])

                # When story_sha1 changes under rule-only sync, stale AI priority_reason must be cleared
                detail2["story_sha1"] = "changed-sha1"
                detail2["detail_source"] = "rule"
                sync_catalog.sync_records(client, [rec2], "2026-11-30T09:00:00Z", mark_missing_vanished=False, details=[detail2])
                row2 = client.conn.execute("SELECT priority_reason, detail_source FROM case_details WHERE case_id = ?", ("14667",)).fetchone()
                self.assertEqual(row2["detail_source"], "rule")
                self.assertIsNone(row2["priority_reason"])
            finally:
                client.close()

    def test_openai_fallback_when_gemini_limited_or_unavailable(self) -> None:
        # Strict OpenAI JSON schema requires all keys in required and no minItems/maxItems
        strict_schema = enrich_cloud._OPENAI_STRICT_SCHEMA
        self.assertEqual(set(strict_schema["required"]), set(strict_schema["properties"].keys()))
        self.assertIs(strict_schema["additionalProperties"], False)
        self.assertNotIn("minItems", strict_schema["properties"]["story_points"])
        self.assertNotIn("maxItems", strict_schema["properties"]["story_points"])

        sample_kwargs = {
            "name": "Bé Test",
            "episode": 215,
            "published_date": "2026-11-29",
            "story": "Em Test 11 tuổi sống tại xã Cao Phong, tỉnh Phú Thọ, gia đình rất khó khăn.",
        }
        valid_openai_json = json.dumps({
            "age": 11,
            "birth_year": 2015,
            "coarsened_address": "Thôn Tân Lập, Xã Cao Phong, Tỉnh Phú Thọ",
            "parent_status": "Còn cả cha mẹ",
            "illness": "",
            "need": "Học phí",
            "need_detail": "",
            "summary": "Em Test 11 tuổi cần hỗ trợ học phí tại Phú Thọ. STK 1122334455 Vietcombank.",
            "story_points": [
                "Gia đình thu nhập bấp bênh tại xã Cao Phong.",
                "Em cần học phí để tiếp tục đến trường.",
            ],
            "priority": 4,
            "priority_reason": "Nguy cơ gián đoạn việc học nếu thiếu hỗ trợ.",
            "holder_relation": "Mẹ",
        }, ensure_ascii=False)

        # 1. Gemini succeeds -> OpenAI not called
        gem_calls = 0
        oai_calls = 0

        def gem_ok(_p: str, _s: dict[str, object]) -> str:
            nonlocal gem_calls
            gem_calls += 1
            return valid_openai_json

        def oai_ok(_p: str, _s: dict[str, object]) -> str:
            nonlocal oai_calls
            oai_calls += 1
            return valid_openai_json

        e_primary = enrich_cloud.GeminiEnricher(client_fn=gem_ok, openai_client_fn=oai_ok, min_interval_sec=0.0)
        res1 = e_primary.enrich_case(**sample_kwargs)
        self.assertIsNotNone(res1)
        self.assertEqual(gem_calls, 1)
        self.assertEqual(oai_calls, 0)

        # 2. Gemini hits 429 rate limit -> falls back to OpenAI on this case and circuit-breaks Gemini
        gem_err_calls = 0
        oai_fb_calls = 0

        class QuotaErr(RuntimeError):
            status_code = 429

        def gem_429(_p: str, _s: dict[str, object]) -> str:
            nonlocal gem_err_calls
            gem_err_calls += 1
            raise QuotaErr("Resource exhausted")

        def oai_fb(_p: str, _s: dict[str, object]) -> str:
            nonlocal oai_fb_calls
            oai_fb_calls += 1
            return valid_openai_json

        e_fb = enrich_cloud.GeminiEnricher(client_fn=gem_429, openai_client_fn=oai_fb, min_interval_sec=0.0)
        self.assertTrue(e_fb.available())
        res2 = e_fb.enrich_case(**sample_kwargs)
        self.assertIsNotNone(res2)
        assert res2 is not None
        self.assertEqual(res2["coarsened_address"], "Xã Cao Phong, Phú Thọ")
        self.assertNotIn("1122334455", res2["summary"])
        self.assertEqual(gem_err_calls, 1)
        self.assertEqual(oai_fb_calls, 1)
        # Subsequent case skips disabled Gemini cleanly and calls OpenAI directly
        res3 = e_fb.enrich_case(**sample_kwargs)
        self.assertIsNotNone(res3)
        self.assertEqual(gem_err_calls, 1)
        self.assertEqual(oai_fb_calls, 2)

        # 3. Gemini returns invalid JSON on one case -> falls back to OpenAI for that case without disabling Gemini
        def gem_bad_json(_p: str, _s: dict[str, object]) -> str:
            return "{not valid json"

        e_bad_json = enrich_cloud.GeminiEnricher(client_fn=gem_bad_json, openai_client_fn=oai_fb, min_interval_sec=0.0)
        res4 = e_bad_json.enrich_case(**sample_kwargs)
        self.assertIsNotNone(res4)
        self.assertTrue(e_bad_json.has_gemini())

        # 4. OpenAI-only mode without Gemini configured
        e_oai_only = enrich_cloud.GeminiEnricher(api_key="", openai_client_fn=oai_ok, min_interval_sec=0.0)
        self.assertTrue(e_oai_only.available())
        self.assertIsNotNone(e_oai_only.enrich_case(**sample_kwargs))

        # 5. Both fail -> cleanly returns None
        def oai_fail(_p: str, _s: dict[str, object]) -> str:
            raise RuntimeError("down")

        e_both_fail = enrich_cloud.GeminiEnricher(client_fn=gem_429, openai_client_fn=oai_fail, min_interval_sec=0.0)
        self.assertIsNone(e_both_fail.enrich_case(**sample_kwargs))

        # 6. run_smoke_test verifies all 3 paths cleanly with mocked providers
        smoke_code = enrich_cloud.run_smoke_test(
            gemini_enricher=enrich_cloud.GeminiEnricher(client_fn=gem_ok, openai_api_key="", min_interval_sec=0.0),
            openai_enricher=enrich_cloud.GeminiEnricher(api_key="", openai_client_fn=oai_ok, min_interval_sec=0.0),
        )
        self.assertEqual(smoke_code, 0)


if __name__ == "__main__":
    unittest.main()
