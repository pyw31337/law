#!/usr/bin/env python3
"""Remove the hub link from the law footer and bump the common-script cache buster."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS_PATH = ROOT / "js" / "law-common.js"
HTML_FILES = [
    "index.html",
    "cases.html",
    "statutes.html",
    "people.html",
    "disputes.html",
    "tools.html",
]

HUB_ITEM = '<li><a href="https://pyw31337.github.io/lets/">렛츠 허브로 돌아가기</a></li>'
HUB_TEXT = "렛츠 허브로 돌아가기"
MY_PAGE_SLOT = '<span class="auth-slot" id="hdAuth" data-lets-slot></span>'
KEEP_ITEMS = [
    '<li><a href="https://pyw31337.github.io/news/" target="_blank" rel="noopener">뉴스보드</a></li>',
    '<li><a href="https://pyw31337.github.io/people/" target="_blank" rel="noopener">렛츠피플</a></li>',
    '<li><a href="https://pyw31337.github.io/insu/" target="_blank" rel="noopener">렛츠인슈</a></li>',
]
OLD_CACHE_BUSTER = "js/law-common.js?v=20261211c"
NEW_CACHE_BUSTER = "js/law-common.js?v=20261213a"


def assert_exactly_one(text, anchor, label):
    count = text.count(anchor)
    assert count == 1, f"{label}: expected exactly 1 occurrence, got {count}: {anchor}"


def main():
    js = JS_PATH.read_text(encoding="utf-8")
    assert_exactly_one(js, HUB_ITEM, "hub footer item")
    assert_exactly_one(js, HUB_TEXT, "hub text")
    assert js.count("허브") == 1, "expected exactly 1 hub wording occurrence before transform"
    assert_exactly_one(js, MY_PAGE_SLOT, "my-page slot")
    for item in KEEP_ITEMS:
        assert_exactly_one(js, item, "other-service footer item")

    new_js = js.replace(HUB_ITEM, "", 1)
    assert new_js.count(HUB_TEXT) == 0, "hub text remains after transform"
    assert new_js.count("허브") == 0, "hub wording remains after transform"
    assert 'href="https://pyw31337.github.io/lets/"' not in new_js, "hub href remains after transform"
    assert_exactly_one(new_js, MY_PAGE_SLOT, "my-page slot after transform")
    for item in KEEP_ITEMS:
        assert_exactly_one(new_js, item, "other-service footer item after transform")
    JS_PATH.write_text(new_js, encoding="utf-8")

    for name in HTML_FILES:
        path = ROOT / name
        html = path.read_text(encoding="utf-8")
        assert_exactly_one(html, OLD_CACHE_BUSTER, f"{name} old cache buster")
        new_html = html.replace(OLD_CACHE_BUSTER, NEW_CACHE_BUSTER, 1)
        assert_exactly_one(new_html, NEW_CACHE_BUSTER, f"{name} new cache buster")
        assert OLD_CACHE_BUSTER not in new_html, f"{name}: old cache buster remains"
        path.write_text(new_html, encoding="utf-8")

    print("Removed hub footer item; bumped law-common.js cache buster in 6 HTML files.")


if __name__ == "__main__":
    main()
