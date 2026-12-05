"""Convert grounded investigation summaries to local Windows speech."""

import base64
import binascii
import hmac
import os
import secrets
import shutil
import subprocess

SIGNING_KEY = secrets.token_bytes(32)
SPEAK = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$speaker = [System.Speech.Synthesis.SpeechSynthesizer]::new()
$memory = [System.IO.MemoryStream]::new()
try {
    $voice = $speaker.GetInstalledVoices() | Where-Object {
        $_.Enabled -and $_.VoiceInfo.Culture.TwoLetterISOLanguageName -eq 'en'
    } | Select-Object -First 1
    if (-not $voice) { exit 5 }
    $speaker.SelectVoice($voice.VoiceInfo.Name)
    $speaker.SetOutputToWaveStream($memory)
    $inputBytes = [Convert]::FromBase64String([Console]::In.ReadToEnd().Trim())
    $speaker.Speak([Text.Encoding]::UTF8.GetString($inputBytes))
    $speaker.SetOutputToNull()
    $bytes = $memory.ToArray()
    [Console]::OpenStandardOutput().Write($bytes, 0, $bytes.Length)
} finally {
    $speaker.Dispose()
    $memory.Dispose()
}
"""


def sign_narration(text):
    payload = base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii")
    signature = hmac.digest(SIGNING_KEY, payload.encode("ascii"), "sha256").hex()
    return f"{payload}.{signature}"


def verify_narration(token):
    try:
        payload, signature = token.split(".", 1)
        message = payload.encode("ascii")
        expected = hmac.digest(SIGNING_KEY, message, "sha256").hex()
        if not hmac.compare_digest(expected, signature):
            raise ValueError
        text = base64.urlsafe_b64decode(message).decode("utf-8")
        if not 1 <= len(text) <= 2200:
            raise ValueError
        return text
    except (ValueError, UnicodeError, TypeError, binascii.Error) as error:
        raise ValueError("This speech request is invalid or the backend has restarted. Run the investigation again.") from error


def windows_voice():
    if os.name != "nt":
        return None
    return shutil.which("powershell.exe")


def speak(text):
    executable = windows_voice()
    if not executable:
        raise RuntimeError("Windows local speech synthesis is unavailable.")
    try:
        result = subprocess.run(
            [executable, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", SPEAK],
            input=base64.b64encode(text.encode("utf-8")), capture_output=True, timeout=25,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError("Windows could not finish the spoken report.") from error
    if result.returncode or not result.stdout.startswith(b"RIFF") or result.stdout[8:12] != b"WAVE":
        raise RuntimeError("Install an English Windows speech voice to listen to the report.")
    return result.stdout
