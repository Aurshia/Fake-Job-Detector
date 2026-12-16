"""Drive the real Streamlit desk and case archive against an isolated local backend."""

import argparse
from io import BytesIO
from pathlib import Path
from time import perf_counter
import wave

from playwright.sync_api import sync_playwright

from scripts.final_collect import ROOT
from scripts.final_evaluate import read, write
from scripts.phase2_integration import downloaded
from scripts.phase8_text_browser import CASES

BASE = "http://127.0.0.1:8765"
DATA = Path("data/evaluation")
OUTPUT = ROOT / "browser.json"
SHOTS = ROOT / "screenshots"


def button(page, label):
    return page.get_by_role("button", name=label, exact=True)


def snapshot(page, name):
    path = SHOTS / f"{name}.png"
    page.screenshot(path=path, full_page=True, animations="disabled")
    return path.as_posix()


def desk(page, mode="Text"):
    page.goto(BASE)
    button(page, "New Investigation").click()
    page.get_by_role("textbox", name="Advertisement text").wait_for(timeout=25000)
    if mode != "Text":
        page.get_by_text(mode, exact=True).click()
        page.locator('input[type="file"]').wait_for(state="attached", timeout=25000)


def inspect_report(page, previous=None):
    button(page, "Investigate Job").click()
    if previous:
        page.locator(f".st-key-json-{previous}").wait_for(state="detached", timeout=300000)
    button(page, "Save Case").wait_for(timeout=300000)
    report = downloaded(page, "Export Report")
    assert page.locator(".js-trust-panel").get_by_role("heading", name=report["decision"]["assessment"], exact=True).is_visible()
    coverage = report["verification"]
    assert page.get_by_role("img", name=f'{coverage["percent"]}% evidence verification coverage').is_visible()
    assert page.get_by_text(f'{coverage["confirmed"]} of {coverage["applicable"]} checks confirmed', exact=True).is_visible()
    return report


def save(page, duplicate=False):
    button(page, "Save Case").click()
    page.get_by_text("Saved to Case Files", exact=False).first.wait_for(timeout=25000)
    if duplicate:
        button(page, "Save Case").click()
        page.get_by_text("Already saved in Case Files", exact=False).wait_for(timeout=25000)


def text_scenarios(page, record):
    desk(page)
    previous = None
    for name, text, url, expected in CASES:
        start = perf_counter()
        page.get_by_role("textbox", name="Advertisement text").fill(text)
        page.get_by_role("textbox", name="Public job URL (optional)").fill(url)
        online = page.get_by_role("checkbox", name="Online investigation", exact=True)
        if online.is_checked() != bool(url):
            online.press("Space")
        report = inspect_report(page, previous)
        assert report["investigation_id"] != previous and report["submitted"]["text"] == text
        previous = report["investigation_id"]
        if name == "payment":
            save(page, duplicate=True)
        if name == "polished-unknown":
            page.set_viewport_size({"width": 390, "height": 950})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.locator(".js-report-dashboard").evaluate("el => el.scrollIntoView({block: 'start'})")
        record[name] = {"assessment": report["decision"]["assessment"], "expected": expected,
                        "seconds": round(perf_counter() - start, 3), "coverage": report["verification"],
                        "vacancy_status": report["source"]["vacancy_status"], "screenshot": snapshot(page, name)}
        page.set_viewport_size({"width": 1440, "height": 1100})


def image_scenario(page, image, record):
    desk(page, "Image")
    start = perf_counter()
    page.locator('input[type="file"]').set_input_files(str(image))
    button(page, "Read image").click()
    review = page.get_by_role("textbox", name="Review and correct extracted text")
    review.wait_for(timeout=100000)
    assert "online tutors needed" in review.input_value().casefold()
    report = inspect_report(page)
    assert report["input_review"]["kind"] == "image"
    save(page)
    record["image"] = {"assessment": report["decision"]["assessment"], "title": report["extraction"]["job"]["job_title"],
                       "seconds": round(perf_counter() - start, 3), "screenshot": snapshot(page, "original-image")}
    image_previews(page, record)


def image_previews(page, record):
    for kind in ("clear-poster.png", "fee-chat.png", "offer-letter.png", "qr-poster.png"):
        desk(page, "Image")
        page.locator('input[type="file"]').set_input_files(str(DATA / "phase6-images" / kind))
        button(page, "Read image").click()
        review = page.get_by_role("textbox", name="Review and correct extracted text")
        review.wait_for(timeout=100000)
        row = {"characters": len(review.input_value()), "screenshot": snapshot(page, kind.removesuffix(".png"))}
        assert row["characters"] > 10
        if kind == "qr-poster.png":
            assert page.get_by_text("Decoded QR URL to verify", exact=True).is_visible()
            assert page.get_by_role("checkbox", name="Online investigation").count() == 1
            assert not page.get_by_role("checkbox", name="Online investigation").is_checked()
            row["qr_requires_confirmation"] = True
        record[kind] = row


def audio_scenario(page, record):
    desk(page, "Audio")
    start = perf_counter()
    page.locator('input[type="file"]').set_input_files(str(DATA / "phase7-audio/fee.wav"))
    assert not button(page, "Transcribe audio").is_enabled()
    page.get_by_role("checkbox", name="I’m authorized to submit this recording.").press("Space")
    button(page, "Transcribe audio").click()
    field = page.get_by_role("textbox", name="Review and correct extracted text")
    field.wait_for(timeout=110000)
    original = field.input_value()
    assert "registration fee" in original.casefold()
    corrected = original + "\nCompany: Final Demo Audio Agency"
    field.fill(corrected)
    field.press("Tab")
    report = inspect_report(page)
    assert report["corrected_text"] == corrected and report["input_review"]["original_text"] == original
    assert report["decision"]["assessment"] == "High fraud risk"
    save(page)
    button(page, "Listen to Report").click()
    player = page.locator("audio")
    player.wait_for(timeout=30000)
    media = page.request.get(player.get_attribute("src"))
    assert media.ok and "audio/wav" in media.headers["content-type"]
    with wave.open(BytesIO(media.body()), "rb") as recording:
        duration = recording.getnframes() / recording.getframerate()
    player.evaluate("audio => audio.play()")
    page.wait_for_function("document.querySelector('audio').currentTime > 0")
    player.evaluate("audio => audio.pause()")
    page.get_by_text("Spoken report transcript", exact=True).click()
    assert page.get_by_text(report["narration"], exact=True).is_visible()
    screenshot = snapshot(page, "audio-and-spoken-report")
    button(page, "Stop playback").click()
    player.wait_for(state="detached")
    record["audio"] = {"assessment": report["decision"]["assessment"], "spoken_duration": duration,
                       "seconds": round(perf_counter() - start, 3), "screenshot": screenshot,
                       "play_pause_stop": True, "correction_preserved": True}


def archive(page, record, restarted):
    page.goto(BASE)
    button(page, "Case Files").click()
    page.get_by_text("3 of 3 saved cases", exact=True).wait_for(timeout=25000)
    name = "archive-after-restart" if restarted else "case-files"
    record[name] = {"screenshot": snapshot(page, name), "saved": 3}
    page.get_by_role("combobox", name="Input type").click()
    page.get_by_role("option", name="Audio", exact=True).click()
    page.get_by_text("1 of 3 saved cases", exact=True).wait_for(timeout=25000)
    page.get_by_role("combobox", name="Risk level").click()
    page.get_by_role("option", name="High risk", exact=True).click()
    query = page.get_by_role("textbox", name="Search case number, employer or job title")
    query.fill("Final Demo Audio Agency")
    query.press("Enter")
    page.get_by_text("1 of 3 saved cases", exact=True).wait_for(timeout=25000)
    button(page, "View case").click()
    page.get_by_text("Revision 1 · Audio ·", exact=False).wait_for(timeout=25000)
    old = downloaded(page, "Export Report")
    assert old["input_review"]["kind"] == "audio" and old["saved_case"]["revision"] == 1
    if restarted:
        button(page, "Reinvestigate").click()
        page.get_by_text("Investigation saved as revision", exact=False).wait_for(timeout=180000)
        new = downloaded(page, "Export Report")
        assert new["investigation_id"] != old["investigation_id"] and new["saved_case"]["revision"] == 2
        page.get_by_text("Revision 1", exact=True).click()
        page.get_by_text("Revision 1 · Audio ·", exact=False).wait_for()
        page.locator(f'.st-key-json-{old["investigation_id"]}').wait_for()
        assert downloaded(page, "Export Report") == old
        record[name]["revisions"] = snapshot(page, "historical-revision")
        button(page, "Back to Case Files").click()
        query.fill("Final Demo Audio Agency")
        query.press("Enter")
        page.get_by_text("1 of 3 saved cases", exact=True).wait_for(timeout=25000)
        button(page, "Delete").click()
        button(page, "Delete case").click()
        page.get_by_text("0 of 2 saved cases", exact=True).wait_for(timeout=25000)
        record[name]["deletion"] = snapshot(page, "case-deleted")


def run(image, restarted=False, preflight=False, ats=False, previews=False):
    SHOTS.mkdir(exist_ok=True)
    record = read(OUTPUT) if OUTPUT.exists() else {}
    errors, cancellations = [], []
    with sync_playwright() as runner:
        edge = runner.chromium.launch(channel="msedge", headless=True)
        page = edge.new_page(accept_downloads=True, viewport={"width": 1440, "height": 1100})
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.on("response", lambda resp: errors.append({"status": resp.status, "url": resp.url}) if resp.status >= 400 else None)

        def failed(req):
            target = cancellations if req.url.endswith(".wav") and req.failure == "net::ERR_ABORTED" else errors
            target.append({"url": req.url, "reason": req.failure})

        page.on("requestfailed", failed)
        flows = [("after-restart", lambda: archive(page, record, True))] if restarted else [
            ("text", lambda: text_scenarios(page, record)), ("image", lambda: image_scenario(page, image, record)),
            ("audio", lambda: audio_scenario(page, record)), ("archive", lambda: archive(page, record, False)),
        ]
        if preflight:
            def navigation():
                desk(page)
                assert page.get_by_role("textbox", name="Advertisement text").is_visible()
                assert not page.get_by_role("checkbox", name="Online investigation").is_checked()
                record["desktop-desk"] = snapshot(page, "desktop-desk")
                page.set_viewport_size({"width": 390, "height": 850})
                page.keyboard.press("Tab")
                page.wait_for_function("document.activeElement !== document.body")
                page.wait_for_function("document.documentElement.scrollWidth <= innerWidth")
                record["mobile-desk"] = snapshot(page, "mobile-desk")
            flows = [("navigation", navigation)]
        if ats:
            def inspect_ats():
                case = read(ROOT / "ats-followup-inputs.json")[0]
                desk(page)
                page.get_by_role("textbox", name="Advertisement text").fill(case["body"]["text"])
                page.get_by_role("textbox", name="Public job URL (optional)").fill(case["source_url"])
                page.get_by_role("checkbox", name="Online investigation", exact=True).press("Space")
                report = inspect_report(page)
                assert report["source"]["vacancy_status"] == "Matching public vacancy"
                assert report["recruiter_authenticity"] == "unverified"
                page.locator(".js-report-dashboard").evaluate("el => el.scrollIntoView({block: 'start'})")
                record["ats-visible"] = {"vacancy_status": report["source"]["vacancy_status"],
                                         "assessment": report["decision"]["assessment"],
                                         "coverage": report["verification"], "screenshot": snapshot(page, "ats-visible")}
            flows = [("ats", inspect_ats)]
        if previews:
            flows = [("image-previews", lambda: image_previews(page, record))]
        for name, flow in flows:
            try:
                flow()
                record[f"{name}_result"] = "passed"
            except Exception as error:
                record[f"{name}_result"] = f"{type(error).__name__}: {error}"
                record[f"{name}_failure_screenshot"] = snapshot(page, f"{name}-failure")
            record["browser_errors"] = [*record.get("browser_errors", []), *errors]
            record["media_cancellations"] = [*record.get("media_cancellations", []), *cancellations]
            errors.clear()
            cancellations.clear()
            write(OUTPUT, record)
            print(name, record[f"{name}_result"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--after-restart", action="store_true")
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--ats", action="store_true")
    parser.add_argument("--image-previews", action="store_true")
    args = parser.parse_args()
    run(args.image, args.after_restart, args.preflight, args.ats, args.image_previews)
