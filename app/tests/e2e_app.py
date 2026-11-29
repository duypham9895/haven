"""End-to-end Playwright verification for public catalog + browser-local IndexedDB ledger."""
import argparse
import datetime
import json
import re
from pathlib import Path
from playwright.sync_api import expect, sync_playwright


def pairwise_overlap_check(page, selector):
    return page.evaluate(
        """(sel) => {
          const els = [...document.querySelectorAll(sel)].filter((el) => {
            if (typeof el.checkVisibility === 'function' && !el.checkVisibility()) return false;
            const st = getComputedStyle(el);
            const r = el.getBoundingClientRect();
            return st.display !== 'none' && st.visibility !== 'hidden' && r.width > 0 && r.height > 0;
          });
          const overlaps = [];
          for (let i = 0; i < els.length; i++) {
            const a = els[i].getBoundingClientRect();
            for (let j = i + 1; j < els.length; j++) {
              if (els[i].contains(els[j]) || els[j].contains(els[i])) continue;
              const b = els[j].getBoundingClientRect();
              const ox = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
              const oy = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
              if (ox > 0.5 && oy > 0.5) {
                overlaps.push({ a: els[i].textContent?.trim(), b: els[j].textContent?.trim(), ox, oy });
              }
            }
          }
          return overlaps;
        }""",
        selector,
    )


def run_e2e(url: str, screenshots_dir: Path | None = None) -> None:
    if screenshots_dir:
        screenshots_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(locale="vi-VN", viewport={"width": 1440, "height": 900}, accept_downloads=True)
        page = context.new_page()
        errors = []
        forbidden_api_calls = []

        page.on("pageerror", lambda err: errors.append(f"pageerror: {err}"))
        page.on(
            "console",
            lambda msg: errors.append(f"console.error: {msg.text}") if msg.type == "error" else None,
        )
        page.on(
            "request",
            lambda req: forbidden_api_calls.append(f"{req.method} {req.url}")
            if "/api/donations" in req.url or "/api/export" in req.url
            else None,
        )

        page.goto(url)
        expect(page.get_by_role("heading", level=1)).to_have_text("Sổ đồng hành")
        expect(page.locator(".ov-cover")).to_be_visible()
        expect(page.locator(".cover-art")).to_be_visible()
        expect(page.locator(".brand-mark svg")).to_be_visible()
        brand_box = page.locator(".brand-mark svg").bounding_box()
        assert brand_box is not None and brand_box["width"] >= 28 and brand_box["height"] >= 28, brand_box

        brand_assets = page.evaluate(
            """async () => {
              const paths = ['/favicon.svg', '/favicon.ico', '/apple-touch-icon.png', '/site.webmanifest', '/logo.svg', '/og-card.png'];
              return Promise.all(paths.map(async (p) => {
                const r = await fetch(p);
                const buf = await r.arrayBuffer();
                return { path: p, status: r.status, size: buf.byteLength };
              }));
            }"""
        )
        for item in brand_assets:
            assert item["status"] == 200 and item["size"] > 0, item

        catalog = page.evaluate("fetch('/api/catalog').then(r => r.json())")
        assert catalog["mode"] == "public", catalog["mode"]
        active_cases = [c for c in catalog["cases"] if c["status"] == "active"]
        unknown_province_count = sum(1 for c in active_cases if not c["province"])
        unknown_date_count = sum(1 for c in active_cases if not c["date"])
        p5_count = sum(1 for c in active_cases if c.get("priority") == 5)
        review_count = sum(1 for c in active_cases if c.get("review"))
        active_dates = [
            str(c.get("date") or "")[:10]
            for c in active_cases
            if re.match(r"^\d{4}-\d{2}-\d{2}$", str(c.get("date") or "")[:10])
        ]
        latest_iso = max(active_dates) if active_dates else ""
        if latest_iso:
            cutoff_iso = (datetime.date.fromisoformat(latest_iso) - datetime.timedelta(days=29)).isoformat()
            recent_30d_count = sum(1 for d in active_dates if d >= cutoff_iso)
        else:
            recent_30d_count = 0

        # 1. Anonymous first visit: 4 public KPIs + transparency disclosure + modal
        expect(page.locator(".ov-stat strong").nth(0)).to_have_text(f"{len(active_cases):,}".replace(",", "."))
        expect(page.locator(".ov-stat strong").nth(1)).to_have_text(str(recent_30d_count))
        expect(page.locator(".ov-stat strong").nth(2)).to_have_text(str(p5_count))
        expect(page.locator(".ov-stat strong").nth(3)).to_have_text(str(review_count))
        expect(page.locator(".ov-resume")).to_contain_text("Bạn chưa ghi khoản nào trên trình duyệt này")

        if screenshots_dir:
            page.screenshot(path=str(screenshots_dir / "desktop-overview-top.png"))
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.screenshot(path=str(screenshots_dir / "desktop-overview-bottom.png"))
            page.evaluate("window.scrollTo(0, 0)")

        page.locator(".ov-stat").nth(1).click()
        expect(page.locator(".cc-result-title strong")).to_have_text(f"{recent_30d_count} hồ sơ")
        expect(page.locator('[data-cc-filter="year"]')).to_have_value("__recent30")
        page.locator('#nav a[href="#overview"]').click()

        page.locator(".notice-bar summary").click()
        expect(page.locator(".notice-bar")).to_have_attribute("open", "")
        expect(page.locator(".notice-body")).to_contain_text("IndexedDB")

        page.locator('.foot-link[data-ui-action="privacy"]').click()
        expect(page.locator("#privacy-dialog")).to_be_visible()
        expect(page.locator("#privacy-dialog")).to_contain_text("Không ai khác kể cả người vận hành trang biết bạn đã góp bao nhiêu")
        page.get_by_role("button", name="Đã hiểu").click()
        expect(page.locator("#privacy-dialog")).to_be_hidden()

        # Distribution ranking switch stays at fixed coordinates within its card
        page.locator(".ov-ranking .switch").scroll_into_view_if_needed()
        card_box = page.locator(".ov-ranking").bounding_box()
        switch_box = page.locator(".ov-ranking .switch").bounding_box()
        assert card_box is not None and switch_box is not None
        switch_rel = (switch_box["x"] - card_box["x"], switch_box["y"] - card_box["y"])
        for mode, expected_overline in (
            ("parentStatus", "tình trạng cha mẹ"),
            ("province", "tỉnh"),
            ("group", "nhóm hoàn cảnh"),
            ("need", "nhu cầu cấp thiết"),
        ):
            page.locator(f'[data-rank="{mode}"]').click()
            expect(page.locator(".ov-ranking .overline")).to_contain_text(expected_overline)
            next_card = page.locator(".ov-ranking").bounding_box()
            next_box = page.locator(".ov-ranking .switch").bounding_box()
            assert next_card is not None and next_box is not None
            next_rel = (next_box["x"] - next_card["x"], next_box["y"] - next_card["y"])
            assert abs(next_rel[0] - switch_rel[0]) <= 1 and abs(next_rel[1] - switch_rel[1]) <= 1, (mode, switch_rel, next_rel)

        # 2. Anonymous Cases view: public 3-column table (no personal column) & filters
        page.locator('#nav a[href="#cases"]').click()
        expect(page.locator(".cc-table.is-public")).to_be_visible()
        expect(page.locator(".cc-table th.cc-col-amount")).to_have_count(0)
        expect(page.locator('[data-cc-filter="given"]')).to_have_count(0)
        if screenshots_dir:
            page.screenshot(path=str(screenshots_dir / "desktop-cases-public.png"))

        page.locator('#nav a[href="#overview"]').click()
        page.locator('[data-rank="province"]').click()
        page.locator('[data-filter-key="province"][data-filter-value="__unknown"]').click()
        expect(page.locator(".cc-result-title strong")).to_have_text(f"{unknown_province_count} hồ sơ")

        page.locator('#nav a[href="#overview"]').click()
        page.locator('[data-filter-key="year"][data-filter-value="__unknown"]').click()
        expect(page.locator(".cc-result-title strong")).to_have_text(f"{unknown_date_count} hồ sơ")

        page.locator('[data-cc-reset]').click()
        page.locator('[data-cc-filter="priority"]').select_option("5")
        expect(page.locator(".cc-result-title strong")).to_have_text(f"{p5_count} hồ sơ")

        page.locator('[data-cc-reset]').click()
        target_case = next(
            (c for c in active_cases if c["id"] == "14667"),
            next((c for c in active_cases if c.get("summary") and c.get("url")), active_cases[0]),
        )
        page.locator('[data-cc-query]').fill(target_case["id"])
        expect(page.locator(".cc-result-title strong")).to_have_text("1 hồ sơ")
        page.locator(f'[data-cc-open="{target_case["id"]}"]').click()
        expect(page.locator(".cc-points li").first).to_be_visible()
        expect(page.locator(".cc-detail-metrics")).to_have_count(0)
        expect(page.locator(".cc-gifts")).to_have_count(0)
        hero_img = page.locator(".cc-hero-figure img")
        expect(hero_img).to_be_visible()
        hero_src = hero_img.get_attribute("src") or ""
        assert hero_src.startswith("https://maiamgiadinhviet.vn/") and "TRUY-CAP-HOA-SEN-HOME" not in hero_src, hero_src
        page.wait_for_function(
            "() => { const i = document.querySelector('.cc-hero-figure img'); return !i || i.complete; }",
            timeout=10000,
        )
        if page.locator(".cc-hero-figure img").count() > 0:
            nat_w = page.locator(".cc-hero-figure img").evaluate("el => el.naturalWidth")
            assert nat_w > 0, f"Hero image failed to decode: {hero_src}"
        if target_case["id"] == "14667":
            assert page.locator(".cc-points li").count() >= 2
            expect(page.locator('.cc-detail-actions a[href*="HM0Xid50D38"]')).to_contain_text("Xem phát sóng")
            expect(page.locator(".cc-info")).to_contain_text("Còn cả cha mẹ")
            expect(page.locator(".cc-info")).to_contain_text("Người nhận hỗ trợ")
            expect(page.locator(".cc-info")).to_contain_text("Cha")
            expect(page.locator(".cc-related-wrap")).to_contain_text("Cùng Tập 214")
        if screenshots_dir:
            page.screenshot(path=str(screenshots_dir / f"desktop-case-{target_case['id']}.png"))
            page.evaluate("window.scrollTo(0, 420)")
            page.wait_for_timeout(150)
            page.screenshot(path=str(screenshots_dir / f"desktop-case-{target_case['id']}-scrolled.png"))
            page.evaluate("window.scrollTo(0, 0)")

        # Sticky header check on desktop (overview + case detail)
        page.evaluate("window.scrollTo(0, 500)")
        page.wait_for_timeout(120)
        mast_rect = page.locator(".mast").bounding_box()
        assert mast_rect is not None and -1 <= mast_rect["y"] <= 1, mast_rect
        expect(page.locator(".mast")).to_have_class(re.compile(r"\bis-stuck\b"))
        page.evaluate("window.scrollTo(0, 0)")

        # Case detail 3-action alignment & hover overlap on desktop
        actions_check = page.evaluate("""() => {
            const head = document.querySelector('.cc-detail-head')?.getBoundingClientRect();
            const actions = document.querySelector('.cc-detail-actions')?.getBoundingClientRect();
            const btns = [...document.querySelectorAll('.cc-detail-actions .btn')].map(el => ({
                text: el.textContent.trim(),
                h: el.getBoundingClientRect().height,
            }));
            return { headRight: head?.right, actionsRight: actions?.right, btns };
        }""")
        assert abs(actions_check["headRight"] - actions_check["actionsRight"]) <= 2, actions_check
        assert all(b["h"] >= 40 for b in actions_check["btns"]), actions_check
        assert not pairwise_overlap_check(page, ".cc-detail-actions .btn")
        for btn_idx in range(page.locator(".cc-detail-actions .btn").count()):
            page.locator(".cc-detail-actions .btn").nth(btn_idx).hover()
            assert not pairwise_overlap_check(page, ".cc-detail-actions .btn")
        if target_case.get("summary"):
            expect(page.locator(".cc-summary-text")).to_contain_text(target_case["summary"][:30])

        # 3. Private browser-local Ledger (IndexedDB) + transparency banner
        page.locator('#nav a[href="#ledger"]').click()
        expect(page.locator(".lg-privacy-banner")).to_be_visible()
        expect(page.locator(".lg-stat strong")).to_have_text(["0 ₫", "0", "0", "0 ₫"])

        def open_and_fill(case_id: str, amount: str, gift_date: str):
            page.get_by_role("button", name="Ghi khoản", exact=False).first.click()
            form = page.locator("#gift-dialog form")
            form.locator('[name="caseId"]').select_option(case_id)
            form.locator('[name="amount"]').fill(amount)
            form.locator('[name="date"]').fill(gift_date)
            return form

        form = open_and_fill(target_case["id"], "200000", "2026-10-10")
        expect(form.locator("[data-lg-amount-preview]")).to_have_text("200.000 ₫")
        form.get_by_role("button", name="Lưu khoản góp").click()
        expect(page.locator(".lg-stat strong")).to_have_text(["200.000 ₫", "1", "1", "200.000 ₫"])

        # Double requestSubmit idempotency in IndexedDB
        form2 = open_and_fill(target_case["id"], "300000", "2026-10-18")
        form2.evaluate("(f) => { f.requestSubmit(); f.requestSubmit(); }")
        expect(page.locator(".lg-stat strong")).to_have_text(["500.000 ₫", "2", "1", "250.000 ₫"])

        # Duplicate warning flow
        form3 = open_and_fill(target_case["id"], "300000", "2026-10-18")
        form3.get_by_role("button", name="Lưu khoản góp").click()
        expect(form3.get_by_role("alert")).to_contain_text("Đã có một khoản")
        form3.locator('[name="duplicate"]').check()
        form3.get_by_role("button", name="Lưu khoản góp").click()
        expect(page.locator(".lg-stat strong")).to_have_text(["800.000 ₫", "3", "1", "266.667 ₫"])

        # Breakdown mode toggle (month -> need -> province) with zero control jump
        lg_switch_box = page.locator(".lg-box-head .switch").bounding_box()
        assert lg_switch_box is not None
        for bd in ("need", "province", "month"):
            page.locator(f'[data-lg-breakdown="{bd}"]').click()
            expect(page.locator(".lg-bars")).to_be_visible()
            bd_box = page.locator(".lg-box-head .switch").bounding_box()
            assert bd_box is not None
            assert abs(bd_box["x"] - lg_switch_box["x"]) <= 1 and abs(bd_box["y"] - lg_switch_box["y"]) <= 1

        # Void one 300.000 entry + reload persistence from IndexedDB
        page.locator(".lg-transaction").filter(has_text="300.000 ₫").first.get_by_role("button").click()
        page.get_by_role("button", name="Xác nhận hủy").click()
        expect(page.locator(".lg-stat strong")).to_have_text(["500.000 ₫", "2", "1", "250.000 ₫"])
        expect(page.locator(".lg-transaction.is-void").first).to_contain_text("Đã hủy")

        page.reload()
        expect(page.locator(".lg-stat strong")).to_have_text(["500.000 ₫", "2", "1", "250.000 ₫"])
        if screenshots_dir:
            page.screenshot(path=str(screenshots_dir / "desktop-ledger.png"))

        # Personal stats now appear locally in Cases, Overview KPIs 3 & 4, and resume card
        page.locator('#nav a[href="#cases"]').click()
        expect(page.locator(".cc-table th.cc-col-amount")).to_have_count(1)
        page.locator('[data-cc-filter="given"]').select_option("yes")
        expect(page.locator(".cc-result-title strong")).to_have_text("1 hồ sơ")
        expect(page.locator(".cc-table tbody .cc-col-amount")).to_contain_text("500.000 ₫")

        p5_unfunded = p5_count - (1 if target_case.get("priority") == 5 else 0)
        page.locator('#nav a[href="#overview"]').click()
        expect(page.locator(".ov-resume")).to_contain_text("500.000 ₫")
        expect(page.locator(".ov-stat strong").nth(2)).to_have_text(str(p5_unfunded))
        expect(page.locator(".ov-stat strong").nth(3)).to_have_text("1")

        page.locator(".ov-stat").nth(2).click()
        expect(page.locator(".cc-result-title strong")).to_have_text(f"{p5_unfunded} hồ sơ")
        page.locator('#nav a[href="#overview"]').click()
        page.locator(".ov-stat").nth(3).click()
        expect(page.locator(".cc-result-title strong")).to_have_text("1 hồ sơ")

        # 4. Multi-user isolation: second anonymous browser context sees ZERO donations from Context 1
        ctx2 = browser.new_context(locale="vi-VN", viewport={"width": 1280, "height": 800})
        page2 = ctx2.new_page()
        page2.goto(f"{url}#overview")
        expect(page2.locator(".ov-stat strong").nth(2)).to_have_text(str(p5_count))
        expect(page2.locator(".ov-stat strong").nth(3)).to_have_text(str(review_count))
        page2.goto(f"{url}#ledger")
        expect(page2.locator(".lg-stat strong")).to_have_text(["0 ₫", "0", "0", "0 ₫"])
        page2.locator('#nav a[href="#cases"]').click()
        expect(page2.locator(".cc-table.is-public")).to_be_visible()
        expect(page2.locator(".cc-table th.cc-col-amount")).to_have_count(0)
        ctx2.close()

        # 5. JSON Export -> Invalid import rejected -> Clear Local -> Valid JSON Import roundtrip
        page.locator('#nav a[href="#ledger"]').click()
        with page.expect_download() as dl_info:
            page.locator('[data-lg-action="export"]').click()
        dl_path = Path(dl_info.value.path())
        exported = json.loads(dl_path.read_text(encoding="utf-8"))
        assert exported["storage"] == "browser-local-only", exported
        assert len(exported["donations"]) == 3, exported["donations"]

        # Invalid JSON file must be rejected cleanly without changing rows
        bad_file = dl_path.with_name("bad-ledger.json")
        bad_file.write_text('{"donations":[{"id":"x","amount":-5}]}', encoding="utf-8")
        page.locator('[data-lg-import-file]').set_input_files(str(bad_file))
        expect(page.locator("#toast")).to_contain_text("không hợp lệ")
        expect(page.locator(".lg-stat strong")).to_have_text(["500.000 ₫", "2", "1", "250.000 ₫"])

        # Clear all local entries -> empty ledger -> re-import exported JSON
        page.locator('[data-lg-action="clear-all"]').click()
        page.get_by_role("button", name="Xóa toàn bộ sổ", exact=True).click()
        expect(page.locator(".lg-stat strong")).to_have_text(["0 ₫", "0", "0", "0 ₫"])

        page.locator('[data-lg-import-file]').set_input_files(str(dl_path))
        expect(page.locator("#gift-dialog")).to_be_visible()
        page.get_by_role("button", name="Xác nhận nhập sổ").click()
        expect(page.locator(".lg-stat strong")).to_have_text(["500.000 ₫", "2", "1", "250.000 ₫"])

        # Post-donation detail view reveals both metrics & personal history, while voiding all active rows hides .cc-detail-metrics but retains voided audit rows
        page.goto(f"{url}#case/{target_case['id']}")
        expect(page.locator(".cc-detail-metrics")).to_have_count(1)
        expect(page.locator(".cc-gifts")).to_have_count(1)
        page.locator('#nav a[href="#ledger"]').click()
        active_loc = page.locator(".lg-transaction:not(.is-void)")
        while active_loc.count() > 0:
            before_cnt = active_loc.count()
            active_loc.first.get_by_role("button").click()
            page.get_by_role("button", name="Xác nhận hủy").click()
            expect(active_loc).to_have_count(before_cnt - 1)
        page.goto(f"{url}#case/{target_case['id']}")
        expect(page.locator(".cc-detail-metrics")).to_have_count(0)
        expect(page.locator(".cc-gifts")).to_have_count(1)
        expect(page.locator(".cc-gifts")).to_contain_text("Đã hủy")
        page.locator('#nav a[href="#overview"]').click()
        expect(page.locator(".ov-stat strong").nth(2)).to_have_text(str(p5_count))
        expect(page.locator(".ov-stat strong").nth(3)).to_have_text(str(review_count))

        # Reset Cases filters so the responsive sweep checks the full populated catalog table
        page.goto(f"{url}#cases")
        if page.locator("[data-cc-reset]").count() > 0:
            page.locator("[data-cc-reset]").click()
        expect(page.locator(".cc-table tbody tr").first).to_be_visible()

        # 6. Responsive + zero-overlap + tap targets + mobile screenshots + reduced motion
        for vp in ((1440, 900), (390, 844), (360, 780), (667, 375)):
            page.set_viewport_size({"width": vp[0], "height": vp[1]})
            is_bottom_nav = vp[0] <= 760 and vp[1] > 450
            for route in ("overview", "cases", f"case/{target_case['id']}", "ledger"):
                page.goto(f"{url}#{route}")
                expect(page.locator("#main h1")).to_be_visible()
                if route == "cases" and vp[0] == 390:
                    expect(page.locator(".cc-table tbody td.cc-col-context").first).to_be_visible()
                if route == f"case/{target_case['id']}":
                    expect(page.locator(".cc-points li").first).to_be_visible()
                    page.wait_for_function(
                        "() => { const i = document.querySelector('.cc-hero-figure img'); return !i || i.complete; }",
                        timeout=10000,
                    )
                if screenshots_dir and vp == (390, 844) and route in ("overview", "cases", f"case/{target_case['id']}", "ledger"):
                    shot_name = route.replace("/", "-")
                    page.screenshot(path=str(screenshots_dir / f"mobile-{shot_name}.png"))

                overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                assert overflow <= 0, (vp, route, overflow)
                for sel in (
                    ".mast-inner > a, .mast-inner > .mast-tools button",
                    "#nav a",
                    "main button, main a, main input, main select",
                    "footer span, footer button",
                ):
                    overlaps = pairwise_overlap_check(page, sel)
                    assert not overlaps, (vp, route, sel, overlaps)
                if is_bottom_nav:
                    check = page.evaluate("""() => {
                        const nav = document.querySelector('#nav')?.getBoundingClientRect();
                        const mast = document.querySelector('.mast')?.getBoundingClientRect();
                        const h1 = document.querySelector('#main h1')?.getBoundingClientRect();
                        const small = [...document.querySelectorAll('#nav a, .mast a, .mast button, .switch button, .rank, .text-link, .cc-back, .cc-link, .lg-text, .foot-link, .notice-bar summary')]
                          .filter(el => el.checkVisibility && el.checkVisibility())
                          .map(el => ({ t: el.textContent.trim().slice(0, 24), h: Math.round(el.getBoundingClientRect().height) }))
                          .filter(x => x.h < 40);
                        window.scrollTo(0, document.body.scrollHeight);
                        const foot = document.querySelector('.site-foot')?.getBoundingClientRect();
                        const navAfter = document.querySelector('#nav')?.getBoundingClientRect();
                        window.scrollTo(0, 0);
                        return {
                            navAtBottom: nav ? Math.abs(nav.bottom - window.innerHeight) <= 2 : false,
                            mastHeight: mast ? mast.height : 999,
                            h1ClearMast: mast && h1 ? h1.top >= mast.bottom - 1 : true,
                            footClearNav: foot && navAfter ? foot.bottom <= navAfter.top + 1 : true,
                            small,
                        };
                    }""")
                    assert check["navAtBottom"], (vp, route, check)
                    assert check["mastHeight"] <= 64, (vp, route, check)
                    assert check["h1ClearMast"], (vp, route, check)
                    assert check["footClearNav"], (vp, route, check)
                    assert not check["small"], (vp, route, check["small"])

                # Mobile 3-action grid check + section-to-footer visGap >= 12px across all viewports
                if route == f"case/{target_case['id']}" and vp[0] <= 640:
                    mob_actions = page.evaluate("""() => {
                        const actions = document.querySelector('.cc-detail-actions')?.getBoundingClientRect();
                        const primary = document.querySelector('.cc-detail-actions .cc-act-primary')?.getBoundingClientRect();
                        const btns = [...document.querySelectorAll('.cc-detail-actions .btn')].map(el => el.getBoundingClientRect().height);
                        return { actionsW: actions?.width, primaryW: primary?.width, btns };
                    }""")
                    assert abs(mob_actions["actionsW"] - mob_actions["primaryW"]) <= 2, (vp, mob_actions)
                    assert all(h >= 44 for h in mob_actions["btns"]), (vp, mob_actions)

                foot_gap = page.evaluate("""() => {
                    const main = document.querySelector('#main')?.getBoundingClientRect();
                    const foot = document.querySelector('.site-foot')?.getBoundingClientRect();
                    return main && foot ? foot.top - main.bottom : 999;
                }""")
                assert foot_gap >= 12, (vp, route, foot_gap)

        page.emulate_media(reduced_motion="reduce")
        expect(page.locator("#nav a").first).to_have_css("transition-duration", "0s")
        assert not forbidden_api_calls, forbidden_api_calls
        assert not errors, errors
        context.close()
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8788/")
    parser.add_argument("--screenshots-dir", type=Path, default=None)
    ns = parser.parse_args()
    run_e2e(ns.url, screenshots_dir=ns.screenshots_dir)
    print("E2E_PUBLIC_LOCAL_PASS")
