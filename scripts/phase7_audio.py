"""Generate synthetic local recordings and measure real Whisper recognition."""

import json
from pathlib import Path
import re
import subprocess
from threading import Event, Thread
import wave

import numpy as np
import psutil

from backend.audio_input import audio_preview
from backend.content_risk import assess_content
from scripts.phase6_images import distance

ROOT = Path("data/evaluation/phase7-audio")
FEE = "You must pay a registration fee before the interview."
CASES = [
    ("plain", "Please submit your resume through the official careers portal.", 0, "David", [], ["careers portal"]),
    ("fee", FEE, 0, "Zira", ["advance_fee"], ["registration fee", "interview"]),
    ("warning", "Never pay a registration fee. Our company interviews every shortlisted applicant.", 0, "David", [], ["never pay", "registration fee"]),
    ("interview", "The interview will take place on Tuesday at the main office.", -1, "Zira", [], ["tuesday", "main office"]),
    ("fast", "Applicants must submit a processing fee before you can start.", 4, "David", ["advance_fee"], ["processing fee"]),
    ("slow", "Please bring the documents to the interview next week.", -4, "Zira", [], ["interview", "next week"]),
    ("private", "You must send your card security code before we schedule your interview.", 0, "David", ["financial_data_request"], ["card security code"]),
    ("promise", "Guaranteed employment with no interview or screening.", -1, "David", ["guaranteed_hiring"], ["guaranteed employment", "no interview"]),
    ("pressure", "Reply within ten minutes or lose your offer.", 1, "Zira", ["urgency_pressure"], ["ten minutes", "lose your offer"]),
    ("security", "Disable antivirus before opening the application tool.", 1, "David", ["suspicious_application"], ["disable antivirus"]),
    ("compensation", "Earn nine thousand dollars per day for doing no work.", -1, "Zira", ["unrealistic_compensation"], ["per day", "no work"]),
    ("incomplete", "Your interview is scheduled for", 1, "David", [], ["interview is scheduled"]),
    ("noisy", FEE, -1, "David", ["advance_fee"], ["registration fee"]),
    ("poor", "You must provide your banking password now.", 2, "Zira", ["financial_data_request"], ["banking password"]),
    ("silence", "", 0, "David", [], []),
    ("unsupported", "", 0, "David", [], []),
    ("too-long", "", 0, "David", [], []),
]
SYNTH = """
param([string]$InputFile, [string]$OutputFolder)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$voice = [System.Speech.Synthesis.SpeechSynthesizer]::new()
try {
  $rows = Get-Content -Raw -Encoding UTF8 -LiteralPath $InputFile | ConvertFrom-Json
  foreach ($row in $rows) {
    $voice.SelectVoice("Microsoft $($row.voice) Desktop")
    $voice.Rate = $row.rate
    $voice.SetOutputToWaveFile((Join-Path $OutputFolder ($row.id + '.wav')))
    $voice.Speak($row.text)
    $voice.SetOutputToNull()
  }
} finally { $voice.Dispose() }
"""


def build():
    ROOT.mkdir(exist_ok=True, parents=True)
    source = ROOT / "script.json"
    source.write_text(json.dumps([{"id": key, "text": value, "rate": rate, "voice": voice}
                                 for key, value, rate, voice, _, _ in CASES if value]), encoding="utf8")
    helper = ROOT / "synthesize.ps1"
    helper.write_text(SYNTH, encoding="utf8")
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                    "-File", str(helper.resolve()), str(source.resolve()), str(ROOT.resolve())], check=True)
    random = np.random.default_rng(17)
    for scenario, noise in (("noisy", 1550), ("poor", 4000)):
        sample = ROOT / f"{scenario}.wav"
        with wave.open(str(sample), "rb") as reader:
            settings = reader.getparams()
            original = np.frombuffer(reader.readframes(reader.getnframes()), dtype="<i2")
        noisy = np.clip(original.astype(float) + random.normal(0, noise, size=original.shape), -32768, 32767)
        with wave.open(str(sample), "wb") as writer:
            writer.setparams(settings)
            writer.writeframes(noisy.astype("<i2").tobytes())
    for name, seconds in (("silence", 2), ("too-long", 91)):
        with wave.open(str(ROOT / f"{name}.wav"), "wb") as writer:
            writer.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            writer.writeframes(bytes(2 * 16000 * seconds))
    (ROOT / "unsupported.wav").write_bytes(b"invalid local test data")


def indicators(text):
    return sorted(item.category for item in assess_content(text, use_llm=False).indicators
                  if item.certainty == "confirmed_in_text") if text else []


def normalize(text):
    return re.findall("[a-z0-9]+", text.casefold())


def run():
    build()
    peak = [0]
    stop = Event()

    def sample():
        parent = psutil.Process()
        while not stop.wait(0.1):
            for child in parent.children(recursive=True):
                try:
                    peak[0] = max(peak[0], child.memory_info().rss)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue

    thread = Thread(target=sample, daemon=True)
    thread.start()
    rows = []
    try:
        for name, expected, _, _, expected_flags, phrases in CASES:
            path = ROOT / f"{name}.wav"
            case = {"id": name, "reference": expected, "path": str(path), "expected_indicators": expected_flags}
            try:
                preview = audio_preview(path.read_bytes())
            except ValueError as error:
                assert name in {"unsupported", "too-long"}
                rows.append(case | {"rejected": str(error)})
                print(name, "rejected", flush=True)
                continue
            assert name not in {"unsupported", "too-long"}
            assert all(preview.text[s.start:s.end] == s.text for s in preview.segments)
            actual = normalize(preview.text)
            hits = [phrase for phrase in phrases if " ".join(normalize(phrase)) in " ".join(actual)]
            rows.append(case | {"preview": preview.model_dump(mode="json"),
                                "reference_rule_indicators": indicators(expected), "actual_indicators": indicators(preview.text),
                                "word_edits": distance(normalize(expected), actual), "words": len(normalize(expected)),
                                "critical_correct": len(hits), "critical_total": len(phrases), "critical_hits": hits})
            print(name, preview.seconds, preview.text, flush=True)
    finally:
        stop.set()
        thread.join()
    valid = [case for case in rows if "preview" in case]
    totals = {key: sum(row[key] for row in valid) for key in ("word_edits", "words", "critical_correct", "critical_total")}
    totals |= {"cases": len(rows), "valid": len(valid), "peak_worker_rss": peak[0],
               "expected_indicator_agreement": sum(row["expected_indicators"] == row["actual_indicators"] for row in valid),
               "transcription_only_indicator_agreement": sum(row["reference_rule_indicators"] == row["actual_indicators"] for row in valid),
               "reference_indicator_agreement": sum(row["reference_rule_indicators"] == row["expected_indicators"] for row in valid),
               "mean_seconds": sum(row["preview"]["seconds"] for row in valid) / len(valid)}
    print(totals, flush=True)
    (ROOT.parent / "phase7-audio.json").write_text(json.dumps({"metrics": totals, "cases": rows}, indent=2), encoding="utf8")


if __name__ == "__main__":
    run()
