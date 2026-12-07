"""One-time public weights download; no job data is transmitted."""
import hashlib
from pathlib import Path
from huggingface_hub import snapshot_download
from backend.fraud_classifier import MODEL_ID, REVISION, MODEL_DIR, load_local

EXPECTED_SHA = '56b89067a4e60362f498f39b7067020911618fad37d64fa23a5f959a04fd4080'

def main():
    snapshot_download(repo_id=MODEL_ID, revision=REVISION, local_dir=str(MODEL_DIR),
        allow_patterns=['config.json','model.safetensors','tokenizer.json','tokenizer_config.json',
                        'special_tokens_map.json','added_tokens.json','spm.model'])
    weights = MODEL_DIR / 'model.safetensors'
    with weights.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest() != EXPECTED_SHA:
            raise RuntimeError('Downloaded weights failed integrity check.')
    load_local()
    print('Local classifier loaded successfully:', MODEL_ID)

if __name__ == '__main__': main()
