"""Install the English Tiny Whisper weights explicitly before local use."""

import truststore
from dotenv import load_dotenv
from huggingface_hub import snapshot_download

from backend.audio_input import model_path


if __name__ == "__main__":
    load_dotenv()
    truststore.inject_into_ssl()
    target = model_path()
    snapshot_download("Systran/faster-whisper-tiny.en", local_dir=target,
                      allow_patterns=["config.json", "model.bin", "tokenizer.json", "vocabulary.*"])
    print(f"Installed Whisper Tiny English in {target}")
