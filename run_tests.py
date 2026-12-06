"""Check the student profile form in Chromium: sections, fields, download, clear."""

import argparse
import functools
import http.server
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
EXPECTED_ITEMS = [13, 13, 7, 15, 9, 9, 14, 7, 16, 11, 8, 2]
LEVEL_ITEMS = 39


def serve():
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(ROOT)
    )
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def check(condition, message, failures):
    print(("ok   " if condition else "FAIL ") + message)
    if not condition:
        failures.append(message)


def settles(locator, state):
    """Wait for Alpine's deferred x-show update instead of reading the DOM at once."""
    try:
        locator.wait_for(state=state, timeout=3000)
        return True
    except Exception:
        return False


def run(page, failures):
    buttons = page.locator("h2 button")
    check(buttons.count() == 12, f"12 section buttons ({buttons.count()})", failures)
    counts = [
        int(buttons.nth(i).inner_text().split("من")[-1].strip()) for i in range(12)
    ]
    check(counts == EXPECTED_ITEMS, f"items per section {counts}", failures)
    check(page.locator("#f1_1").is_hidden(), "sections start collapsed", failures)
    levels = page.locator("select:has(option[value='منخفض'])").count()
    check(levels == LEVEL_ITEMS, f"degree items use the scale ({levels})", failures)
    check(
        page.locator("#f5_7").get_attribute("inputmode") == "numeric"
        and page.locator("#f10_2").get_attribute("inputmode") == "numeric",
        "attention span and birth order are number fields",
        failures,
    )
    check(
        page.locator("#f7_14 option[value='المماطلة']").count() == 1,
        "procrastination or haste is a choice",
        failures,
    )
    check(
        page.locator("#f2_3").get_attribute("aria-describedby") == "f2_3_hint",
        "pronunciation scale points to the notes hint",
        failures,
    )
    challenges = page.locator("#s12-panel fieldset").nth(1).locator("input")
    check(challenges.count() == 16, "challenges are one checkbox group", failures)
    check(
        page.locator("textarea").count() == 12
        and page.locator("[id$='_note']").count() == 0,
        "one notes box per section, none per item",
        failures,
    )

    buttons.nth(0).click()
    check(
        buttons.nth(0).get_attribute("aria-expanded") == "true",
        "aria-expanded follows the panel",
        failures,
    )
    page.get_by_label("الاسم الكامل", exact=True).fill("عبد الله/ أحمد")
    page.get_by_label("العمر").press_sequentially("٩")
    check(
        page.get_by_label("العمر").input_value() == "٩",
        "number fields accept Arabic digits",
        failures,
    )
    page.get_by_label("نوع المدرسة", exact=True).select_option("منزلية")
    page.get_by_label("ملاحظات القسم: المعلومات الأساسية").fill("مع أمه\nتدرس في البيت")
    check("3 من 13" in buttons.nth(0).inner_text(), "filled count", failures)

    buttons.nth(3).click()
    group = page.get_by_role("group", name="علاقته بالقرآن")
    group.get_by_label("حفظ").check()
    group.get_by_label("تدبر").check()
    page.get_by_label("الالتزام بالصلاة", exact=True).select_option("مرتفع")
    buttons.nth(0).click()
    check(
        settles(page.locator("#f1_1"), "hidden")
        and "3 من 13" in buttons.nth(0).inner_text(),
        "values survive collapsing",
        failures,
    )

    with page.expect_download() as info:
        page.get_by_role("button", name="تنزيل الملف").click()
    download = info.value
    raw = Path(download.path()).read_bytes()
    text = raw.decode("utf-8-sig")
    check(raw.startswith(b"\xef\xbb\xbf"), "download starts with a BOM", failures)
    check(
        download.suggested_filename == "ملف الطالب - عبد الله أحمد.txt",
        f"file name {download.suggested_filename}",
        failures,
    )
    for line in (
        "- الاسم الكامل: عبد الله/ أحمد",
        "- نوع المدرسة: منزلية",
        "ملاحظات القسم:\r\n> مع أمه\r\n> تدرس في البيت",
        "4. الجانب الإيماني والروحي",
        "- علاقته بالقرآن: حفظ، تدبر",
        "- الالتزام بالصلاة: مرتفع",
    ):
        check(line in text, f"download has «{line}»", failures)
    check("الجنسية" not in text, "empty fields are left out", failures)
    check("2. الخلفية التعليمية" not in text, "empty sections are left out", failures)

    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="تفريغ النموذج").click()
    page.wait_for_timeout(200)
    check("0 من 13" in buttons.nth(0).inner_text(), "clear empties the form", failures)
    check(
        "فُرِّغ" in page.get_by_role("status").inner_text(),
        "clear is announced",
        failures,
    )

    file_input = page.locator("input[type=file]")
    file_input.set_input_files(download.path())
    page.wait_for_timeout(300)
    checked = page.locator("#s4-panel input[type=checkbox]:checked")
    check(
        page.locator("#f1_1").input_value() == "عبد الله/ أحمد"
        and page.locator("#f1_4").input_value() == "٩"
        and page.locator("#f1_13").input_value() == "منزلية"
        and page.locator("#s1_notes").input_value() == "مع أمه\nتدرس في البيت"
        and page.locator("#f4_9").input_value() == "مرتفع"
        and checked.count() == 2,
        "opening a downloaded file restores its values",
        failures,
    )
    check(
        "البنود المملوءة فيه: 6" in page.get_by_role("status").inner_text(),
        "opening is announced",
        failures,
    )

    check(
        "وفيه ملاحظات" in buttons.nth(0).inner_text()
        and "ملاحظات" not in buttons.nth(1).inner_text(),
        "the counter tells when a section has notes",
        failures,
    )

    edited = (
        "سطر شارد\r\n1. المعلومات الأساسية\r\n- الاسم الكامل: س\r\n"
        "ملاحظات القسم:\r\nسطر بلا علامة\r\n- البند المجهول: ق\r\n"
    )
    page.once("dialog", lambda dialog: dialog.accept())
    file_input.set_input_files(
        {"name": "e.txt", "mimeType": "text/plain", "buffer": edited.encode()}
    )
    page.wait_for_timeout(300)
    status = page.get_by_role("status").inner_text()
    check(
        page.locator("#s1_notes").input_value() == "سطر بلا علامة\n- البند المجهول: ق"
        and "ملاحظات أقسامها: 2" in status
        and "لم تُقرأ: 1" in status,
        "hand-edited lines are kept in the notes and reported",
        failures,
    )

    stray = "ملف الطالب: س\r\n\r\n1. المعلومات الأساسية\r\n- الجنس: غير ذلك\r\n"
    page.once("dialog", lambda dialog: dialog.accept())
    file_input.set_input_files(
        {"name": "x.txt", "mimeType": "text/plain", "buffer": stray.encode()}
    )
    page.wait_for_timeout(300)
    check(
        page.locator("#f1_5").input_value() == ""
        and page.locator("#s1_notes").input_value() == "الجنس: غير ذلك"
        and page.locator("#f1_1").input_value() == "",
        "an unknown choice goes to the section notes and replaces old data",
        failures,
    )

    page.get_by_role("button", name="فتح الأقسام كلها").click()
    settles(page.locator("#s12-panel"), "visible")
    check(
        page.locator("[id$='-panel']:visible").count() == 12,
        "open all shows every section",
        failures,
    )
    page.get_by_role("button", name="طي الأقسام كلها").click()
    settles(page.locator("#s12-panel"), "hidden")
    check(
        page.locator("[id$='-panel']:visible").count() == 0,
        "close all hides every section",
        failures,
    )

    mobile = page.context.browser.new_page(viewport={"width": 390, "height": 800})
    mobile.goto(page.url)
    mobile.wait_for_selector("h2 button")
    bar, padding = mobile.evaluate(
        "[document.querySelector('.fixed').offsetHeight,"
        " parseFloat(getComputedStyle(document.documentElement).scrollPaddingBottom)]"
    )
    check(
        padding > bar, f"focus clears the bar on phones ({padding} > {bar})", failures
    )
    mobile.close()


def take_screenshots(browser, url, folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, width in (("desktop", 1280), ("mobile", 390)):
        page = browser.new_page(viewport={"width": width, "height": 900})
        page.goto(url)
        page.wait_for_selector("h2 button")
        page.screenshot(path=folder / f"{name}-top.png")
        page.locator("h2 button").nth(0).click()
        page.locator("h2 button").nth(3).click()
        page.locator("h2 button").nth(3).scroll_into_view_if_needed()
        page.screenshot(path=folder / f"{name}-open.png")
        page.close()


def main():
    parser = argparse.ArgumentParser(description="Check index.html in Chromium.")
    parser.add_argument("--browser", help="path to a Chromium executable")
    parser.add_argument("--url", help="test a published page instead of a local one")
    parser.add_argument(
        "--screenshots", type=Path, help="save desktop and mobile screenshots here"
    )
    args = parser.parse_args()

    server = None if args.url else serve()
    url = args.url or f"http://127.0.0.1:{server.server_address[1]}/index.html"
    failures = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=args.browser)
            page = browser.new_page(accept_downloads=True)
            page.goto(url)
            page.wait_for_selector("h2 button")
            run(page, failures)
            if args.screenshots:
                take_screenshots(browser, url, args.screenshots)
            browser.close()
    finally:
        if server:
            server.shutdown()
    print(f"\n{len(failures)} failure(s)")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
