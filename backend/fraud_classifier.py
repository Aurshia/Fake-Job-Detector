"""Local, optional English zero-shot second opinion. Not a probability of fraud."""
import math
import os
import re
from functools import lru_cache
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Literal
from pydantic import BaseModel, Field

MODEL_ID = 'MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33'
REVISION = '262ae02f29173eec1c250f90804dc7edc677dcff'
MODEL_DIR = Path(__file__).resolve().parents[1] / 'models' / 'fraud-zeroshot'
HYPOTHESES = ('This is a deceptive recruitment solicitation.', 'This is an ordinary job advertisement.')
THRESHOLD = 0.85  # fixed experimental review threshold; not calibrated
WINDOW = 384
STRIDE = 320
MAX_WINDOWS = 32
LOCK = Lock()

class FraudSignal(BaseModel):
    status: Literal['disabled','unavailable','unsupported_language','insufficient_text','partial','complete']
    model: str = MODEL_ID
    revision: str = REVISION
    score: float | None = Field(default=None, ge=0, le=1)
    review_recommended: bool = False
    threshold: float = THRESHOLD
    windows: int = 0
    seconds: float = 0
    note: str = 'Experimental wording signal, not evidence of vacancy authenticity or a calibrated probability.'


def enabled():
    return os.getenv('JOBSHIELD_FRAUD_CLASSIFIER', '').strip().lower() in {'1','true','yes'}


def supported_text(text):
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 30 or len(text.split()) < 10:
        return 'insufficient_text'
    if sum(c.isascii() for c in letters) / len(letters) < .9:
        return 'unsupported_language'
    # Conservative English cues. Roman Urdu can still be mistaken for English;
    # explicitly document the limitation, rather than treating all Latin text as English.
    words = set(re.findall(r'[a-z]+', text.lower()))
    if len(words & {'the','and','for','with','you','your','must','are','will','apply','job','work','role','to','of','in','is','we','our'}) < 2:
        return 'unsupported_language'
    return None


@lru_cache(maxsize=1)
def load_local():
    import torch
    from transformers import AutoTokenizer, AutoModelForSequenceClassification
    if not (MODEL_DIR / 'model.safetensors').is_file():
        raise FileNotFoundError('Install the classifier first.')
    tokenizer = AutoTokenizer.from_pretrained(str(MODEL_DIR), local_files_only=True, trust_remote_code=False)
    model = AutoModelForSequenceClassification.from_pretrained(str(MODEL_DIR), local_files_only=True,
                trust_remote_code=False, use_safetensors=True, torch_dtype=torch.float32).to('cpu').eval()
    labels = {str(k).lower(): v for k,v in model.config.label2id.items()}
    if labels != {'entailment':0,'not_entailment':1}:
        raise ValueError('Unexpected classifier label mapping.')
    return tokenizer, model


def local_scores(text):
    import torch
    tokenizer, model = load_local()
    ids = tokenizer.encode(text, add_special_tokens=False, truncation=False, verbose=False)
    starts = list(range(0, len(ids), STRIDE))
    if len(starts) > 1 and starts[-2] + WINDOW >= len(ids):
        starts.pop()
    scores = []
    for start in starts[:MAX_WINDOWS]:
        premise = tokenizer.decode(ids[start:start+WINDOW], skip_special_tokens=True)
        pairs = tokenizer([premise]*2, list(HYPOTHESES), return_tensors='pt', padding=True,
                          truncation='only_first', max_length=512)
        with torch.inference_mode():
            logits = model(**pairs).logits
            # Relative entailment support for the two fixed hypotheses. Not calibrated.
            scores.append(float(torch.softmax(logits[:,0], dim=0)[0]))
    return scores, len(starts) > MAX_WINDOWS


def classify(text, *, force=False, scorer=None):
    start = perf_counter()
    if not force and not enabled():
        return FraudSignal(status='disabled')
    if reason := supported_text(text):
        return FraudSignal(status=reason)
    try:
        with LOCK:
            scores, partial = (scorer or local_scores)(text)
        if not scores or any(not math.isfinite(x) or not 0 <= x <= 1 for x in scores):
            raise ValueError('Invalid output')
        score = max(scores)
        return FraudSignal(status='partial' if partial else 'complete', score=score,
                           review_recommended=score >= THRESHOLD, windows=len(scores),
                           seconds=round(perf_counter()-start,3))
    except Exception:
        # No user text or raw exception is emitted, and existing fraud checks still run.
        return FraudSignal(status='unavailable', seconds=round(perf_counter()-start,3),
                           note='Local classifier unavailable. Existing Qwen and rule checks remain separate.')
