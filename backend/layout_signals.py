"""Lossless layout hints for OCR-derived prose; never rewrite source evidence."""
import re

# Join only likely wrapped prose. Blank lines, bullet starts, sentence ends,
# and title/field boundaries are preserved. Replacing by equal-length spaces
# keeps every offset into the original advertisement unchanged.
_WRAP = re.compile(r"(?<=[^\s.!?;:])([ \t]*\r?\n[ \t]*)(?=[a-z])")


_HEADING = re.compile(r"(?i)^(?:(?:recruitment|job|application) )?(?:scam|fraud) (?:warning|alert|notice|prevention)\s*$|^(?:application instructions|to apply|responsibilities|qualifications|requirements|about the role)\s*$")


def layout_for_split(text):
    def replacement(match):
        previous = text[text.rfind('\n', 0, match.start()) + 1:match.start()].strip()
        if _HEADING.fullmatch(previous):
            return match.group(0)
        return ' ' * len(match.group(0))
    return _WRAP.sub(replacement, text)


def clause_for_matching(text):
    return ' '.join(text.split())
