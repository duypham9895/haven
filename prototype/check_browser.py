"""Run on an installed Chrome with Python Playwright and the local prototype server."""
import argparse
from playwright.sync_api import expect, sync_playwright


def check(url):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(locale="vi-VN", viewport={"width": 1440, "height": 900})
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        expect(page.get_by_role("heading", level=1)).to_have_text("Sổ đồng hành")
        page.keyboard.press("Tab")
        expect(page.locator(".skip")).to_be_focused()
        page.locator('[data-filter-key="year"][data-filter-value="__unknown"]').click()
        expect(page.locator(".cc-result-title strong")).to_have_text("3 hồ sơ")
        page.locator('#nav a[href="#overview"]').click()
        page.locator('[data-filter-key="province"][data-filter-value="__unknown"]').click()
        expect(page.locator(".cc-result-title strong")).to_have_text("134 hồ sơ")
        page.locator('[data-cc-reset]').click()
        page.locator('#nav a[href="#overview"]').click()
        page.locator('[data-open-episodes]').click()
        expect(page.locator('[data-cc-filter=episode]')).to_be_focused()
        page.locator('[data-cc-query]').fill("nha an binh")
        expect(page.locator(".cc-result-title strong")).to_have_text("2 hồ sơ")
        page.locator('[data-cc-open="demo-610"]').click()
        expect(page.locator(".cc-detail-metrics")).to_contain_text("0 ₫")
        page.locator("[data-cc-back]").click()
        expect(page.locator('[data-cc-query]')).to_have_value("nha an binh")
        page.locator('[data-cc-open="demo-001"]').click()
        expect(page.locator(".cc-detail-metrics")).to_contain_text("500.000 ₫")

        page.locator('#nav a[href="#ledger"]').click()
        form = page.locator("[data-lg-filters]")
        form.locator('[name="from"]').fill("2026-10-01")
        form.locator('[name="to"]').fill("2026-10-31")
        form.get_by_role("button", name="Lọc sổ").click()
        expect(page.locator(".lg-stat strong")).to_have_text(["650.000 ₫", "3", "2"])
        expect(form.get_by_role("button",name="Lọc sổ")).to_be_focused()
        page.locator('.lg-person-link').first.click()
        page.locator('[data-cc-back]').click()
        expect(page.locator(".lg-stat strong")).to_have_text(["650.000 ₫", "3", "2"])
        expect(page.locator('.lg-person-link').first).to_be_focused()
        page.locator(".lg-transaction").filter(has_text="300.000 ₫").get_by_role("button").click()
        page.get_by_role("button",name="Xác nhận hủy").click()
        expect(page.locator(".lg-stat strong")).to_have_text(["350.000 ₫", "2", "2"])
        expect(page.locator(".lg-transaction.is-void")).to_contain_text("Đã hủy")

        def fill_gift():
            page.get_by_role("button",name="Ghi khoản đã góp",exact=False).first.click()
            gift = page.locator("#gift-dialog form")
            gift.locator('[name="caseId"]').select_option("demo-610")
            gift.locator('[name="amount"]').fill("80000")
            gift.locator('[name="date"]').fill("2026-10-28")
            return gift

        gift = fill_gift()
        gift.evaluate("(form) => { form.requestSubmit(); form.requestSubmit(); }")
        expect(page.locator(".lg-stat strong")).to_have_text(["430.000 ₫", "3", "3"])
        gift = fill_gift()
        gift.get_by_role("button",name="Lưu khoản góp").click()
        expect(gift.get_by_role("alert")).to_contain_text("Đã có một khoản")
        gift.locator('[name="duplicate"]').check()
        gift.get_by_role("button",name="Lưu khoản góp").click()
        expect(page.locator(".lg-stat strong")).to_have_text(["510.000 ₫", "4", "3"])
        page.reload()
        expect(page.locator(".lg-stat strong").first).to_have_text("1.610.000 ₫")

        # Source failure offers a retry and keeps the demo accessible.
        page.route("**/catalog.json", lambda route: route.fulfill(status=503,body="{}"))
        page.locator("#mode-open").click()
        page.locator('[data-mode="local"]').click()
        expect(page.locator("#source-status")).to_contain_text("Chưa đọc được")
        page.keyboard.press("Escape")
        expect(page.locator("#source-dialog")).not_to_be_visible()
        page.goto(url+"?data=local")
        expect(page.locator("#main h1")).to_have_text("Chưa đọc được danh mục")
        page.locator("#mode-open").click()
        page.locator('[data-mode="demo"]').click()
        expect(page.locator('#main h1')).to_have_text("Sổ đồng hành")
        page.unroute("**/catalog.json")

        page.set_viewport_size({"width":360,"height":780})
        for route in ("overview","cases","case/demo-001","ledger"):
            page.goto(url+"#"+route)
            expect(page.locator("#main h1")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), route
        page.emulate_media(reduced_motion="reduce")
        expect(page.locator("#mode-open")).to_have_css("transition-duration","0s")

        # Test corruption in the disposable context only.
        page.evaluate("localStorage.setItem('maiam.prototype.ledger.v1.demo','{')")
        page.reload()
        expect(page.locator('[role="alert"]').first).to_contain_text("tạm khóa ghi")
        assert page.evaluate("localStorage.getItem('maiam.prototype.ledger.v1.demo')")=="{"
        assert not errors, errors
        context.close()
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8786/")
    check(parser.parse_args().url)
    print("Passed catalog drill-downs, same-name separation, ledger arithmetic, retries, voids, reload, source failure, mobile and keyboard checks.")
