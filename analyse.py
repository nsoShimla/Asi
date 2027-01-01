"""Account for every scanned row, and pick factory particulars for Blocks A and B."""
import re

CIN = r"\b[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}\b"
PATTERNS = {"CIN": CIN, "Email": r"[\w.+-]+@[\w-]+\.[\w.]+",
            "Mobile": r"(?<![\d,.])(?:\+91[- ]?)?[6-9]\d{9}(?![\d,.])"}

def _key(text):
    return re.sub(r"[^a-z]", "", str(text).lower())

def identity(figures):
    """{Blk B row label: (value, page)}; only what is printed in the scan."""
    found = {}
    for row in figures:
        text = " ".join(row["cells"])
        for name, pattern in PATTERNS.items():
            m = re.search(pattern, text)
            if m and name not in found: found[name] = (m[0], row["page"])
        m = re.search(r"(?:year ended|as at)\s+(.{0,25}?\b20\d\d)", text, re.I)
        if m and "Accounting year" not in found: found["Accounting year"] = ("Year ended " + m[1], row["page"])
    return found

def review(result):
    """One entry per scanned row: (file, page, row, where it went)."""
    used = {}
    for x in result.get("unmatched", []): used[_key(x.get("item"))] = "Decisions: choose a place"
    for x in result.get("items", []): used[_key(x.get("source"))] = "Schedule " + x["code"]
    for x in result.get("lines", []): used[_key(x.get("particulars"))] = "Schedule " + x["code"]
    for x in result.get("assets", []): used[_key(x["asset"])] = f"Blk C item {x['item']}"
    used.pop("", None)
    ids = {v for v, _ in identity(result.get("figures", [])).values()}
    for row in result.get("figures", []):
        label = next((c for c in row["cells"] if re.search(r"[A-Za-z]{3}", c)), "")
        where = used.get(_key(label))
        if not where and any(v in " ".join(row["cells"]) for v in ids): where = "Blk B particulars"
        yield row.get("file", ""), row["page"], " | ".join(row["cells"]), where or "NOT USED: check"
