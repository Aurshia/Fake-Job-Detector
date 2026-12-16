"""Exercise the real local archive using a throwaway database and original screenshot."""

import argparse
import json
from pathlib import Path
from time import perf_counter

from playwright.sync_api import sync_playwright

from scripts.phase2_integration import downloaded

ROOT = Path("data/evaluation")
SHOTS = ROOT / "improvements-screenshots"
RECEIPT = ROOT / "improvements-browser.json"
BASE = "http://127.0.0.1:8765"


def shot(page, name):
    path = SHOTS / f"{name}.png"
    page.screenshot(path=path, full_page=True, animations="disabled")
    return path.as_posix()


def desk(page):
    page.goto(BASE)
    page.get_by_role("button", name="New Investigation", exact=True).click()


def save(page, kind):
    start = perf_counter()
    page.get_by_role("button", name="Investigate Job", exact=True).click()
    page.get_by_role("button", name="Save Case", exact=True).wait_for(timeout=230000)
    report = downloaded(page, "Export Report")
    page.get_by_role("button", name="Save Case", exact=True).click()
    confirmation = page.get_by_text("Saved to Case Files", exact=False)
    confirmation.wait_for(timeout=25000)
    screenshot = shot(page, f"save-{kind}")
    if kind == "text":
        page.get_by_role("button", name="Save Case", exact=True).click()
        page.get_by_text("Already saved in Case Files", exact=False).wait_for()
    return {"confirmation": confirmation.first.inner_text() if kind != "text" else "Saved and duplicate prevented",
            "screenshot": screenshot, "seconds": round(perf_counter() - start, 2),
            "assessment": report["decision"]["assessment"], "investigation_id": report["investigation_id"],
            "original_text": (report.get("input_review") or {}).get("original_text")}


def run(image, after_restart=False):
    SHOTS.mkdir(exist_ok=True)
    result = json.loads(RECEIPT.read_text(encoding="utf8")) if after_restart else {"saved": {}}
    errors = []
    with sync_playwright() as runner:
        edge = runner.chromium.launch(
            executable_path="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", headless=True)
        page = edge.new_page(accept_downloads=True, viewport={"width": 1440, "height": 1150})
        page.on("pageerror", lambda error: errors.append(str(error)))
        if not after_restart:
            desk(page)
            text = "Company: Case Test Workshop\nJob title: Bench Assistant\nApplicants must pay a registration fee to attend the interview."
            page.get_by_role("textbox", name="Advertisement text").fill(text)
            result["saved"]["text"] = save(page, "text")
            RECEIPT.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf8")

            desk(page)
            page.get_by_text("Image", exact=True).click()
            page.locator('input[type="file"]').set_input_files(str(image))
            page.get_by_role("button", name="Read image", exact=True).click()
            review = page.get_by_role("textbox", name="Review and correct extracted text")
            review.wait_for(timeout=90000)
            assert "online tutors needed" in review.input_value().lower()
            result["image_preview"] = shot(page, "image-preview")
            result["saved"]["image"] = save(page, "image")
            RECEIPT.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf8")

            desk(page)
            page.get_by_text("Audio", exact=True).click()
            page.locator('input[type="file"]').set_input_files(str(ROOT / "phase7-audio/fee.wav"))
            page.get_by_role("checkbox", name="I’m authorized to submit this recording.").press("Space")
            page.get_by_role("button", name="Transcribe audio", exact=True).click()
            review.wait_for(timeout=110000)
            review.fill(review.input_value() + "\nCompany: Case Test Recording")
            review.press("Tab")
            result["saved"]["audio"] = save(page, "audio")
            RECEIPT.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf8")

        page.goto(BASE)
        page.get_by_role("button", name="Case Files", exact=True).click()
        page.get_by_text("3 of 3 saved cases", exact=True).wait_for(timeout=25000)
        if after_restart:
            result["restart_screenshot"] = shot(page, "restart-persistence")
        else:
            result["archive_screenshot"] = shot(page, "case-files")

        search = page.get_by_role("textbox", name="Search case number, employer or job title")
        search.fill("Bench Assistant")
        search.press("Enter")
        page.get_by_text("1 of 3 saved cases", exact=True).wait_for()
        page.get_by_role("button", name="View case").click()
        first_revision = page.get_by_role("radio", name="Revision 1", exact=True)
        first_revision.wait_for()
        if after_restart and not first_revision.is_checked():
            page.get_by_text("Revision 1", exact=True).click()
        page.get_by_text("Revision 1 · Text ·", exact=False).wait_for()
        page.locator(f'.st-key-json-{result["saved"]["text"]["investigation_id"]}').wait_for()
        old = downloaded(page, "Export Report")
        assert old["investigation_id"] == result["saved"]["text"]["investigation_id"]
        assert old["saved_case"]["revision"] == 1
        if after_restart:
            page.get_by_role("button", name="Reinvestigate", exact=True).click()
            page.get_by_text("Investigation saved as revision", exact=False).wait_for(timeout=230000)
            new = downloaded(page, "Export Report")
            assert new["saved_case"]["id"] == old["saved_case"]["id"] and new["saved_case"]["revision"] >= 2
            assert new["investigation_id"] != old["investigation_id"]
            page.get_by_text("Revision 1", exact=True).click()
            page.get_by_text("Revision 1 · Text ·", exact=False).wait_for()
            page.locator(f'.st-key-json-{old["investigation_id"]}').wait_for()
            current = downloaded(page, "Export Report")
            assert current == old
            result["revisions_screenshot"] = shot(page, "revision-history")
        page.get_by_role("button", name="Back to Case Files").click()
        search.fill("")
        search.press("Enter")
        page.get_by_role("combobox", name="Input type").click()
        page.get_by_role("option", name="Audio", exact=True).click()
        page.get_by_text("1 of 3 saved cases", exact=True).wait_for()
        page.get_by_role("combobox", name="Risk level").click()
        page.get_by_role("option", name="High risk", exact=True).click()
        page.get_by_text("1 of 3 saved cases", exact=True).wait_for()
        result["filter_screenshot"] = shot(page, "search-filter")
        if after_restart:
            page.get_by_role("button", name="Delete", exact=True).click()
            page.get_by_role("button", name="Delete case", exact=True).click()
            page.get_by_text("0 of 2 saved cases").wait_for()
            result["deletion_screenshot"] = shot(page, "case-deleted")
        assert not errors, errors
    result["passed_after_restart" if after_restart else "passed_before_restart"] = True
    RECEIPT.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf8")
    print("Case browser audit passed", "after restart" if after_restart else "before restart", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--after-restart", action="store_true")
    args = parser.parse_args()
    run(args.image, args.after_restart)
