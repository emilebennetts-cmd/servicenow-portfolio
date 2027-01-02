#!/usr/bin/env python3
"""Browser-level responsive navigation verification — no screenshot capture.

Execute only after `pip install playwright` and `playwright install chromium`.
The test serves local public HTML via file:// and never logs in to ServiceNow,
opens private source documents, or creates public image artifacts.
"""
from pathlib import Path
import json
from playwright.sync_api import sync_playwright

INDEX_URL = (Path(__file__).resolve().parents[1] / "index.html").as_uri()
VIEWPORTS = (390, 768, 1024, 1440)


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def check_homepage_tabs(page, width, errors):
    """Regression for independently controlled homepage tabs (real DOM, not a fixture)."""
    groups = (("Choose application", 3), ("Delivery features", 4), ("Diagnostic features", 3))
    tabs = []
    for label, count in groups:
        group = page.get_by_role("tablist", name=label, exact=True).get_by_role("tab")
        require(group.count() == count, f"{width}px: {label} tab inventory changed")
        tabs.append(group)

    selected = [0, 0, 0]

    def verify():
        for group_index, group in enumerate(tabs):
            for index, tab in enumerate(group.all()):
                active = selected[group_index] == index
                panel_id = tab.get_attribute("aria-controls")
                require(bool(panel_id), f"{width}px: tab lacks aria-controls")
                panel = page.locator('[id="' + panel_id + '"]')
                require(panel.count() == 1, f"{width}px: missing or duplicate panel {panel_id}")
                require(panel.get_attribute("aria-labelledby") == tab.get_attribute("id"),
                        f"{width}px: tab/panel accessible name mismatch {panel_id}")
                require(tab.get_attribute("aria-selected") == str(active).lower()
                        and tab.evaluate("(el) => el.tabIndex") == (0 if active else -1),
                        f"{width}px: selection or roving tabindex mismatch {panel_id}")
                require(panel.evaluate("(el) => el.hidden") == (not active)
                        and panel.is_visible() == active,
                        f"{width}px: panel visibility mismatch {panel_id}")
        require(not errors, f"{width}px: homepage JavaScript errors: {errors}")

    verify()
    # Keep earlier groups on a non-default tab while testing later groups so
    # that accidental cross-controller resets cannot pass unnoticed.
    for group_index, group in enumerate(tabs):
        last = group.count() - 1
        group.nth(1).click()
        selected[group_index] = 1
        verify()
        for key, target in (("End", last), ("ArrowRight", 0), ("ArrowLeft", last),
                            ("Home", 0), ("ArrowRight", 1)):
            group.nth(selected[group_index]).press(key)
            selected[group_index] = target
            verify()
            require(group.nth(target).evaluate("(el) => document.activeElement === el"),
                    f"{width}px: {key} did not move focus")
        group.nth(selected[group_index]).press("Tab")
        verify()  # Ordinary Tab must not select a different panel.

    # Restore initial state for the existing directory smoke checks.
    for group_index, group in enumerate(tabs):
        group.nth(0).click()
        selected[group_index] = 0
        verify()
    print(f"PASS {width}px: three independent homepage tab groups, keyboard, focus and no page errors")


def check_viewport(browser, width):
    page = browser.new_page(
        viewport={"width": width, "height": 900},
        device_scale_factor=1,
        reduced_motion="reduce",
    )
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.goto(INDEX_URL, wait_until="domcontentloaded", timeout=30000)
        check_homepage_tabs(page, width, errors)
        summary = page.locator(".mobile-directory > summary")
        primary = page.locator("nav.nav")
        directory = page.locator("nav.mobile-links")

        require(summary.is_visible(), f"{width}px: full-directory disclosure is hidden")
        require(primary.is_visible() == (width > 980),
                f"{width}px: primary nav visibility does not match breakpoint")
        require(
            page.evaluate(
                "() => document.querySelector('header.top').scrollWidth <= window.innerWidth + 2"
            ),
            f"{width}px: header content overflows the viewport",
        )

        summary.click()
        require(page.locator(".mobile-directory").evaluate("(el) => el.open"),
                f"{width}px: directory did not open")
        require(directory.is_visible(), f"{width}px: directory links are not visible")
        box = directory.bounding_box()
        require(box is not None, f"{width}px: directory has no visible bounds")
        require(
            box["x"] >= -1 and box["x"] + box["width"] <= width + 1,
            f"{width}px: directory extends outside screen: {box}",
        )

        # Native disclosure + existing Escape handler must be keyboard-operable.
        page.keyboard.press("Escape")
        require(not page.locator(".mobile-directory").evaluate("(el) => el.open"),
                f"{width}px: Escape did not close directory")
        require(summary.evaluate("(el) => document.activeElement === el"),
                f"{width}px: keyboard focus was not returned to menu trigger")

        summary.click()
        directory.locator('a[href="visual-evidence.html"]').click()
        page.wait_for_url("**/visual-evidence.html", timeout=12000)
        require("visual-evidence.html" in page.url,
                f"{width}px: public visual-evidence route could not be opened")
        print(f"PASS {width}px: responsive header, menu bounds, Escape/focus and evidence route")
    finally:
        page.close()



CASE_STUDIES = (
    ("diagnostic-workbench-case-study.html", "implementation"),
    ("reusable-delivery-patterns-case-study.html", "build-map"),
    ("cmdb-ire-assurance.html", "metrics"),
)


def check_case_study(browser, filename, anchor, width):
    """Inspect the actual local HTML in Chromium; never ingest private captures."""
    url = (Path(__file__).resolve().parents[1] / filename).as_uri()
    page = browser.new_page(
        viewport={"width": width, "height": 900},
        device_scale_factor=1,
        reduced_motion="reduce",
    )
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        require(page.locator("h1").count() == 1, f"{filename}: expected one page title")
        require(page.locator("main").count() == 1, f"{filename}: expected one main landmark")
        require(
            page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 2"),
            f"{filename} at {width}px: horizontal document overflow",
        )
        text = page.locator("body").inner_text()
        for classification in ("SOURCE-ONLY", "DEV-VERIFIED", "MOCK-ONLY", "PRODUCTION-VERIFIED"):
            require(classification in text, f"{filename}: missing {classification} boundary")
        require(
            "not" in text.lower() and "screenshot" in text.lower(),
            f"{filename}: missing screenshot publication boundary",
        )
        page.locator(f'a[href="#{anchor}"]').click()
        require(page.url.endswith(f"#{anchor}"), f"{filename}: broken architecture anchor")
        require(page.locator(f"#{anchor}").count() == 1, f"{filename}: missing architecture section")
        require(
            page.locator(f"#{anchor}").evaluate("(el) => el.getBoundingClientRect().width > 0"),
            f"{filename}: architecture section is not rendered",
        )
        if filename == "cmdb-ire-assurance.html":
            for anchor_id, container_id, attribute, expected in (
                ("data-manager-policy-pilot", "data-manager-pilot-cases", "data-policy-case",
                 ["active", "unowned", "eligible", "retention"]),
                ("dictionary-debt-review", "dictionary-debt-cases", "data-debt-case",
                 ["concentrated", "ootb", "empty", "incomplete"]),
                ("health-baseline-assurance", "health-baseline-cases", "data-baseline-case",
                 ["comparable", "scope", "volume", "missing"]),
                ("source-precedence-assurance", "source-precedence-cases", "data-precedence-case",
                 ["fresh", "stale", "specific", "dynamic", "null", "history"]),
                ("service-impact-assurance", "service-impact-cases", "data-impact-case",
                 ["confirmed", "shared", "nonprod", "stale", "cycle"]),
            ):
                page.locator(f'header a[href="#{anchor_id}"]').click()
                require(page.url.endswith(f"#{anchor_id}"), f"{width}px: {anchor_id} navigation")
                section = page.locator(f"#{anchor_id}")
                fixtures = section.locator(f"#{container_id} details")
                require(fixtures.count() == len(expected)
                        and [item.get_attribute(attribute) for item in fixtures.all()] == expected,
                        f"{width}px: {anchor_id} fixture inventory")
                for fixture in fixtures.all():
                    summary = fixture.locator("summary")
                    summary.focus()
                    summary.press("Enter")
                    require(fixture.evaluate("(el) => el.open") and fixture.locator("p").is_visible(),
                            f"{width}px: {anchor_id} keyboard disclosure")
                    summary.press("Enter")
                    require(not fixture.evaluate("(el) => el.open"),
                            f"{width}px: {anchor_id} keyboard collapse")
                if anchor_id == "health-baseline-assurance":
                    expected_text = (
                        ("20.0%", "10.0%", "10 percentage-point"),
                        ("20.0%", "5.0%", "HOLD comparison"),
                        ("20.0%", "15.0%", "backlog grows by 100"),
                        ("rate undefined", "NOT ASSESSED"),
                    )
                    for fixture, tokens in zip(fixtures.all(), expected_text):
                        require(all(token in fixture.locator("p").text_content() for token in tokens),
                                f"{width}px: health arithmetic or disposition changed")
                if anchor_id == "source-precedence-assurance":
                    expected_text = (
                        ("priority 100", "priority 200", "PROTECT."),
                        ("72 hours", "48-hour", "FALLBACK CANDIDATE"),
                        ("ATTRIBUTE RULE FIRST",),
                        ("DYNAMIC RULE FIRST",),
                        ("PROTECT NON-NULL",),
                        ("HOLD PREDICTION",),
                    )
                    for fixture, tokens in zip(fixtures.all(), expected_text):
                        require(all(token in fixture.locator("p").text_content() for token in tokens),
                                f"{width}px: source precedence disposition changed")
                if anchor_id == "service-impact-assurance":
                    expected_text = (("INCLUDE CANDIDATE", "does not guarantee an outage"),
                                     ("REVIEW BOTH", "Do not count"),
                                     ("DO NOT INFER", "display-name similarity"),
                                     ("HOLD IMPACT CLAIM", "not proof of no impact"),
                                     ("NOT ASSESSED", "partial coverage"))
                    for fixture, tokens in zip(fixtures.all(), expected_text):
                        require(all(token in fixture.locator("p").text_content() for token in tokens),
                                f"{width}px: service impact disposition changed")
                require(all(label in section.inner_text()
                            for label in ("SOURCE-ONLY", "MOCK-ONLY", "NOT RUN / HOLD"))
                        and section.locator("img, iframe").count() == 0,
                        f"{width}px: {anchor_id} evidence boundary")
                require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                        f"{width}px: {anchor_id} document overflow")
        print(f"PASS {width}px: {filename} document bounds, provenance and architecture link")
    finally:
        page.close()


def check_cmdb_trust_lab(browser, width):
    """Exercise synthetic fixture decisions: no ServiceNow calls or captures."""
    url = (Path(__file__).resolve().parents[1] / "cmdb-diagnostic-trust-lab.html").as_uri()
    page = browser.new_page(
        viewport={"width": width, "height": 900},
        device_scale_factor=1,
        reduced_motion="reduce",
    )
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        require(page.locator("h1").count() == 1, f"{width}px: Trust Lab title absent")
        require(page.locator("main").count() == 1, f"{width}px: Trust Lab main absent")
        require(page.evaluate(
            "() => document.documentElement.scrollWidth <= window.innerWidth + 2"
        ), f"{width}px: Trust Lab horizontal overflow")
        require(page.locator("#overall-status").inner_text() == "PASS",
                f"{width}px: initial fixture should PASS")
        cases = (
            ("truncated", "PARTIAL", 0),
            ("unavailable", "NOT ASSESSED", None),
            ("overlap", "REVIEW", 7),
            ("ownership", "REVIEW", 0),
        )
        for key, expected, relation_count in cases:
            button = page.locator('[data-scenario="' + key + '"]')
            button.click()
            require(button.get_attribute("aria-pressed") == "true",
                    f"{width}px: {key} not selected")
            require(page.locator("#overall-status").inner_text() == expected,
                    f"{width}px: {key} status incorrect")
            receipt = json.loads(page.locator("#fixture-receipt").inner_text())
            require(receipt["fixture"] == key
                    and receipt["assessment_status"] == expected
                    and receipt["evidence_class"] == "MOCK-ONLY"
                    and receipt["service_now_instance"] == "none",
                    f"{width}px: {key} receipt invalid")
            require(receipt["distinct_incomplete_relationships"] == relation_count,
                    f"{width}px: {key} relationship union invalid")
        page.locator('[data-scenario="baseline"]').click()
        require(page.locator("#overall-status").inner_text() == "PASS",
                f"{width}px: baseline did not restore")
        print(f"PASS {width}px: CMDB Trust Lab fixture decisions and mobile bounds")
    finally:
        page.close()



def check_mim_design_lab(browser, width):
    """Test synthetic MIM gate decisions and receipt, never ServiceNow execution."""
    url = (Path(__file__).resolve().parents[1] / "major-incident-implementation-lab.html").as_uri()
    page = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        require(page.locator("h1").count()==1 and page.locator("main").count()==1,
                f"{width}px: MIM page landmarks")
        require(page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 2"),
                f"{width}px: MIM page horizontal overflow")
        def check(expected):
            receipt=json.loads(page.locator("#readiness-receipt").inner_text())
            require(receipt["readiness_status"]==expected, f"{width}px: expected {expected}")
            require(receipt["evidence_class"]=="MOCK-ONLY"
                    and receipt["service_now_instance"] is None
                    and not receipt["platform_execution"] and not receipt["customer_approval"],
                    f"{width}px: MIM receipt unsafe classification")
            return receipt
        require(check("COMPLETE")["controls_completed"]==9,
                f"{width}px: initial MIM control count")
        page.locator('[data-fixture="authority"]').click()
        require(set(check("BLOCKED")["blocking_control_ids"])=={"declaration","roles"},
                f"{width}px: MIM authority blockers incorrect")
        page.locator('[data-fixture="integration"]').click()
        check("REVIEW")
        page.locator('[data-gate="entitlement"]').uncheck()
        check("BLOCKED")
        page.locator('[data-gate="entitlement"]').check()
        check("REVIEW")
        page.locator('[data-fixture="complete"]').click()
        check("COMPLETE")
        require(page.locator('[data-fixture="complete"]').get_attribute("aria-pressed")=="true",
                f"{width}px: MIM fixture not focus/selection accessible")
        print(f"PASS {width}px: MIM synthetic gates and receipt")
    finally:
        page.close()


def check_itsm_greenfield_sequencer(browser, width):
    """Exercise customer-neutral ITSM sequencing, blocking gates and honest receipts."""
    url = (Path(__file__).resolve().parents[1] / "itsm-greenfield-build-sequencer.html").as_uri()
    page = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        require(page.locator("h1").count() == 1 and page.locator("main").count() == 1,
                f"{width}px: ITSM sequencer page landmarks")
        require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: ITSM sequencer document overflow")
        require(page.locator("#modules button").count() == 9,
                f"{width}px: ITSM sequencer capability count")
        require(page.locator("#gate-list input").count() == 8,
                f"{width}px: ITSM sequencer control count")
        def receipt(expected_status, expected_fixture):
            data = json.loads(page.locator("#readiness-receipt").inner_text())
            require(data["readiness_status"] == expected_status and
                    data["fixture"] == expected_fixture and
                    data["evidence_class"] == "MOCK-ONLY" and
                    data["service_now_instance"] is None and
                    not data["dev_execution_verified"] and
                    not data["customer_approval"] and
                    not data["production_deployment_verified"] and
                    not data["release_identity_verified"],
                    f"{width}px: ITSM receipt missing trust boundary: {data}")
            return data
        require(receipt("MODEL COMPLETE", "baseline")["checked_controls"] == 8,
                f"{width}px: ITSM initial fixture incomplete")
        page.locator('[data-fixture="access"]').click()
        require(set(receipt("BLOCKED", "access")["blocking_gates"]) ==
                {"baseline", "requirements"}, f"{width}px: access blockers")
        page.locator('[data-fixture="evidence"]').click()
        require(set(receipt("BLOCKED", "evidence")["blocking_gates"]) ==
                {"tests", "release"}, f"{width}px: execution blockers")
        page.locator('#gate-list input[data-gate="tests"]').check()
        page.locator('#gate-list input[data-gate="release"]').check()
        require(receipt("REVIEW", "custom")["review_gates"] == ["handover"],
                f"{width}px: review gate incorrect")
        page.locator("#modules button").nth(6).click()
        require(receipt("REVIEW", "custom")["capability"] == "MIM",
                f"{width}px: MIM selection did not propagate to receipt")
        page.locator('[data-fixture="baseline"]').click()
        receipt("MODEL COMPLETE", "baseline")
        print(f"PASS {width}px: ITSM sequencer selection, synthetic blockers and provenance")
    finally:
        page.close()


def verify_png_pixels(blob, inside, outside):
    """Inspect browser-exported PNG without image packages or retaining a file."""
    import struct
    import zlib

    require(blob[:8] == bytes([137,80,78,71,13,10,26,10]), "export must be a PNG")
    pos, rgba, size, compressed, chunks = 8, None, None, bytearray(), []
    while pos + 12 <= len(blob):
        length = struct.unpack(">I", blob[pos:pos + 4])[0]
        kind = blob[pos + 4:pos + 8]
        content = blob[pos + 8:pos + 8 + length]
        chunks.append(kind)
        if kind == b"IHDR":
            width, height, depth, colour, *_ = struct.unpack(">IIBBBBB", content)
            require(depth == 8 and colour in (2, 6), "unsupported export PNG colour mode")
            rgba = 4 if colour == 6 else 3
            size = (width, height)
        elif kind == b"IDAT":
            compressed.extend(content)
        pos += length + 12
        if kind == b"IEND":
            break
    require(size == (80, 50), "export dimensions changed from source")
    require(not any(kind in (b"tEXt", b"iTXt", b"zTXt", b"eXIf") for kind in chunks),
            "source metadata must not survive canvas raster re-encoding")
    require(b"PRIVATE-DO-NOT-PUBLISH" not in blob, "source metadata leaked")
    raw = zlib.decompress(bytes(compressed))
    stride = size[0] * rgba
    rows, previous, index = [], bytearray(stride), 0
    for _ in range(size[1]):
        f = raw[index]
        scan = raw[index + 1:index + stride + 1]
        index += stride + 1
        row = bytearray(stride)
        for i, value in enumerate(scan):
            left = row[i - rgba] if i >= rgba else 0
            above = previous[i]
            upper_left = previous[i - rgba] if i >= rgba else 0
            if f == 0: predictor = 0
            elif f == 1: predictor = left
            elif f == 2: predictor = above
            elif f == 3: predictor = (left + above) // 2
            elif f == 4:
                p = left + above - upper_left
                distances = (abs(p - left), abs(p - above), abs(p - upper_left))
                predictor = (left, above, upper_left)[distances.index(min(distances))]
            else: raise AssertionError("unsupported PNG filter")
            row[i] = (value + predictor) & 255
        rows.append(row)
        previous = row
    def rgb(pos):
        x, y = pos
        return tuple(rows[y][x * rgba:x * rgba + 3])
    require(rgb(inside) == (0, 0, 0), "redacted source pixels survived the PNG export")
    require(rgb(outside) == (230, 65, 65), "unredacted synthetic pixels were changed")


def check_local_redaction_desk(browser, width):
    """End-to-end synthetic image redaction and metadata stripping; no real files."""
    import base64
    import struct
    import zlib

    url = (Path(__file__).resolve().parents[1] / "screenshot-redaction-desk.html").as_uri()
    page = browser.new_page(viewport={"width": width, "height": 900},
                            reduced_motion="reduce", accept_downloads=True)
    remote = []
    page.on("request", lambda req: remote.append(req.url) if req.url.startswith(("http:", "https:")) else None)
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        require(page.locator("h1").count() == 1 and page.locator("main").count() == 1,
                f"{width}px: local redaction page landmarks")
        require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: redaction page horizontal overflow")
        require(page.locator("#export-png").is_disabled(), "export should start locked")
        fixture = page.evaluate("""() => {
            const c=document.createElement('canvas');c.width=80;c.height=50;
            const x=c.getContext('2d');x.fillStyle='#e64141';x.fillRect(0,0,80,50);
            return c.toDataURL('image/png').split(',')[1];
        }""")
        source = base64.b64decode(fixture)
        # Insert an explicit source-only PNG text chunk to prove it is excluded.
        payload = b"source" + bytes([0]) + b"PRIVATE-DO-NOT-PUBLISH"
        text_chunk = (struct.pack(">I",len(payload)) + b"tEXt" + payload
                      + struct.pack(">I",zlib.crc32(b"tEXt" + payload)))
        source = source[:33] + text_chunk + source[33:]
        page.locator("#source-file").set_input_files(
            {"name":"private-synthetic-fixture.png","mimeType":"image/png","buffer":source})
        page.wait_for_function("() => document.getElementById('image-size').textContent === '80 × 50'", timeout=10000)
        require(page.locator("#export-png").is_disabled(), "export without redactions permitted")
        page.locator("#rect-w").fill("50")
        page.locator("#rect-h").fill("50")
        page.locator("#add-rect").click()
        require(page.locator("#area-count").inner_text()=="1", "keyboard rectangle missing")
        require(page.locator("#export-png").is_disabled(), "export without visual acknowledgement permitted")
        page.locator("#reviewed").check()
        require(page.locator("#export-png").is_enabled(), "acknowledged export remains locked")
        page.locator("#undo-rect").click()
        require(page.locator("#reviewed").is_disabled() and page.locator("#export-png").is_disabled(),
                "undo did not revoke review")
        # Pointer interaction independently exercises pixel coordinates.
        page.evaluate("""() => { window.__redactionEvents=[]; const c=document.getElementById("preview"); ["pointerdown","pointermove","pointerup","pointercancel"].forEach(t=>c.addEventListener(t,e=>window.__redactionEvents.push(t+":"+e.button))); }""")
        page.locator("#preview").scroll_into_view_if_needed()
        bounds = page.locator("#preview").bounding_box()
        require(bounds is not None, "canvas is not visible")
        page.mouse.move(bounds["x"]+5,bounds["y"]+5)
        page.mouse.down()
        page.mouse.move(bounds["x"]+35,bounds["y"]+30,steps=5)
        page.mouse.up()
        require(page.locator("#area-count").inner_text()=="1", "pointer rectangle not registered: " + str(page.evaluate("() => ({events:window.__redactionEvents,status:document.getElementById('status').textContent,box:document.getElementById('preview').getBoundingClientRect().toJSON()})")) )
        page.locator("#reviewed").check()
        with page.expect_download(timeout=10000) as event:
            page.locator("#export-png").click()
        download=event.value
        require(download.suggested_filename=="workbench-redacted-review.png",
                "private input filename leaked into output")
        from pathlib import Path as _Path
        exported=_Path(download.path()).read_bytes()  # Chromium's temporary file, not repository.
        verify_png_pixels(exported,(10,10),(70,40))
        import hashlib
        digest=hashlib.sha256(exported).hexdigest()
        page.wait_for_function(
            "() => document.getElementById('export-receipt').disabled === false",
            timeout=10000
        )
        require(page.locator("#export-sha256").inner_text() == digest,
                f"{width}px: displayed SHA-256 does not match exported PNG bytes")
        with page.expect_download(timeout=10000) as receipt_event:
            page.locator("#export-receipt").click()
        receipt_download=receipt_event.value
        require(receipt_download.suggested_filename=="workbench-redacted-review.receipt.json",
                "unexpected redaction receipt download filename")
        receipt=json.loads(_Path(receipt_download.path()).read_text())
        require(receipt["sha256"]==digest and
                receipt["dimensions_px"]=={"width":80,"height":50} and
                receipt["redaction_area_count"]==1 and
                receipt["publication_status"]=="HOLD" and
                receipt["publication_approved"] is False and
                receipt["service_now_dev_verified"] is False and
                receipt["service_now_production_verified"] is False and
                receipt["independent_export_review"]=="REQUIRED",
                f"{width}px: receipt hash or publication guard invalid")
        require("private-synthetic-fixture" not in json.dumps(receipt) and
                "PRIVATE-DO-NOT-PUBLISH" not in json.dumps(receipt),
                f"{width}px: private source detail leaked into receipt")
        # Editing a mask invalidates the old digest and receipt.
        page.locator("#add-rect").click()
        require(page.locator("#export-receipt").is_disabled() and
                page.locator("#export-sha256").inner_text()=="Not generated" and
                page.locator("#reviewed").is_checked() is False,
                f"{width}px: old receipt remained valid after mask revision")
        require(not remote, f"{width}px: local tool made remote requests: {remote}")
        print(f"PASS {width}px: local image privacy, keyboard/pointer masking, export bytes and metadata")
    finally:
        page.close()

def check_screenshot_receipt_verifier(browser, width):
    """Verify PNG/receipt binding and publication HOLD with synthetic data only."""
    import base64
    import hashlib
    page = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
    remote=[]
    page.on("request", lambda req: remote.append(req.url)
            if req.url.startswith(("http:", "https:")) else None)
    url=(Path(__file__).resolve().parents[1] / "screenshot-receipt-verifier.html").as_uri()
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        require(page.locator("h1").count()==1 and page.locator("main").count()==1,
                f"{width}px: receipt verifier landmarks")
        require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: receipt verifier horizontal overflow")
        require(page.locator("#verify").is_disabled(), "verification enabled without two files")
        b64=page.evaluate("""() => {
            const c=document.createElement('canvas');c.width=80;c.height=50;
            const ctx=c.getContext('2d');ctx.fillStyle='#000';ctx.fillRect(0,0,40,30);
            ctx.fillStyle='#72aacc';ctx.fillRect(40,0,40,50);
            return c.toDataURL('image/png').split(',')[1];
        }""")
        data=base64.b64decode(b64)
        receipt={
            "schema":"servicenow-portfolio-redacted-image-receipt/v1",
            "exported_file":"workbench-redacted-review.png",
            "sha256":hashlib.sha256(data).hexdigest(),
            "dimensions_px":{"width":80,"height":50},
            "redaction_area_count":1,
            "generated_utc":"2026-11-12T00:00:00.000Z",
            "evidence_class":"SOURCE-ONLY TOOL OUTPUT",
            "publication_status":"HOLD","publication_approved":False,
            "service_now_dev_verified":False,"service_now_production_verified":False,
            "independent_export_review":"REQUIRED",
            "warning":"A digest proves only the identity of exported bytes. This receipt is not a confidentiality assessment, publication approval or ServiceNow runtime verification."
        }
        page.locator("#png-file").set_input_files(
            {"name":"redacted-synthetic.png","mimeType":"image/png","buffer":data})
        require(page.locator("#verify").is_disabled(), "verification enabled without receipt")
        def load_receipt(record):
            page.locator("#receipt-file").set_input_files(
                {"name":"review.receipt.json","mimeType":"application/json",
                 "buffer":json.dumps(record).encode("utf-8")})
        load_receipt(receipt)
        page.locator("#verify").click()
        page.wait_for_function("""() => document.getElementById('status').dataset.kind !== 'pending'""")
        require(page.locator("#status").get_attribute("data-kind")=="match",
                f"{width}px: synthetic receipt did not match")
        require(page.locator("#actual-digest").inner_text()==receipt["sha256"],
                f"{width}px: verifier did not hash actual PNG bytes")
        require("HOLD" in page.locator("#publication-state").inner_text(),
                f"{width}px: publication HOLD not displayed")
        # Current exporter contract: the warning is mandatory, not cosmetic.
        def reject_raw_receipt(raw, expected):
            page.locator("#receipt-file").set_input_files(
                {"name":"review.receipt.json","mimeType":"application/json",
                 "buffer":raw.encode("utf-8")})
            page.locator("#verify").click()
            page.wait_for_function("""() => document.getElementById('status').dataset.kind !== 'pending'""")
            require(page.locator("#status").get_attribute("data-kind")=="fail"
                    and expected in page.locator("#explanation").inner_text(),
                    f"{width}px: receipt validation did not reject {expected}")
            require(page.locator("#expected-digest").inner_text()=="Not checked",
                    f"{width}px: unvalidated receipt digest displayed")
        missing={k:v for k,v in receipt.items() if k!="warning"}
        reject_raw_receipt(json.dumps(missing), "Unexpected or missing receipt fields")
        reject_raw_receipt(json.dumps({**receipt,"warning":"Approved for publication"}), "Receipt warning")
        reject_raw_receipt(json.dumps(receipt)[:-1]+', "publication_approved": false}', "Duplicate JSON member")
        nested=json.dumps(receipt).replace('"width": 80', '"width": 80, "width": 80', 1)
        reject_raw_receipt(nested, "Duplicate JSON member")
        load_receipt(receipt)
        page.locator("#verify").click()
        page.wait_for_function("""() => document.getElementById('status').dataset.kind !== 'pending'""")
        require(page.locator("#status").get_attribute("data-kind")=="match",
                f"{width}px: valid receipt did not recover after malformed inputs")
        # A forged receipt can match altered image bytes: CRC must still catch corruption.
        import struct
        import zlib
        corrupted=bytearray(data)
        offset=8
        while offset+12<=len(corrupted):
            length=struct.unpack(">I",corrupted[offset:offset+4])[0]
            if corrupted[offset+4:offset+8]==b"IDAT":
                require(length>0, "synthetic fixture has no compressed image payload")
                corrupted[offset+8]^=1
                break
            offset+=length+12
        else:
            raise AssertionError("synthetic fixture missing IDAT")
        def load_image(blob):
            page.locator("#png-file").set_input_files(
                {"name":"local-synthetic.png","mimeType":"image/png","buffer":blob})
        load_image(bytes(corrupted))
        load_receipt({**receipt,"sha256":hashlib.sha256(corrupted).hexdigest()})
        page.locator("#verify").click()
        page.wait_for_function("""() => document.getElementById('status').dataset.kind !== 'pending'""")
        require(page.locator("#status").get_attribute("data-kind")=="fail"
                and "CRC mismatch" in page.locator("#explanation").inner_text(),
                f"{width}px: CRC-invalid PNG passed with matching receipt hash")
        # Inject a valid-CRC metadata chunk: must fail even with a matching digest.
        metadata=b"source\x00PRIVATE-DO-NOT-PUBLISH"
        ancillary=(struct.pack(">I",len(metadata))+b"tEXt"+metadata+
                   struct.pack(">I",zlib.crc32(b"tEXt"+metadata)))
        with_metadata=data[:33]+ancillary+data[33:]
        load_image(with_metadata)
        load_receipt({**receipt,"sha256":hashlib.sha256(with_metadata).hexdigest()})
        page.locator("#verify").click()
        page.wait_for_function("""() => document.getElementById('status').dataset.kind !== 'pending'""")
        require(page.locator("#status").get_attribute("data-kind")=="fail"
                and "Unexpected PNG metadata" in page.locator("#explanation").inner_text(),
                f"{width}px: embedded private metadata accepted")
        load_image(data)
        load_receipt(receipt)
        page.locator("#verify").click()
        page.wait_for_function("""() => document.getElementById('status').dataset.kind !== 'pending'""")
        require(page.locator("#status").get_attribute("data-kind")=="match",
                f"{width}px: restoring original PNG/receipt did not recover")
        forged={**receipt,"sha256":"0"*64}
        load_receipt(forged)
        require(page.locator("#actual-digest").inner_text()=="Not calculated",
                "changing receipt did not invalidate prior match")
        page.locator("#verify").click()
        page.wait_for_function("""() => document.getElementById('status').dataset.kind !== 'pending'""")
        require(page.locator("#status").get_attribute("data-kind")=="fail"
                and "mismatch" in page.locator("#explanation").inner_text().lower(),
                f"{width}px: altered hash incorrectly accepted")
        unsafe={**receipt,"publication_approved":True}
        load_receipt(unsafe)
        page.locator("#verify").click()
        page.wait_for_function("""() => document.getElementById('status').dataset.kind !== 'pending'""")
        require(page.locator("#status").get_attribute("data-kind")=="fail",
                f"{width}px: unsafe approval claim accepted")
        wrong={**receipt,"dimensions_px":{"width":81,"height":50}}
        load_receipt(wrong)
        page.locator("#verify").click()
        page.wait_for_function("""() => document.getElementById('status').dataset.kind !== 'pending'""")
        require(page.locator("#status").get_attribute("data-kind")=="fail",
                f"{width}px: incorrect dimensions accepted")
        require(not remote, f"{width}px: verifier made external requests: {remote}")
        print(f"PASS {width}px: local receipt CRC, safe chunks, SHA-256 binding, HOLD and dimensions")
    finally:
        page.close()



def check_reviewed_evidence_gallery(browser, width):
    """Review-source cards are safe, labelled and responsive without publishing image bytes."""
    url = (Path(__file__).resolve().parents[1] / "visual-evidence.html").as_uri()
    page = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        require(page.locator('article[data-review-id]').count() == 8,
                f"{width}px: eight inspected evidence records not visible")
        require(page.locator('article[data-evidence-id]').count() == 10,
                f"{width}px: ten separate candidate placeholders altered")
        require(page.locator("img").count() == 0,
                f"{width}px: private or unapproved image embedded")
        for record, expected_class in (("RV-05", "mock-only"), ("RV-06", "mock-only"),
                                       ("RV-07", "source-only"), ("RV-08", "source-document")):
            card = page.locator(f'article[data-review-id="{record}"]')
            require(card.get_attribute("data-source-class") == expected_class,
                    f"{width}px: {record} incorrect evidence classification")
            require("HOLD" in card.inner_text()
                    and "Not established" in card.inner_text(),
                    f"{width}px: {record} missing review and publication boundary")
        require(page.evaluate(
            "() => document.documentElement.scrollWidth <= window.innerWidth + 2"
        ), f"{width}px: evidence gallery overflows screen")
        # The inspected sample is a separate, usable review registry, not an image gallery.
        require(page.locator("#review-count").inner_text() == "8 of 8 inspected reviews shown",
                f"{width}px: reviewed sample initial count incorrect")
        page.locator('[data-review-filter="diagnostic"]').click()
        require(page.locator("#review-count").inner_text() == "3 of 8 inspected reviews shown",
                f"{width}px: Diagnostic filter incorrect")
        page.locator("#review-search").fill("MIM")
        require(page.locator("#review-count").inner_text() == "1 of 8 inspected reviews shown",
                f"{width}px: Diagnostic/MIM search incorrect")
        require(page.locator('article[data-review-id="RV-05"]').is_visible(),
                f"{width}px: inspected Diagnostic MIM record missing")
        require(not page.locator('article[data-review-id="RV-06"]').is_visible(),
                f"{width}px: Delivery review incorrectly returned in Diagnostic filter")
        with page.expect_download() as transfer:
            page.locator("#export-reviewed").click()
        csv = transfer.value.path().read_text(encoding="utf-8-sig")
        require("RV-05" in csv and "RV-06" not in csv and "publication_decision" in csv
                and "HOLD" in csv and "not_established" in csv,
                f"{width}px: exported reviewed register ignores filter or loses HOLD")
        require("drive.google.com" not in csv and "servicenow-portfolio-control" not in csv,
                f"{width}px: restricted material leaked into exported review CSV")
        page.evaluate("() => { window.print = () => { window.__reviewPrintMarked = document.body.classList.contains('review-print') } }")
        page.locator("#print-reviewed").click()
        require(page.evaluate("() => window.__reviewPrintMarked === true"),
                f"{width}px: reviewed print mode not activated")
        page.evaluate("() => window.dispatchEvent(new Event('afterprint'))")
        require(not page.locator("body").evaluate("(el) => el.classList.contains('review-print')"),
                f"{width}px: print-only state was not cleared")
        page.locator("#clear-reviews").click()
        require(page.locator("#review-count").inner_text() == "8 of 8 inspected reviews shown",
                f"{width}px: reviewed reset failed")
        page.goto(url + "?reviewGroup=delivery&reviewq=scope", wait_until="domcontentloaded")
        require(page.locator("#review-count").inner_text() == "1 of 8 inspected reviews shown"
                and page.locator('article[data-review-id="RV-06"]').is_visible(),
                f"{width}px: bookmarked reviewed search not restored")
        require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: reviewed filter controls create horizontal overflow")
        print(f"PASS {width}px: eight evidence reviews, strict HOLD, no image publication")
    finally:
        page.close()



def check_verification_ledger(browser, width):
    """Browser-test the JSON-driven ledger via loopback HTTP (file:// fetch is blocked)."""
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread

    root = Path(__file__).resolve().parents[1]
    items = json.loads((root / "evidence/public-verification-register.json").read_text(encoding="utf-8"))["items"]
    expected_count = len(items)
    expected_mock = sum(item["classification"] == "mock-only" for item in items)

    class QuietHandler(SimpleHTTPRequestHandler):
        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(QuietHandler, directory=str(root))
    )
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    page = browser.new_page(
        viewport={"width": width, "height": 900},
        reduced_motion="reduce",
    )
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/verification-ledger.html"
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_function(
            f"() => document.querySelectorAll('#records .card').length === {expected_count}",
            timeout=12000,
        )
        require(page.locator("#count").inner_text() == f"{expected_count} of {expected_count} evidence claims shown",
                f"{width}px: claim manifest did not hydrate")
        require(page.locator("#total").inner_text() == str(expected_count),
                f"{width}px: headline claim count out of sync")
        require(page.locator("#mock").inner_text() == str(expected_mock),
                f"{width}px: synthetic classification count out of sync")
        require(page.locator("#load-error").is_hidden(),
                f"{width}px: ledger failed to load public JSON")
        page.locator('[data-filter="mock-only"]').click()
        require(page.locator("#count").inner_text() == f"{expected_mock} of {expected_count} evidence claims shown",
                f"{width}px: mock filter is incorrect")
        page.locator("#reset").click()
        page.locator("#search").fill("CRC-32")
        require(page.locator("#count").inner_text() == f"1 of {expected_count} evidence claims shown",
                f"{width}px: evidence search did not isolate receipt verifier")
        require(page.locator("#claim-receipt-verifier").is_visible(),
                f"{width}px: expected verifier claim is not visible")
        page.locator("#reset").click()
        require(page.locator("#count").inner_text() == f"{expected_count} of {expected_count} evidence claims shown",
                f"{width}px: reset did not restore claims")
        require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: evidence ledger overflows the viewport")
        require(page.locator("img").count() == 0,
                f"{width}px: unapproved screenshot/image embedded in ledger")
        print(f"PASS {width}px: JSON evidence hydration, mock filter, search and privacy")
    finally:
        page.close()
        server.shutdown()
        server.server_close()
        worker.join(timeout=3)



def check_review_packet(browser, width):
    """Exercise privacy-preserving owner-side handoff; every export stays HOLD."""
    url = (Path(__file__).resolve().parents[1] / "screenshot-review-packet.html").as_uri()
    page = browser.new_page(
        viewport={"width": width, "height": 900},
        accept_downloads=True,
        reduced_motion="reduce",
    )
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        require(page.locator("#gate-count").inner_text() == "0 of 8 gates marked",
                f"{width}px: handoff should start with no affirmative controls")
        require("HOLD" in page.locator("#gate-status").inner_text(),
                f"{width}px: handoff must begin on HOLD")
        require(page.locator("img").count() == 0,
                f"{width}px: review packet must not expose private imagery")
        require(page.evaluate(
            "() => document.documentElement.scrollWidth <= innerWidth + 2"
        ), f"{width}px: review packet overflows viewport")
        page.locator("#review-id").select_option("RV-05")
        require("MOCK-ONLY" in page.locator("#review-class").inner_text(),
                f"{width}px: synthetic screenshot context was not classified")
        require(page.locator("#review-link").get_attribute("href").endswith("#review-rv-05"),
                f"{width}px: public cross-reference broken")
        gates = page.locator("input[data-gate]")
        require(gates.count() == 8, f"{width}px: missing publication controls")
        for i in range(8):
            gates.nth(i).check()
        require(page.locator("#gate-count").inner_text() == "8 of 8 gates marked",
                f"{width}px: checklist progress is inaccurate")
        require(page.locator("#gate-status").inner_text() == "REVIEW-READY · HOLD",
                f"{width}px: completion must never mean approved")
        preview = json.loads(page.locator("#packet-preview").text_content())
        require(preview["publication_status"] == "HOLD"
                and preview["public_release_authorised"] is False
                and preview["production_verified"] is False
                and preview["service_now_dev_verified"] is False
                and preview["public_review_id"] == "RV-05"
                and preview["completed_gates"] == 8,
                f"{width}px: review packet claims unsupported approval")
        with page.expect_download() as transfer:
            page.locator("#download-packet").click()
        exported = json.loads(transfer.value.path().read_text(encoding="utf-8"))
        require(exported["publication_status"] == "HOLD"
                and exported["public_release_authorised"] is False
                and exported["public_review_id"] == "RV-05",
                f"{width}px: downloaded packet bypasses hold policy")
        require(not any(k in exported for k in
                ("reviewer_name", "private_url", "original_hash", "image_bytes")),
                f"{width}px: downloaded packet contains private fields")
        page.locator("#review-id").select_option("RV-06")
        require(page.locator("#gate-count").inner_text() == "0 of 8 gates marked",
                f"{width}px: changing candidate must clear all prior checks")
        page.locator("input[data-gate=rights]").check()
        page.locator("#reset-packet").click()
        require(page.locator("#gate-count").inner_text() == "0 of 8 gates marked",
                f"{width}px: reset fails to clear rights attestation")
        print(f"PASS {width}px: review packet gates, HOLD-only export, candidate reset and privacy")
    finally:
        page.close()



def check_cmdb_source_onboarding_lab(browser, width):
    """Prove the synthetic CMDB ingestion design gate cannot assert native acceptance."""
    url = (Path(__file__).resolve().parents[1] / "cmdb-source-onboarding-lab.html").as_uri()
    page = browser.new_page(
        viewport={"width": width, "height": 900},
        accept_downloads=True,
        reduced_motion="reduce",
    )
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        require(page.locator("#gate-count").inner_text() == "0 of 6 reviews marked",
                f"{width}px: source review starts with a positive attestation")
        require("HOLD" in page.locator("#gate-status").inner_text(),
                f"{width}px: synthetic review starts as approved")
        require(page.locator("img").count() == 0,
                f"{width}px: unapproved Workbench capture published")
        require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: onboarding lab overflows viewport")

        checks = page.locator("input[data-gate]")
        require(checks.count() == 6, f"{width}px: six design controls not available")
        for i in range(6):
            checks.nth(i).check()
        require(page.locator("#gate-count").inner_text() == "6 of 6 reviews marked",
                f"{width}px: checklist count wrong")
        require("native simulation required" in page.locator("#gate-status").inner_text(),
                f"{width}px: design completion implies native acceptance")
        data = json.loads(page.locator("#receipt-preview").text_content())
        require(data["decision"] == "READY_FOR_NATIVE_SIMULATION_NOT_APPROVED"
                and data["approval_granted"] is False
                and data["servicenow_dev_verified"] is False
                and data["production_verified"] is False
                and data["actual_ire_response"] is None,
                f"{width}px: optimistic receipt claims unsupported execution")

        with page.expect_download() as transfer:
            page.locator("#download-receipt").click()
        exported = json.loads(transfer.value.path().read_text(encoding="utf-8"))
        require(exported == data and exported["assessment_classification"] == "MOCK-ONLY",
                f"{width}px: exported receipt diverges from safe preview")

        page.locator("#scenario-select").select_option("collision")
        require(page.locator("#gate-count").inner_text() == "0 of 6 reviews marked",
                f"{width}px: scenario change retained prior approvals")
        for i in range(6):
            checks.nth(i).check()
        require("BLOCK" in page.locator("#gate-status").inner_text()
                and json.loads(page.locator("#receipt-preview").text_content())["decision"]
                    == "BLOCKED_DESIGN_INPUT",
                f"{width}px: bad identity became accepted by checkbox completion")
        page.locator("#scenario-select").select_option("attributes")
        require(page.locator("#gate-count").inner_text() == "0 of 6 reviews marked",
                f"{width}px: attribute conflict inherited previous checks")
        page.locator("#reset-review").click()
        require("HOLD" not in page.locator("#gate-status").inner_text()
                or "BLOCK" in page.locator("#gate-status").inner_text(),
                f"{width}px: conflict scenario incorrectly promoted after reset")
        require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: scenario cards overflow mobile viewport")
        print(f"PASS {width}px: safe synthetic IRE readiness, conflict blocks, JSON receipt")
    finally:
        page.close()



def check_ki_acceptance_matrix(browser, width):
    """Exercise 45 source module filters and strict synthetic HOLD-only export."""
    page = browser.new_page(viewport={"width": width, "height": 900},
                            accept_downloads=True, reduced_motion="reduce")
    try:
        page.goto((Path(__file__).resolve().parents[1] /
                   "knowledge-intelligence-acceptance-matrix.html").as_uri(),
                  wait_until="domcontentloaded", timeout=30000)
        require(page.locator("h1").count() == 1 and page.locator("main").count() == 1,
                f"{width}px: KI case study landmarks")
        require(page.locator("tr.module").count() == 45,
                f"{width}px: KI 45-module source count missing")
        require(page.locator("#gate-list input").count() == 8,
                f"{width}px: KI 8 gates missing")
        require(page.evaluate(
            "() => document.documentElement.scrollWidth <= innerWidth + 2"
        ), f"{width}px: KI mobile layout overflows")
        page.locator("#module-search").fill("Identification and reconciliation")
        require(page.locator("tr.module:visible").count() == 1,
                f"{width}px: KI text filter returned wrong result")
        page.locator("#reset-filter").click()
        page.locator("#pack-filter").select_option("CMDB & CSDM")
        require(page.locator("tr.module:visible").count() == 3,
                f"{width}px: KI CMDB modules should be 3")
        page.locator("#reset-filter").click()
        require(page.locator("tr.module:visible").count() == 45,
                f"{width}px: KI filter reset retained hidden modules")

        def receipt():
            value = json.loads(page.locator("#readiness-receipt").inner_text())
            require(value["evidence_class"] == "MOCK-ONLY"
                    and value["source_taxonomy_class"] == "SOURCE-ONLY"
                    and value["service_now_instance"] is None
                    and value["approval_status"] == "HOLD"
                    and value["public_release_authorised"] is False
                    and value["dev_execution_verified"] is False
                    and value["production_deployment_verified"] is False
                    and value["collector_execution_verified"] is False,
                    f"{width}px: KI receipt wrongly claims verification")
            return value

        require(receipt()["checks_marked"] == 0
                and "HOLD" in page.locator("#readiness-status").inner_text(),
                f"{width}px: KI initial fixture should be unreviewed")
        page.locator('[data-fixture="access"]').click()
        require(receipt()["pending_control_ids"] == ["access"]
                and "HOLD" in page.locator("#readiness-status").inner_text(),
                f"{width}px: KI missing access permission was accepted")
        page.locator('[data-fixture="unavailable"]').click()
        require("NOT ASSESSED" in receipt()["assessment_status"],
                f"{width}px: KI missing product table became healthy")
        page.locator('[data-fixture="draft"]').click()
        require(receipt()["checks_marked"] == 8
                and receipt()["assessment_status"] == "REVIEW-READY · HOLD",
                f"{width}px: KI complete synthetic review promoted to approval")
        page.locator('#gate-list input[data-gate="approval"]').uncheck()
        require(receipt()["checks_marked"] == 7
                and "HOLD" in receipt()["assessment_status"],
                f"{width}px: KI manual edit did not invalidate review readiness")
        with page.expect_download() as transfer:
            page.locator("#download-packet").click()
        exported = json.loads(transfer.value.path().read_text(encoding="utf-8"))
        require(exported == receipt() and exported["approval_status"] == "HOLD",
                f"{width}px: KI exported review packet differs from safe state")
        print(f"PASS {width}px: KI 45-module source taxonomy and synthetic HOLD gates")
    finally:
        page.close()


def check_diagnostic_coverage_explorer(browser, width):
    """Verify local-only source catalogue filtering and HOLD receipt."""
    page = browser.new_page(viewport={"width": width, "height": 900}, accept_downloads=True, reduced_motion="reduce")
    try:
        page.goto((Path(__file__).resolve().parents[1]/"diagnostic-coverage-explorer.html").as_uri(),
                  wait_until="domcontentloaded", timeout=30000)
        require(page.locator(".record").count() == 20, f"{width}px: coverage not 20")
        require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: diagnostic page overflows")
        page.locator("#search").fill("duplicate")
        require(page.locator(".record:visible").count() >= 1, f"{width}px: no duplicate results")
        page.locator("#reset").click()
        page.locator("#domain").select_option("CMDB & CSDM")
        require(page.locator(".record:visible").count() == 6, f"{width}px: wrong CMDB coverage count")
        page.locator("#reset").click()
        page.locator("#scenario").select_option("absent")
        sample = json.loads(page.locator("#receipt").inner_text())
        require(sample["decision"] == "NOT_ASSESSED" and sample["servicenow_dev_verified"] is False,
                f"{width}px: missing metric claimed healthy")
        page.locator("#scenario").select_option("sensitive")
        require(page.locator("#decision").inner_text() == "REJECT_UNSAFE_PAYLOAD",
                f"{width}px: unsafe case accepted")
        with page.expect_download() as transfer:
            page.locator("#download").click()
        exported = json.loads(transfer.value.path().read_text(encoding="utf-8"))
        require(exported["publication_status"] == "HOLD"
                and exported["public_release_authorised"] is False
                and exported["production_verified"] is False
                and exported["classification"] == "MOCK-ONLY",
                f"{width}px: unsupported acceptance in exported example")
        print(f"PASS {width}px: diagnostic coverage/filter/unsafe-data/HOLD contract")
    finally:
        page.close()



def check_portfolio_review_guide(browser, width):
    """Exercise three source-backed review routes; do not request external assets."""
    page = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
    outbound = []
    page.on("request", lambda request: outbound.append(request.url)
            if request.url.startswith(("http:", "https:")) else None)
    try:
        url = (Path(__file__).resolve().parents[1] / "portfolio-review-guide.html").as_uri()
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        require(page.locator("h1").count() == 1 and page.locator("main").count() == 1,
                f"{width}px: guide landmarks missing")
        require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: guide has horizontal overflow")
        require(page.locator('[data-route="recruiter"]').get_attribute("aria-pressed") == "true",
                f"{width}px: default review route incorrect")
        require(page.locator("#route-recruiter").is_visible()
                and not page.locator("#route-architect").is_visible(),
                f"{width}px: default route panel visibility incorrect")
        for route in ("architect", "assurance", "recruiter"):
            page.locator(f'[data-route="{route}"]').click()
            require(page.locator(f'[data-route="{route}"]').get_attribute("aria-pressed") == "true",
                    f"{width}px: selected review route lacks accessible state")
            require(page.locator(f"#route-{route}").is_visible(),
                    f"{width}px: selected route hidden")
            require(sum(1 for r in ("recruiter", "architect", "assurance")
                        if page.locator(f"#route-{r}").is_visible()) == 1,
                    f"{width}px: route panels overlap")
        # Four technical-review decisions are source-backed scenarios, not new native proof.
        design = page.locator("#technical-design-review")
        design_cards = design.locator("article.card")
        require(design.is_visible() and design_cards.count() == 4,
                f"{width}px: technical design review is missing or incomplete")
        require(design_cards.locator("h3").all_inner_texts() == [
                    "Keep the finding traceable.",
                    "Enforce the engagement boundary.",
                    "Fail closed when external access is absent.",
                    "Do not turn a missing test into a green gate."],
                f"{width}px: technical decision headings changed")
        require(all("Decision:" in card and "Acceptance:" in card
                    for card in design_cards.all_inner_texts()),
                f"{width}px: technical review lacks decision or acceptance criteria")
        require(design.locator("article.card a").evaluate_all(
                    "(links) => links.map(link => link.getAttribute('href'))") == [
                    "finding-to-release-handoff.html", "workbench-source-dev-gap-board.html",
                    "integration-contract-lab.html", "diagnostic-gate-closure-lab.html",
                    "entitlement-readiness.html"],
                f"{width}px: technical review evidence links changed")
        require(all(label in design.locator(".notice").inner_text()
                    for label in ("SOURCE-ONLY", "MOCK-ONLY", "NOT RUN / HOLD"))
                and design.locator("img").count() == 0,
                f"{width}px: technical review evidence boundary changed")
        page.locator('header a[href="#technical-design-review"]').click()
        page.wait_for_url("**/#technical-design-review" if url.endswith("/") else
                          "**/portfolio-review-guide.html#technical-design-review", timeout=12000)
        require(design.evaluate("(element) => element.matches(':target')")
                and page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: technical review navigation or responsive layout failed")
        # CMDB interview practice is a fictional acceptance design, never a native result.
        practice = page.locator("#cmdb-interview-practice")
        cards = practice.locator("article.card")
        require(practice.is_visible() and cards.count() == 5,
                f"{width}px: CMDB practice cards missing")
        require(cards.locator("h3").all_inner_texts() == [
                    "Two cloud sources create apparent duplicates.",
                    "A lower-authority feed overwrites trusted attributes.",
                    "Stale servers appear in service impact analysis.",
                    "A shared database appears on multiple service maps.",
                    "Make the result defensible."],
                f"{width}px: CMDB practice topics changed")
        require(all(all(label in card for label in ("Investigate:", "Design:", "Acceptance:"))
                    for card in cards.all_inner_texts()[:4]),
                f"{width}px: CMDB practice lacks explicit test criteria")
        require(practice.locator("article.card a").evaluate_all(
                    "(links) => links.map(link => link.getAttribute('href'))") == [
                    "cmdb-ire-assurance.html", "cmdb-ire-assurance.html#source-precedence-assurance",
                    "finding-to-release-handoff.html", "cmdb-ire-assurance.html#data-manager-policy-pilot",
                    "cmdb-ire-assurance.html#dictionary-debt-review", "cmdb-ire-assurance.html#service-impact-assurance",
                    "cmdb-ire-assurance.html#health-baseline-assurance",
                    "workbench-source-dev-gap-board.html",
                    "entitlement-readiness.html"],
                f"{width}px: CMDB practice links changed")
        require(all(label in practice.locator(".notice").inner_text()
                    for label in ("SOURCE-ONLY", "MOCK-ONLY", "NOT RUN / HOLD"))
                and practice.locator("img, iframe").count() == 0,
                f"{width}px: CMDB practice evidence boundary changed")
        page.locator('header a[href="#cmdb-interview-practice"]').click()
        page.wait_for_url("**/portfolio-review-guide.html#cmdb-interview-practice", timeout=12000)
        require(practice.evaluate("(element) => element.matches(':target')")
                and page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: CMDB practice navigation or responsive layout failed")
        # Asset-to-CI walkthrough is authored guidance, not an executed native fixture.
        asset_design = page.locator("#asset-ci-design-review")
        require(asset_design.is_visible() and asset_design.locator("article.card").count() == 4,
                f"{width}px: asset-to-CI design cards missing")
        fixtures = asset_design.locator("details[data-fixture]")
        require(fixtures.evaluate_all("(items) => items.map(item => item.dataset.fixture)")
                == ["replay", "collision", "missing", "authority"],
                f"{width}px: asset-to-CI fixture inventory changed")
        require(fixtures.locator("summary").count() == 4,
                f"{width}px: asset-to-CI controls missing")
        page.locator('header a[href="#asset-ci-design-review"]').click()
        page.wait_for_url("**/portfolio-review-guide.html#asset-ci-design-review", timeout=12000)
        require(asset_design.evaluate("(element) => element.matches(':target')"),
                f"{width}px: asset-to-CI navigation failed")
        for fixture in fixtures.all():
            require(not fixture.evaluate("(element) => element.open"),
                    f"{width}px: fixture must start collapsed")
            fixture.locator("summary").focus()
            page.keyboard.press("Enter")
            require(fixture.evaluate("(element) => element.open")
                    and all(label in fixture.inner_text()
                            for label in ("Input:", "Expected:", "Evidence:")),
                    f"{width}px: fixture keyboard interaction or evidence guidance failed")
            require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                    f"{width}px: asset-to-CI fixture overflows viewport")
            page.keyboard.press("Enter")
            require(not fixture.evaluate("(element) => element.open"),
                    f"{width}px: fixture did not collapse")
        require(all(label in asset_design.locator(".notice").inner_text()
                    for label in ("SOURCE-ONLY", "MOCK-ONLY", "NOT RUN / HOLD"))
                and asset_design.locator("img, iframe").count() == 0,
                f"{width}px: asset-to-CI evidence boundary changed")
        # Witnessed acceptance is a source-only walkthrough; never a native gate action.
        witness = page.locator("#witnessed-acceptance")
        require(witness.is_visible(), f"{width}px: witnessed acceptance section missing")
        cases = witness.locator("details[data-witness]")
        require(cases.evaluate_all("(items) => items.map(item => item.dataset.witness)")
                == ["target", "access", "release", "handover"],
                f"{width}px: witnessed acceptance case inventory changed")
        page.locator('header a[href="#witnessed-acceptance"]').click()
        page.wait_for_url("**/portfolio-review-guide.html#witnessed-acceptance", timeout=12000)
        require(witness.evaluate("(element) => element.matches(':target')"),
                f"{width}px: witnessed acceptance deep link failed")
        for case in cases.all():
            require(not case.evaluate("(element) => element.open"),
                    f"{width}px: witnessed case must start collapsed")
            case.locator("summary").focus()
            page.keyboard.press("Enter")
            require(case.evaluate("(element) => element.open")
                    and all(label in case.inner_text()
                            for label in ("Failure:", "Required proof:", "Disposition:", "HOLD")),
                    f"{width}px: witnessed case lost keyboard interaction or HOLD evidence")
            require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                    f"{width}px: witnessed case overflows viewport")
            page.keyboard.press("Enter")
            require(not case.evaluate("(element) => element.open"),
                    f"{width}px: witnessed case did not collapse")
        require(all(label in witness.locator(".notice").inner_text()
                    for label in ("SOURCE-ONLY", "MOCK-ONLY", "NOT RUN / HOLD", "No genuine screenshots approved"))
                and witness.locator("img, iframe, script, form, button, input").count() == 0,
                f"{width}px: witnessed acceptance evidence boundary changed")
        # Persona isolation fixtures are static policy examples, not actual native tests.
        role_lab = page.locator("#role-isolation-assurance")
        page.locator('header a[href="#role-isolation-assurance"]').click()
        page.wait_for_url("**/portfolio-review-guide.html#role-isolation-assurance", timeout=12000)
        require(role_lab.evaluate("(element) => element.matches(':target')"),
                f"{width}px: role isolation deep link failed")
        role_cases = role_lab.locator("details[data-role-case]")
        require(role_cases.evaluate_all("(items) => items.map(item => item.dataset.roleCase)")
                == ["own", "cross", "review", "norole", "ownerless"],
                f"{width}px: role case inventory changed")
        expected_role_proof = (
            ("ownership field", "independent post-state"),
            ("direct requests", "target value remains unchanged"),
            ("defined review action", "distinct audit identities"),
            ("all applicable entry points", "no restricted payload"),
            ("Fail closed", "unchanged ownership"),
        )
        for case, tokens in zip(role_cases.all(), expected_role_proof):
            require(not case.evaluate("(element) => element.open"),
                    f"{width}px: role case must start collapsed")
            case.locator("summary").focus()
            page.keyboard.press("Enter")
            require(case.evaluate("(element) => element.open")
                    and all(label.lower() in case.inner_text().lower()
                            for label in ("Fixture:", "Expected:", "Proof:", *tokens)),
                    f"{width}px: role case lost keyboard access or expected security proof")
            require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                    f"{width}px: role case overflows viewport")
            page.keyboard.press("Enter")
            require(not case.evaluate("(element) => element.open"),
                    f"{width}px: role case did not collapse")
        require(role_lab.locator("#role-evidence-checklist").count() == 1
                and all(label in role_lab.inner_text()
                        for label in ("SOURCE-ONLY", "MOCK-ONLY", "NOT RUN / HOLD",
                                      "Zero new DEV-VERIFIED", "PRODUCTION-VERIFIED",
                                      "ATF rollback is not evidence"))
                and role_lab.locator("img, iframe, script, form, button, input").count() == 0,
                f"{width}px: role isolation evidence or no-native-execution boundary changed")
        gallery = page.locator("#source-observations")
        expected_groups = (
            ("Six reviewed UI capture observations", ("01", "02", "03", "05", "06", "07")),
            ("Two supporting document observations", ("04", "08")),
        )
        expected_class = {
            "01": "source-only", "02": "source-only", "03": "mock-only",
            "04": "source-document", "05": "mock-only", "06": "mock-only",
            "07": "source-only", "08": "source-document",
        }
        require(gallery.locator(".sample").count() == 8 and gallery.locator("img").count() == 0,
                f"{width}px: eight withheld descriptions or no-image boundary lost")
        # The filter changes visibility only; publication and record identities stay fixed.
        filter_status = gallery.locator("#evidence-filter-status")
        for kind, expected_ids in (
            ("source-only", {"RV-01", "RV-02", "RV-07"}),
            ("mock-only", {"RV-03", "RV-05", "RV-06"}),
            ("source-document", {"RV-04", "RV-08"}),
            ("all", {f"RV-{i:02d}" for i in range(1, 9)}),
        ):
            control = gallery.locator(f'button[data-evidence-filter="{kind}"]')
            control.focus()
            page.keyboard.press("Enter")
            visible = gallery.locator(".sample:visible")
            require(set(visible.locator(".symbol").all_inner_texts()) == expected_ids,
                    f"{width}px: filter {kind} hides or reveals the wrong record")
            require(filter_status.inner_text() == f"{len(expected_ids)} of 8 records shown · original images remain HOLD.",
                    f"{width}px: evidence filter status is inaccurate")
            require(gallery.locator("#evidence-share-link").get_attribute("href")
                    == f"portfolio-review-guide.html?evidence={kind}#source-observations",
                    f"{width}px: share URL does not match the selected public category")
            require(control.get_attribute("aria-pressed") == "true"
                    and gallery.locator('button[data-evidence-filter][aria-pressed="true"]').count() == 1,
                    f"{width}px: filter selection accessibility contract lost")
            require(gallery.locator(".evidence-group:visible").count() == (2 if kind == "all" else 1),
                    f"{width}px: empty evidence group is displayed")
            require(all("HOLD" in card for card in visible.all_inner_texts()),
                    f"{width}px: evidence filter changed a publication boundary")
            require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                    f"{width}px: evidence filter overflows viewport")
        gallery.locator('button[data-evidence-filter="source-document"]').click()
        page.emulate_media(media="print")
        require(gallery.locator(".sample:visible").count() == 8
                and gallery.locator("#evidence-filter").is_hidden()
                and gallery.locator("#evidence-share").is_hidden(),
                f"{width}px: printed gallery must include all eight records, without controls")
        page.emulate_media(media="screen")
        require(gallery.locator(".sample:visible").count() == 2,
                f"{width}px: print preview must not change the selected filter")
        # Sharing is a local, allowlisted view selector, never an approval input.
        gallery.locator("#evidence-share-link").click()
        page.wait_for_url("**/portfolio-review-guide.html?evidence=source-document#source-observations", timeout=12000)
        require(set(gallery.locator(".sample:visible .symbol").all_inner_texts()) == {"RV-04", "RV-08"},
                f"{width}px: shared document view did not reopen correctly")
        for query, expected in (
            ("evidence=source-only", {"RV-01", "RV-02", "RV-07"}),
            ("evidence=mock-only", {"RV-03", "RV-05", "RV-06"}),
            ("evidence=all", {f"RV-{i:02d}" for i in range(1, 9)}),
            ("evidence=source-only&evidence=mock-only", {f"RV-{i:02d}" for i in range(1, 9)}),
            ("evidence=source-only&evidence=source-only", {f"RV-{i:02d}" for i in range(1, 9)}),
            ("evidence=approved", {f"RV-{i:02d}" for i in range(1, 9)}),
            ("evidence=mock-only&publication=approved", {"RV-03", "RV-05", "RV-06"}),
        ):
            page.goto(url + "?" + query + "#source-observations", wait_until="domcontentloaded")
            visible = gallery.locator(".sample:visible")
            require(set(visible.locator(".symbol").all_inner_texts()) == expected
                    and all("HOLD" in card for card in visible.all_inner_texts()),
                    f"{width}px: unsafe or incorrect shared evidence selection")
            expected_kind = ("source-only" if expected == {"RV-01", "RV-02", "RV-07"}
                             else "mock-only" if expected == {"RV-03", "RV-05", "RV-06"}
                             else "all")
            require(gallery.locator("#evidence-share-link").get_attribute("href")
                    == f"portfolio-review-guide.html?evidence={expected_kind}#source-observations",
                    f"{width}px: share link reflected non-allowlisted URL state")
        gallery.locator('button[data-evidence-filter="all"]').click()
        for label, ids in expected_groups:
            group = gallery.locator(f'[aria-label="{label}"]')
            require(group.locator(".sample").count() == len(ids),
                    f"{width}px: incorrect evidence group {label}")
            for i, evidence_id in enumerate(ids):
                card = group.locator(".sample").nth(i)
                href = f"visual-evidence.html#review-rv-{evidence_id}"
                require(card.locator(".symbol").inner_text() == f"RV-{evidence_id}"
                        and card.locator("a").count() == 1
                        and card.locator("a").get_attribute("href") == href
                        and "HOLD" in card.inner_text(),
                        f"{width}px: incorrect card/link/HOLD for RV-{evidence_id}")
                require(("NOT A SCREENSHOT" in card.inner_text()) == (evidence_id in ("04", "08")),
                        f"{width}px: document versus UI evidence classification lost")
                card.locator("a").click()
                page.wait_for_url(f"**/{href}", timeout=12000)
                record = page.locator(f"#review-rv-{evidence_id}")
                require(record.is_visible()
                        and record.get_attribute("data-review-id") == f"RV-{evidence_id}"
                        and record.get_attribute("data-source-class") == expected_class[evidence_id]
                        and record.evaluate("(el) => el.matches(':target')")
                        and "HOLD" in record.locator(".hold").inner_text()
                        and "Not established" in record.inner_text(),
                        f"{width}px: incorrect target, class or HOLD for RV-{evidence_id}")
                page.locator('.reviewed-return a[href="portfolio-review-guide.html#source-observations"]').click()
                page.wait_for_url("**/portfolio-review-guide.html#source-observations", timeout=12000)
                require(gallery.is_visible(), f"{width}px: gallery return navigation failed")
        require(not outbound, f"{width}px: reviewer guide unexpectedly contacted remote hosts")
        print(f"PASS {width}px: reviewer routes, eight classified deep links, return navigation, bounds and publication HOLD")
    finally:
        page.close()



def check_native_acceptance_worksheet(browser, width):
    """Verify self-reported native test export remains HOLD, including all-pass state."""
    page = browser.new_page(viewport={"width": width, "height": 900},
                            reduced_motion="reduce", accept_downloads=True)
    outbound = []
    page.on("request", lambda request: outbound.append(request.url)
            if request.url.startswith(("https:", "http:")) else None)
    try:
        url = (Path(__file__).resolve().parents[1] /
               "workbench-acceptance-playbook.html").as_uri()
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        require(page.locator("h1").count() == 1 and page.locator("main").count() == 1,
                f"{width}px: acceptance playbook landmarks missing")
        require(page.evaluate(
            "() => document.documentElement.scrollWidth <= innerWidth + 2"
        ), f"{width}px: acceptance playbook horizontal overflow")
        require(page.locator(".worksheet-case").count() == 6,
                f"{width}px: expected six acceptance scenarios")
        require("0 / 6" in page.locator("#worksheet-status").inner_text(),
                f"{width}px: expected untested worksheet")
        page.locator("#wb-component").select_option("diagnostic-workbench-2")
        page.locator("#wb-environment").select_option("DEV")
        page.locator("#wb-version").fill("1.0.0")
        page.locator("#wb-sha").fill("a" * 40)
        page.locator("#wb-instance").fill("LAB_DEV_01")
        page.locator("#wb-date").fill("2026-11-12")
        page.locator("#wb-role").select_option("independent-reviewer")
        for num in range(1, 7):
            code = f"A{num:02d}"
            page.locator(f"#status-{code}").select_option("PASS")
            page.locator(f"#receipt-{code}").fill(f"DEV_{code}_001")
        require("6 / 6 self-reported passes" in page.locator("#worksheet-status").inner_text(),
                f"{width}px: six passes not reflected")
        with page.expect_download() as dl:
            page.locator("#worksheet-export").click()
        exported = json.loads(dl.value.path().read_text(encoding="utf-8"))
        require(exported["publication_status"] == "HOLD"
                and exported["verification_classification"] == "SOURCE-ONLY"
                and exported["publication_authorised"] is False
                and exported["dev_verified"] is False
                and exported["production_verified"] is False
                and exported["native_test_execution_by_this_tool"] is False
                and len(exported["test_results"]) == 6
                and not exported["review_gaps"],
                f"{width}px: all-pass worksheet incorrectly promoted a runtime claim")
        # Import only a self-generated HOLD receipt, and never promote manual PASS to DEV proof.
        receipt_bytes = json.dumps(exported).encode("utf-8")
        inp = page.locator("#worksheet-import")
        inp.set_input_files({"name": "review.json", "mimeType": "application/json", "buffer": receipt_bytes})
        page.wait_for_function("() => document.querySelector('#receipt-import-output').textContent.includes('inspected:')")
        require("0 test entries and 0 identity fields differ" in page.locator("#receipt-import-output").inner_text()
                and page.locator("#receipt-comparison tbody tr").count() == 6,
                f"{width}px: same-file comparison unexpectedly differs")
        page.locator("#status-A02").select_option("BLOCKED")
        inp.set_input_files({"name": "review.json", "mimeType": "application/json", "buffer": receipt_bytes})
        page.wait_for_function("() => document.querySelector('#receipt-import-output').textContent.includes('1 test entries')")
        require("1 test entries" in page.locator("#receipt-import-output").inner_text(),
                f"{width}px: changed native case was not detected")
        forged = dict(exported, publication_authorised=True)
        inp.set_input_files({"name": "forged.json", "mimeType": "application/json",
                             "buffer": json.dumps(forged).encode("utf-8")})
        page.wait_for_function("() => document.querySelector('#receipt-import-output').textContent.includes('rejected:')")
        require(page.locator("#receipt-comparison").is_hidden(),
                f"{width}px: forged authorisation displayed as valid receipt")
        unsafe = dict(exported, test_results=[dict(t) for t in exported["test_results"]])
        unsafe["test_results"][0]["receipt_alias"] = "https://private.invalid"
        inp.set_input_files({"name": "unsafe.json", "mimeType": "application/json",
                             "buffer": json.dumps(unsafe).encode("utf-8")})
        page.wait_for_function("() => document.querySelector('#receipt-import-output').textContent.includes('rejected:')")
        require(page.locator("#receipt-comparison").is_hidden(),
                f"{width}px: unsafe alias was accepted")
        inp.set_input_files({"name": "oversize.json", "mimeType": "application/json",
                             "buffer": b" " * 32769})
        require("at most 32 KB" in page.locator("#receipt-import-output").inner_text(),
                f"{width}px: oversized import was accepted")
        page.locator("#receipt-A01").fill("https://invalid.example")
        page.locator("#worksheet-export").click()
        require("Export blocked" in page.locator("#worksheet-status").inner_text(),
                f"{width}px: disallowed URL made it into export")
        page.locator("#worksheet-reset").click()
        require(page.locator("#status-A01").input_value() == "NOT_RUN"
                and page.locator("#wb-component").input_value() == "",
                f"{width}px: reset left previous private inputs")
        require(not outbound, f"{width}px: acceptance worksheet unexpectedly contacted remote hosts")
        print(f"PASS {width}px: native acceptance manual ledger, HOLD export, invalid alias, reset")
    finally:
        page.close()



def check_pattern_library_audit_trail(browser, width):
    """Source-only pattern provenance must remain filterable, downloadable and private."""
    page = browser.new_page(viewport={"width": width, "height": 900},
                            reduced_motion="reduce", accept_downloads=True)
    outbound = []
    page.on("request", lambda request: outbound.append(request.url)
            if request.url.startswith(("http:", "https:")) else None)
    try:
        url = (Path(__file__).resolve().parents[1] /
               "pattern-library-audit-trail.html").as_uri()
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        require(page.locator("h1").count() == 1
                and page.locator('[data-audit]').count() == 8,
                f"{width}px: pattern audit inventory is incomplete")
        require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: pattern audit has horizontal overflow")
        require("8 of 8" in page.locator("#result-count").inner_text(),
                f"{width}px: default audit summary count is wrong")
        page.locator("#audit-search").fill("duplicate")
        require(0 < page.locator('[data-audit]:visible').count() < 8,
                f"{width}px: search is not filtering audit records")
        page.locator("#audit-search").fill("")
        page.locator('[data-filter="readiness"]').click()
        require(page.locator('[data-audit]:visible').count() == 3
                and page.locator('[data-filter="readiness"]').get_attribute("aria-pressed") == "true",
                f"{width}px: readiness category filtering failed")
        with page.expect_download() as dl:
            page.locator("#export-csv").click()
        raw = dl.value.path().read_text(encoding="utf-8-sig")
        require(raw.count("SOURCE-ONLY") == 3
                and raw.count("HOLD") == 3
                and "AUD-06" in raw and "AUD-07" in raw and "AUD-08" in raw
                and "AUD-01" not in raw,
                f"{width}px: scoped CSV lost its evidence classification")
        page.locator("#audit-search").fill("absent-topic")
        require(page.locator('#export-csv').is_disabled(),
                f"{width}px: empty filter allowed export")
        page.locator("#clear").click()
        require(page.locator('[data-audit]:visible').count() == 8
                and page.locator('[data-filter="all"]').get_attribute("aria-pressed") == "true",
                f"{width}px: reset failed")
        require(not outbound, f"{width}px: source audit sent unexpected outbound requests")
        print(f"PASS {width}px: pattern audit filters, HOLD export, reset and network isolation")
    finally:
        page.close()



def check_operational_readiness_runbook(browser, width):
    """Source-backed cadence filtering and fail-closed operational guidance."""
    page = browser.new_page(viewport={"width": width, "height": 900},
                            reduced_motion="reduce")
    outbound = []
    page.on("request", lambda req: outbound.append(req.url)
            if req.url.startswith(("http:", "https:")) else None)
    try:
        url = (Path(__file__).resolve().parents[1] /
               "operational-readiness-runbook.html").as_uri()
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        require(page.locator("h1").count() == 1
                and page.locator("[data-code]").count() == 12,
                f"{width}px: operational catalogue is incomplete")
        require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: operations runbook overflows the viewport")
        require("12 of 12" in page.locator("#count").inner_text(),
                f"{width}px: default operational count is wrong")
        page.locator('button.filter[data-cadence="release"]').click()
        require(page.locator("[data-code]:visible").count() == 3
                and page.locator('button.filter[data-cadence="release"]').get_attribute("aria-pressed") == "true",
                f"{width}px: per-release filtering failed")
        page.locator("#q").fill("collisions")
        require(page.locator("[data-code]:visible").count() == 1
                and page.locator("[data-code]:visible").get_attribute("data-code") == "OPS-07",
                f"{width}px: runbook search failed")
        page.locator("#reset").click()
        require(page.locator("[data-code]:visible").count() == 12
                and page.locator('button.filter[data-cadence="all"]').get_attribute("aria-pressed") == "true",
                f"{width}px: runbook reset failed")
        page.locator("#failure-select").select_option("consent")
        require("Disable the bounded client scan" in page.locator("#failure-output").inner_text(),
                f"{width}px: consent containment missing")
        page.locator("#failure-select").select_option("preview")
        require("re-previews" in page.locator("#failure-output").inner_text(),
                f"{width}px: preview safety guidance missing")
        require(page.locator("#handover-rows tr").count() == 6,
                f"{width}px: handover gates missing")
        page.locator("#handover-state-HR-01").select_option("SELF_REPORTED_COMPLETE")
        require(page.locator("#handover-export").is_disabled(),
                f"{width}px: evidence-free completion was exportable")
        page.locator("#handover-alias-HR-01").fill("REL_A01")
        require(page.locator("#handover-export").is_enabled(),
                f"{width}px: anonymous evidence alias did not unblock HOLD receipt")
        with page.expect_download() as receipt_download:
            page.locator("#handover-export").click()
        receipt = json.loads(receipt_download.value.path().read_text(encoding="utf-8"))
        require(receipt["publication_status"] == "HOLD"
                and receipt["evidence_class"] == "MOCK-ONLY"
                and receipt["publication_authorised"] is False
                and receipt["dev_verified"] is False
                and receipt["production_verified"] is False
                and receipt["native_runtime_test_executed"] is False
                and receipt["self_reported_complete"] == 1
                and len(receipt["gates"]) == 6,
                f"{width}px: handover export trust boundary invalid")
        page.locator("#handover-alias-HR-01").fill("https://unsafe.invalid")
        require(page.locator("#handover-export").is_disabled(),
                f"{width}px: unsafe evidence link permitted")
        page.locator("#handover-reset").click()
        require(page.locator("#handover-state-HR-01").input_value() == "NOT_REVIEWED"
                and page.locator("#handover-alias-HR-01").input_value() == "",
                f"{width}px: handover reset retained prior input")
        require(not outbound, f"{width}px: operations catalogue contacted external hosts")
        print(f"PASS {width}px: operations cadence, search, reset, failure safety, isolation")
    finally:
        page.close()



def check_incident_pack_native_pilot(browser, width):
    """Exercise a public explanatory workflow, never the ServiceNow instance."""
    url = (Path(__file__).resolve().parents[1] /
           "incident-pack-native-pilot.html").as_uri()
    page = browser.new_page(viewport={"width": width, "height": 900},
                            reduced_motion="reduce")
    outbound = []
    page.on("request", lambda request: outbound.append(request.url)
            if request.url.startswith(("http:", "https:")) else None)
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        require(page.locator("h1").count() == 1 and page.locator("main").count() == 1,
                f"{width}px: Incident pack case study landmarks missing")
        require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: Incident pack document has horizontal overflow")
        require(page.locator('[role="tab"]').count() == 6,
                f"{width}px: Incident pack journey is incomplete")
        require(page.locator('[role="tabpanel"]:visible').count() == 1,
                f"{width}px: Incident pack tabs do not hide inactive panels")
        page.locator("#tab-3").click()
        require(page.locator("#tab-3").get_attribute("aria-selected") == "true"
                and "36 linked" in page.locator("#step-3").inner_text(),
                f"{width}px: native draft scenario is not selected")
        page.keyboard.press("ArrowRight")
        require(page.locator("#tab-4").get_attribute("aria-selected") == "true"
                and "0 remaining" in page.locator("#step-4").inner_text(),
                f"{width}px: keyboard navigation or replay scenario failed")
        page.locator('[data-filter="reported"]').click()
        require(page.locator('tr[data-class]:visible').count() == 3
                and "3 of 6" in page.locator("#filter-count").inner_text(),
                f"{width}px: DEV-REPORTED evidence filtering failed")
        page.locator('[data-filter="pending"]').click()
        require(page.locator('tr[data-class]:visible').count() == 2,
                f"{width}px: pending verification filtering failed")
        page.locator('[data-filter="all"]').click()
        require(page.locator('tr[data-class]:visible').count() == 6,
                f"{width}px: evidence reset failed")
        require(not outbound, f"{width}px: Incident pack case study contacted remote hosts")
        print(f"PASS {width}px: Incident pack native pilot tabs, evidence gates and isolation")
    finally:
        page.close()


def check_source_target_compatibility(browser, width):
    """A self-reported seven-gate decision must never grant native or publication approval."""
    url = (Path(__file__).resolve().parents[1] /
           "source-target-compatibility.html").as_uri()
    page = browser.new_page(viewport={"width": width, "height": 900},
                            reduced_motion="reduce", accept_downloads=True)
    outbound = []
    page.on("request", lambda request: outbound.append(request.url)
            if request.url.startswith(("http:", "https:")) else None)
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        require(page.locator("h1").count() == 1 and page.locator("main").count() == 1,
                f"{width}px: compatibility page landmarks absent")
        require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: compatibility page horizontal overflow")
        require(page.locator(".gate select").count() == 7,
                f"{width}px: expected seven source-to-target gates")
        require(page.locator("#decision").inner_text() == "HOLD",
                f"{width}px: initial decision is not HOLD")
        for i in range(1, 8):
            page.locator(f"#gate-G{i:02d}").select_option("evidence")
        require("7 self-reported evidence supplied" in page.locator("#counts").inner_text()
                and page.locator("#decision").inner_text() == "HOLD",
                f"{width}px: all self-reported results elevated publication status")
        with page.expect_download(timeout=12000) as transfer:
            page.locator("#export").click()
        download = transfer.value
        receipt = json.loads(Path(download.path()).read_text(encoding="utf-8"))
        require(receipt["publication_status"] == "HOLD"
                and receipt["independent_dev_verified"] is False
                and receipt["production_verified"] is False
                and receipt["scope_parity"] == "historically_mismatched_not_independently_rechecked"
                and len(receipt["results"]) == 7,
                f"{width}px: compatibility receipt falsely certifies runtime")
        page.locator("#gate-G04").select_option("fail")
        require("1 failed" in page.locator("#counts").inner_text()
                and page.locator("#decision").inner_text() == "HOLD",
                f"{width}px: negative-access failure changed approval state")
        page.locator("#reset").click()
        require("7 not reviewed" in page.locator("#counts").inner_text()
                and page.locator("#gate-G01").input_value() == "not-run",
                f"{width}px: compatibility worksheet reset failed")
        require(not outbound, f"{width}px: compatibility review contacted remote hosts")
        print(f"PASS {width}px: scope compatibility HOLD receipt, failure and reset")
    finally:
        page.close()


def check_native_assurance_atlas(browser, width):
    """Public-only filtering and permanently unverified export."""
    url=(Path(__file__).resolve().parents[1] / "native-assurance-coverage-atlas.html").as_uri()
    page=browser.new_page(viewport={"width":width,"height":900},reduced_motion="reduce",accept_downloads=True)
    outbound=[]
    page.on("request",lambda req: outbound.append(req.url) if req.url.startswith(("http:","https:")) else None)
    try:
        page.goto(url,wait_until="domcontentloaded",timeout=30000)
        require(page.locator("h1").count()==1 and page.locator("main").count()==1,
                f"{width}px: atlas landmarks")
        require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: atlas overflow")
        require(page.locator(".case").count()==43,f"{width}px: atlas total")
        page.locator("#track").select_option("delivery")
        require(page.locator(".case").count()==29,f"{width}px: delivery filter")
        page.locator("#track").select_option("diagnostic")
        require(page.locator(".case").count()==14,f"{width}px: diagnostic filter")
        page.locator("#search").fill("rescan")
        require(page.locator(".case").count()==1,f"{width}px: rescan search")
        page.locator("#risk").select_option("high")
        require(page.locator(".case").count()==0 and page.locator("#empty").is_visible(),
                f"{width}px: empty state")
        page.locator("#reset").click()
        require(page.locator(".case").count()==43 and
                "0 execution results" in page.locator("#count").inner_text(),
                f"{width}px: filter reset")
        with page.expect_download(timeout=12000) as transfer:
            page.locator("#export").click()
        receipt=json.loads(Path(transfer.value.path()).read_text(encoding="utf-8"))
        require(receipt["publication_status"]=="HOLD" and
                receipt["independent_dev_verified"] is False and
                receipt["production_verified"] is False and
                receipt["original_screenshots_approved"]==0 and
                receipt["executed_cases"]==0 and
                len(receipt["items"])==43 and
                all(x["execution"]=="not_run" for x in receipt["items"]),
                f"{width}px: atlas export falsely claims acceptance")
        require(not outbound,f"{width}px: external request")
        print(f"PASS {width}px: assurance atlas populations, search, HOLD export")
    finally:
        page.close()



def check_native_execution_protocol(browser, width):
    """Verify source-derived protocol steps and non-certifying HOLD export in Chromium."""
    url = (Path(__file__).resolve().parents[1] / "native-assurance-coverage-atlas.html").as_uri()
    page = browser.new_page(viewport={"width": width, "height": 900},
                            reduced_motion="reduce", accept_downloads=True)
    outbound = []
    page.on("request", lambda request: outbound.append(request.url)
            if request.url.startswith(("http:", "https:")) else None)
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        require(page.locator("#protocol-select option").count() == 9,
                f"{width}px: expected nine native assurance protocols")
        require(page.locator("#protocol-detail article").count() == 6,
                f"{width}px: protocol has incomplete steps or evidence")
        page.locator("#protocol-select").select_option("DX-14")
        require("DX-14" in page.locator("#protocol-status").inner_text()
                and "NOT RUN" in page.locator("#protocol-status").inner_text(),
                f"{width}px: Diagnostic protocol was not selected or was falsely executed")
        require("entitlement" in page.locator("#protocol-detail").inner_text().lower(),
                f"{width}px: missing entitlement blocking criteria")
        with page.expect_download(timeout=12000) as transfer:
            page.locator("#protocol-export").click()
        ticket = json.loads(Path(transfer.value.path()).read_text(encoding="utf-8"))
        require(ticket["id"] == "DX-14"
                and ticket["execution_status"] == "NOT RUN"
                and ticket["publication_status"] == "HOLD"
                and ticket["independent_dev_verified"] is False
                and ticket["production_verified"] is False
                and ticket["screenshot_publication_approved"] is False
                and ticket["approval"] == "NOT GRANTED"
                and len(ticket["steps"]) >= 3,
                f"{width}px: exported protocol falsely grants acceptance")
        page.locator("#protocol-select").select_option("NV-021")
        require("NV-021" in page.locator("#protocol-status").inner_text()
                and "disposable" in page.locator("#protocol-detail").inner_text().lower(),
                f"{width}px: recovery fault boundary absent")
        require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: protocol has horizontal overflow")
        require(not outbound, f"{width}px: protocol generated an external request")
        print(f"PASS {width}px: native protocol selector, source steps, HOLD ticket and isolation")
    finally:
        page.close()



def check_diagnostic_operator_rehearsal(browser, width):
    """Exercise read-only guide: filters and HOLD export cannot certify execution."""
    url=(Path(__file__).resolve().parents[1] / "diagnostic-workbench-case-study.html").as_uri()
    page=browser.new_page(viewport={"width":width,"height":900},
                          reduced_motion="reduce",accept_downloads=True)
    outbound,errors=[],[]
    page.on("request",lambda r:outbound.append(r.url) if r.url.startswith(("https:","http:")) else None)
    page.on("pageerror",lambda e:errors.append(str(e)))
    try:
        page.goto(url,wait_until="domcontentloaded",timeout=30000)
        require(page.locator(".diag-step").count()==10,f"{width}px: ten procedures expected")
        require("0 of 10 read" in page.locator("#diag-progress").inner_text(),
                f"{width}px: guide not initially clear")
        page.locator("#diag-lane").select_option("ki")
        require(page.locator(".diag-step:visible").count()==2,f"{width}px: KI lane filter")
        page.locator("#diag-role").select_option("architect")
        require(page.locator(".diag-step:visible").count()==1,f"{width}px: role/lane intersection")
        require(page.locator(".diag-step:visible").first.get_attribute("data-step")=="KI-01",
                f"{width}px: wrong architect procedure")
        page.locator(".diag-step:visible input").check()
        require("1 of 10 read" in page.locator("#diag-progress").inner_text(),
                f"{width}px: reading progress absent")
        with page.expect_download(timeout=12000) as receipt:
            page.locator("#diag-export").click()
        body=Path(receipt.value.path()).read_text(encoding="utf-8")
        require(receipt.value.suggested_filename=="diagnostic-workbench-rehearsal-hold.txt",
                f"{width}px: unsafe export filename")
        for fragment in ("NOT RUN | HOLD","evidence_class=SOURCE-ONLY","runtime_verified=false",
                         "independent_dev_verified=false","production_verified=false",
                         "screenshot_approved=false","service_now_instance=none",
                         "client_approval=NOT GRANTED","[x] KI-01"):
            require(fragment in body,f"{width}px: missing export boundary {fragment}")
        page.locator("#diag-reset").click()
        require(page.locator(".diag-step:visible").count()==10
                and "0 of 10 read" in page.locator("#diag-progress").inner_text(),
                f"{width}px: reset did not restore all steps")
        require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth+2"),
                f"{width}px: horizontal overflow")
        require(not errors,f"{width}px: JS errors {errors}")
        require(not outbound,f"{width}px: unexpected network {outbound}")
        print(f"PASS {width}px: diagnostic operator filters, reading marks, HOLD export and bounds")
    finally:
        page.close()


def check_application_inventory(browser, width):
    """Actual catalogue filtering, deep links, and historical case-study navigation."""
    url = (Path(__file__).resolve().parents[1] / "application-portfolio.html").as_uri()
    page = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
    errors, outbound = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda req: outbound.append(req.url) if req.url.startswith(("http:", "https:")) else None)
    try:
        cards = page.locator("#inventory-results > article:visible")
        count = page.locator("#inventory-count")
        empty = page.locator("#inventory-empty")
        def check(n):
            require(cards.count() == n and f"Showing {n} of 10" in count.inner_text(),
                    f"{width}px: inventory count expected {n}")
            require(empty.is_visible() == (n == 0), f"{width}px: empty state")
        page.goto(url, wait_until="domcontentloaded")
        check(10)
        # KPI cards may use a horizontal flex layout on mobile, but long-form
        # case-study panels must remain stacked and keep their controls in bounds.
        require(page.locator("section.metric").count() > 0,
                f"{width}px: long-form case-study panels absent")
        require(page.locator("section.metric").evaluate_all(
            "(els) => els.every(el => getComputedStyle(el).display === 'block')"),
                f"{width}px: case-study panels inherited KPI flex styling")
        require(page.locator("#inventory-filters input, #inventory-filters select, #inventory-filters button, #zero-footprint-assurance select").evaluate_all(
            "(els) => els.every(el => { const r=el.getBoundingClientRect(); return r.left >= -1 && r.right <= innerWidth + 1; })"),
                f"{width}px: catalogue or decision-lab control exceeds viewport")
        require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: unfiltered application inventory overflow")
        # Preserve the authoritative native sequence and the separate analysis companion.
        lifecycle = page.locator("#continuous-improvement-case-study .ci-flow")
        require(lifecycle.count() == 1, f"{width}px: request architecture absent")
        require(lifecycle.get_by_role("list", name="Documented request lifecycle").count() == 1,
                f"{width}px: request lifecycle list semantics missing")
        require(lifecycle.locator(".ci-flow-steps > li").count() == 4,
                f"{width}px: native fulfillment stage count changed")
        require(lifecycle.get_by_role("complementary", name="Linked scoped analysis").count() == 1,
                f"{width}px: scoped analysis ownership boundary missing")
        require(lifecycle.locator(".ci-flow-companion").evaluate(
            "(el) => !el.closest('ol')"), f"{width}px: analysis shown as native fulfillment")
        require(lifecycle.locator(".ci-flow-steps").evaluate(
            "(el) => getComputedStyle(el).gridTemplateColumns.split(' ').length === (innerWidth <= 650 ? 1 : 2)"),
                f"{width}px: incorrect responsive request architecture columns")
        require(lifecycle.evaluate("(el) => el.scrollWidth <= el.clientWidth + 1"),
                f"{width}px: request architecture overflow")
        page.locator('a[href="?family=CMDB#application-collection"]').click()
        check(3)
        require(page.locator("#inventory-family").input_value() == "CMDB",
                f"{width}px: family deep link not applied")
        page.locator("#inventory-observation").select_option("record")
        check(0)
        page.locator("#inventory-reset").click()
        check(10)
        require(page.locator("#inventory-query").evaluate("(el) => document.activeElement === el"),
                f"{width}px: reset did not restore search focus")
        page.locator("#inventory-query").fill("platform health")
        check(2)
        require("platform health" not in page.url.lower(), f"{width}px: search text entered URL")
        page.locator("#inventory-family").select_option("Delivery")
        check(1)
        page.locator("#inventory-reset").click()
        page.goto(url + "?observation=record", wait_until="domcontentloaded")
        check(1)
        require("Service Assurance" in cards.first.inner_text(), f"{width}px: record-only classification")
        page.goto(url + "?family=invalid&observation=invalid", wait_until="domcontentloaded")
        check(10)
        page.goto(url + "?family=Delivery&family=CMDB", wait_until="domcontentloaded")
        check(10)
        page.goto(url + "?family=Delivery&observation=ui", wait_until="domcontentloaded")
        check(2)
        require(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"),
                f"{width}px: application inventory overflow")
        page.locator('#inventory-results article:visible a[href="delivery-case-study.html#platform-health-engagement"]').click()
        page.wait_for_url("**/delivery-case-study.html#platform-health-engagement")
        require(page.locator("#platform-health-engagement").count() == 1,
                f"{width}px: historical case study anchor missing")
        require("HISTORICAL DEV-REPORTED" in page.locator("#platform-health-engagement").inner_text(),
                f"{width}px: historical evidence boundary missing")
        require(not errors, f"{width}px: page errors {errors}")
        require(not outbound, f"{width}px: unexpected outbound requests {outbound}")
        print(f"PASS {width}px: application inventory presets, combined search, reset and case-study link")
    finally:
        page.close()


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            for width in VIEWPORTS:
                check_viewport(browser, width)
                check_application_inventory(browser, width)
                check_portfolio_review_guide(browser, width)
                check_native_acceptance_worksheet(browser, width)
                check_reviewed_evidence_gallery(browser, width)
                check_verification_ledger(browser, width)
                check_review_packet(browser, width)
                check_cmdb_source_onboarding_lab(browser, width)
                check_diagnostic_coverage_explorer(browser, width)
                check_ki_acceptance_matrix(browser, width)
                check_pattern_library_audit_trail(browser, width)
                check_operational_readiness_runbook(browser, width)
                check_incident_pack_native_pilot(browser, width)
                check_source_target_compatibility(browser, width)
                check_native_assurance_atlas(browser, width)
                check_native_execution_protocol(browser, width)
                for filename, anchor in CASE_STUDIES:
                    check_case_study(browser, filename, anchor, width)
                check_cmdb_trust_lab(browser, width)
                check_mim_design_lab(browser, width)
                check_itsm_greenfield_sequencer(browser, width)
                check_local_redaction_desk(browser, width)
                check_screenshot_receipt_verifier(browser, width)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
