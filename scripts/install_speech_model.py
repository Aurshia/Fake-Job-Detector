"""Install the English Tiny Whisper weights explicitly before local use."""

from pathlib import Path

import truststore
from huggingface_hub import snapshot_download


if __name__ == "__main__":
    truststore.inject_into_ssl()
    target = Path(__file__).resolve().parents[1] / "models" / "whisper-tiny-en"
    snapshot_download("Systran/faster-whisper-tiny.en", local_dir=target,
                      allow_patterns=["config.json", "model.bin", "tokenizer.json", "vocabulary.*"])
    print(f"Installed Whisper Tiny English in {target}")
