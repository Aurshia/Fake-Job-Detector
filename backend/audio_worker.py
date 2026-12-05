"""Decode and transcribe one audio upload from stdin, then release model memory."""

from io import BytesIO
import json
import sys

import av
import numpy as np

from backend.audio_input import MAX_DURATION, SAMPLE_RATE, audio_format
from backend.inputs import MAX_BYTES, MAX_TEXT


def decode(content):
    kind = audio_format(content)
    try:
        with av.open(BytesIO(content), format=kind, options={"enable_drefs": "0", "protocol_whitelist": "pipe"}) as audio:
            if audio.streams.video or len(audio.streams.audio) != 1:
                raise ValueError("Use an audio-only file containing one audio stream.")
            stream = audio.streams.audio[0]
            if not 1 <= stream.codec_context.channels <= 8 or not 1 <= stream.codec_context.sample_rate <= 192000:
                raise ValueError("The audio channel count or sample rate is unsupported.")
            if audio.duration and audio.duration > (MAX_DURATION + 0.05) * av.time_base:
                raise ValueError(f"Audio exceeds {MAX_DURATION} seconds.")
            resample = av.AudioResampler(format="fltp", layout="mono", rate=SAMPLE_RATE)
            chunks, length = [], 0
            for frame in audio.decode(stream):
                for sample in resample.resample(frame):
                    length += sample.samples
                    if length > MAX_DURATION * SAMPLE_RATE:
                        raise ValueError(f"Audio exceeds {MAX_DURATION} seconds.")
                    chunks.append(sample.to_ndarray()[0])
            for sample in resample.resample(None):
                length += sample.samples
                if length > MAX_DURATION * SAMPLE_RATE:
                    raise ValueError(f"Audio exceeds {MAX_DURATION} seconds.")
                chunks.append(sample.to_ndarray()[0])
            if not chunks or length < SAMPLE_RATE // 4:
                raise ValueError("Use at least a quarter second of readable audio.")
            return np.concatenate(chunks)
    except (av.FFmpegError, OSError, OverflowError) as error:
        raise ValueError("The uploaded file contains invalid or unsupported audio.") from error


def transcribe(samples, model_dir):
    duration = len(samples) / SAMPLE_RATE
    model_name = "Whisper Tiny English (CTranslate2 CPU INT8)"
    result = {"text": "", "segments": [], "duration": round(duration, 3), "model": model_name, "warnings": []}
    if float(np.max(np.abs(samples))) < 0.003:
        result["warnings"] = ["No audible speech was found."]
        return result
    from faster_whisper import WhisperModel

    model = WhisperModel(model_dir, device="cpu", compute_type="int8", cpu_threads=2, local_files_only=True)
    segments, _ = model.transcribe(samples, language="en", beam_size=3, vad_filter=False,
                                   condition_on_previous_text=False)
    text, spans = [], []
    cursor = 0
    for segment in segments:
        excerpt = segment.text.strip()
        if not excerpt or segment.no_speech_prob > 0.65 and segment.avg_logprob < -0.9:
            continue
        start = cursor + bool(text)
        cursor = start + len(excerpt)
        if cursor > MAX_TEXT:
            break
        text.append(excerpt)
        spans.append({"start_time": round(min(segment.start, duration), 3),
                      "end_time": round(min(segment.end, duration), 3),
                      "start": start, "end": cursor, "text": excerpt})
    result.update(text=" ".join(text), segments=spans)
    if not text:
        result["warnings"] = ["No speech could be confidently transcribed. Check the recording or supply corrected text."]
    return result


if __name__ == "__main__":
    try:
        input_bytes = sys.stdin.buffer.read(MAX_BYTES + 1)
        if len(input_bytes) > MAX_BYTES:
            raise ValueError("Audio exceeds 8 MiB.")
        result = transcribe(decode(input_bytes), sys.argv[1])
    except ValueError as error:
        sys.stdout.buffer.write(str(error).encode("utf-8"))
        raise SystemExit(2) from error
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False).encode("utf-8"))
