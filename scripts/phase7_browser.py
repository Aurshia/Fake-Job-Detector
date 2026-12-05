"""Test an actual audio upload, correction and unified assessment in Edge."""

import argparse
from io import BytesIO
from pathlib import Path
import json
from time import perf_counter
import wave

from playwright.sync_api import sync_playwright

from scripts.phase2_integration import downloaded
from scripts.phase7_audio import ROOT


def run(spoken=False):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", headless=True)
        page = browser.new_page(accept_downloads=True, viewport={"width": 1440, "height": 1250})
        errors = []
        media_cancellations = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda error: errors.append(error.text) if error.type == "error" else None)

        def failed(request):
            if spoken and request.url.endswith(".wav") and request.failure == "net::ERR_ABORTED":
                media_cancellations.append(request.failure)
            else:
                errors.append({"url": request.url, "reason": request.failure})

        page.on("requestfailed", failed)
        page.on("response", lambda response: errors.append(response.status) if response.status >= 400 else None)
        page.goto("http://127.0.0.1:8765")
        page.get_by_role("button", name="New Investigation", exact=True).click()
        page.get_by_text("Audio", exact=True).click()
        page.locator('input[type="file"]').set_input_files(str(ROOT / "fee.wav"))
        submit = page.get_by_role("button", name="Transcribe audio", exact=True)
        assert not submit.is_enabled()
        page.get_by_role("checkbox", name="I’m authorized to submit this recording.").press("Space")
        started = perf_counter()
        submit.click()
        field = page.get_by_role("textbox", name="Review and correct extracted text", exact=True)
        field.wait_for(timeout=100000)
        original = field.input_value()
        assert "registration fee" in original.casefold()
        corrected = original + "\nCompany: Fictional Agency"
        field.fill(corrected)
        field.press("Tab")
        page.get_by_role("button", name="Investigate Job", exact=True).click()
        result = page.locator(".js-investigation")
        result.get_by_text("High fraud risk", exact=True).wait_for(timeout=180000)
        report = downloaded(page, "Download investigation JSON")
        assert report["input_review"]["kind"] == "audio" and report["corrected_text"] == corrected
        assert report["input_review"]["original_text"] == original
        assert report["input_review"]["segments"] and "registration fee" in report["content"]["indicators"][0]["evidence"][0]["excerpt"]
        assert report["source"]["page"] is None
        page.get_by_text("Input text and corrections", exact=True).click()
        assert page.get_by_text("Timestamps for the original transcript").is_visible()
        image = Path("data/evaluation/phase7-audio-browser.png")
        result.evaluate("(node) => node.scrollIntoView({block:'start'})")
        page.screenshot(path=image, full_page=True, animations="disabled")
        playback = None
        if spoken:
            speech_started = perf_counter()
            page.get_by_role("button", name="Listen to Report", exact=True).click()
            player = page.locator("audio")
            player.wait_for(timeout=30000)
            media = page.request.get(player.get_attribute("src"))
            assert media.ok and "audio/wav" in media.headers["content-type"]
            with wave.open(BytesIO(media.body()), "rb") as recording:
                seconds = recording.getnframes() / recording.getframerate()
                assert recording.getframerate() == 22050 and seconds > 10
            player.evaluate("audio => audio.play()")
            page.wait_for_function("document.querySelector('audio').currentTime > 0")
            player.evaluate("audio => audio.pause()")
            page.get_by_text("Spoken report transcript", exact=True).click()
            assert page.get_by_text(report["narration"], exact=True).is_visible()
            assert "High fraud risk" in report["narration"] and "unverified" in report["narration"].lower()
            image = Path("data/evaluation/phase8-spoken-report.png")
            page.screenshot(path=image, full_page=True, animations="disabled")
            page.get_by_role("button", name="Stop playback").click()
            player.wait_for(state="detached")
            audio_path = Path("data/evaluation/phase8-spoken-report.wav")
            audio_path.write_bytes(media.body())
            playback = {"duration": seconds, "elapsed": round(perf_counter()-speech_started, 3),
                        "wav": str(audio_path), "play_pause_stop": True}
        assert not errors, errors
    receipt = {"status": "passed", "seconds": round(perf_counter()-started, 3), "report": report,
               "screenshot": str(image), "errors": errors, "media_cancellations": media_cancellations,
               "playback": playback}
    name = "phase8-spoken-browser.json" if spoken else "phase7-browser.json"
    Path("data/evaluation", name).write_text(json.dumps(receipt, ensure_ascii=False, indent=2),
                                                         encoding="utf-8")
    print("Actual authorized audio upload, correction and risk decision passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spoken", action="store_true")
    run(parser.parse_args().spoken)
