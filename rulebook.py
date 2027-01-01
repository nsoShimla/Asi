"""Item-wise include / exclude instructions from the ASI Instruction Manual 2026 (data/manual_rules.json)."""
import json, os, re

with open(os.path.join(os.path.dirname(__file__), "data", "manual_rules.json"), encoding="utf-8") as f:
    RULES = json.load(f)

_NOT = re.compile(r"\bnot\b|exclud|should be (?:shown|reported|included|recorded) (?:in|under|against)|rather than|instead", re.I)
_COMMON = set("expenses expense other charges charge paid payable receivable amount total account from with and the for "
              "on of to net loss income cost stock value work items item".split())

def _entry(code):
    m = re.match(r"([A-N]_\d+)", str(code))
    return RULES.get(m[1]) if m else None

def text(code):
    e = _entry(code)
    return f"Manual, PDF page {e['page']}:\n{e['text']}" if e else ""

def check(code, label):
    """The manual sentence to read when this item's exclusions mention the ledger line, else ''."""
    e = _entry(code)
    words = [w for w in re.findall(r"[a-z]{3,}", str(label).lower()) if w not in _COMMON]
    if not e or not words: return ""
    for s in re.split(r"(?<=[.;])\s+|•", " ".join(e["text"].split())):
        if _NOT.search(s) and all(re.search(rf"\b{w}", s, re.I) for w in words):
            return f"p.{e['page']}: {s.strip()}"
    return ""
