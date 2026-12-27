"""Functional checks for the subnet plan checker. Drives the real page in headless Chromium."""
import csv, io, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
URL = (ROOT / "index.html").as_uri()
SHOTS = ROOT / "qa"
SHOTS.mkdir(exist_ok=True)
fails = []


def check(cond, label, extra=""):
    print(("PASS " if cond else "FAIL ") + label + (("  << " + str(extra)) if (extra and not cond) else ""), flush=True)
    if not cond:
        fails.append(label)


def rows(page):
    return page.eval_on_selector_all(
        "#tablewrap tbody tr:not(.notesrow)",
        "rs => rs.map(r => Array.from(r.children).map(c => c.innerText.trim()))",
    )


def notes(page):
    return page.eval_on_selector_all(
        "#tablewrap tbody tr:not(.notesrow)",
        "rs => rs.map(r => { const n = r.nextElementSibling;"
        " return (n && n.classList.contains('notesrow')) ? n.innerText.replace(/\\s+/g, ' ').trim() : ''; })",
    )


def tap(page, sel, real=True):
    if real:
        page.click(sel)
    else:
        page.eval_on_selector(sel, "b => b.click()")


def set_plan(page, text, real=True):
    page.fill("#plan", text)
    tap(page, "#check", real)


with sync_playwright() as p:
    browser = p.chromium.launch()
    for label, cfg in [("desktop", {"viewport": {"width": 1280, "height": 900}}),
                       ("mobile", p.devices["iPhone 13"])]:
        real = label == "desktop"
        ctx = browser.new_context(**cfg, service_workers="block")
        page = ctx.new_page()
        errors, requests = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: requests.append(r.url))
        page.goto(URL)

        # first paint: the example plan, no overlaps
        check(len(rows(page)) == 6, f"{label}: example plan loads six rows", rows(page))
        check("No overlaps" in page.inner_text("#summary"), f"{label}: example plan is clean")
        check(not errors, f"{label}: no page errors on load", errors)
        check(not [u for u in requests if not u.startswith("file:")], f"{label}: no network requests",
              [u for u in requests if not u.startswith("file:")])
        box = page.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]")
        check(box[0] <= box[1] + 1, f"{label}: no page horizontal overflow", box)
        tw = page.evaluate("() => { const w = document.querySelector('#tablewrap'); return [w.scrollWidth, w.clientWidth]; }")
        if label == "desktop":
            check(tw[0] <= tw[1] + 1, f"{label}: table fits its container", tw)

        # one row's numbers, exactly
        guest = [r for r in rows(page) if r[0] == "10.0.20.0/24"][0]
        check(guest[1:8] == ["Guest wifi", "30", "10.0.20.0", "10.0.20.1 - 10.0.20.254", "254", "10.0.20.255", "Private"],
              f"{label}: guest row values", guest)
        check(notes(page)[2] == "", f"{label}: clean row has no note line", notes(page))

        # containment, described from both sides
        set_plan(page, "10.0.0.0/8, Corp\n10.20.30.0/24, Site", real)
        n = notes(page)
        check("Contains Site: 10.20.30.0-10.20.30.255" in n[0], f"{label}: /8 contains /24", n[0])
        check("Sits inside Corp: 10.20.30.0-10.20.30.255" in n[1], f"{label}: /24 sits inside /8", n[1])

        # duplicates
        set_plan(page, "10.0.5.0/24, Files\n10.0.5.0/24, Files again", real)
        n = notes(page)
        check("Duplicate of Files again: 10.0.5.0-10.0.5.255" in n[0], f"{label}: duplicate found", n[0])
        check("Duplicate of Files: 10.0.5.0-10.0.5.255" in n[1], f"{label}: duplicate reported both ways", n[1])

        # /31 and /32 host counts
        set_plan(page, "192.168.10.0/31, Link\n192.168.10.5/32, Host", real)
        r = rows(page)
        link = [x for x in r if x[0] == "192.168.10.0/31"][0]
        host = [x for x in r if x[0] == "192.168.10.5/32"][0]
        check(link[4] == "192.168.10.0 - 192.168.10.1" and link[5] == "2" and link[6] == "\u2014",
              f"{label}: /31 is two usable addresses", link)
        check(host[4] == "192.168.10.5 - 192.168.10.5" and host[5] == "1", f"{label}: /32 is one", host)

        # host bits set
        set_plan(page, "192.168.1.130/24, Mis-typed", real)
        check(rows(page)[0][3] == "192.168.1.0" and "Host bits set. Treated as 192.168.1.0/24" in notes(page)[0],
              f"{label}: host bits warning", [rows(page)[0], notes(page)])

        # bad lines
        set_plan(page, "10.0.0.0\n10.0.0.300/24\nhello\n10.9.9.0/24, Fine", real)
        err = page.inner_text("#errors")
        check("Add a prefix length" in err and "Not a valid IPv4 address: 10.0.0.300" in err and "Not a subnet: hello" in err,
              f"{label}: bad lines explained", err)
        check(len(rows(page)) == 1, f"{label}: good line still checked", rows(page))

        # fit check
        tap(page, "#example", real)
        page.fill("#probe", "10.0.60.0/24")
        tap(page, "#fit", real)
        v = page.inner_text("#verdict")
        check("10.0.60.0/24 is free" in v and "Usable range 10.0.60.1 - 10.0.60.254, 254 hosts" in v,
              f"{label}: free subnet verdict", v)
        page.fill("#probe", "10.0.20.128/25")
        tap(page, "#fit", real)
        v = page.inner_text("#verdict")
        check("collides with 1 subnet" in v and "Guest wifi (10.0.20.0/24) by 10.0.20.128 - 10.0.20.255" in v,
              f"{label}: colliding subnet verdict", v)
        page.fill("#probe", "10.0.70.0/23")
        tap(page, "#fit", real)
        v = page.inner_text("#verdict")
        check("10.0.70.0/23 is free" in v and "510 hosts" in v, f"{label}: /23 host count", v)

        # a verdict must not survive a change to the plan
        tap(page, "#example", real)
        check(page.inner_text("#verdict").strip() == "", f"{label}: verdict cleared when the plan changes",
              page.inner_text("#verdict"))

        # CSV download
        with page.expect_download() as dl:
            tap(page, "#csv", real)
        data = list(csv.reader(io.StringIO(Path(dl.value.path()).read_text())))
        check(data[0][0] == "Subnet" and len(data) == 7, f"{label}: csv shape", data[:2])
        check(data[3] == ["10.0.20.0/24", "Guest wifi", "30", "10.0.20.0", "10.0.20.1", "10.0.20.254",
                          "254", "10.0.20.255", "Private", ""], f"{label}: csv row", data[3])

        check(not errors, f"{label}: no page errors during the run", errors)

        page.screenshot(path=str(SHOTS / f"plan-{label}.png"), full_page=True)
        ctx.close()
    browser.close()

print()
print("FAILED: " + ", ".join(fails) if fails else "All checks passed.")
sys.exit(1 if fails else 0)
