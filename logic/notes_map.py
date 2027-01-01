"""Read note schedules before mapping face totals. All values are full rupees."""
import re
from .common import row
from extract import _amounts, _split_row

# P&L note rows. Keep patterns narrow: do not treat employee contributions as employer cost.
RULES = [
    ("employee benefit", r"director|staff|salaries.*", "E_10"),
    ("employee benefit", r"(epf|esi).*employer contribution", "E_12"),
    ("employee benefit", r"staff welfare.*", "E_13"),
    ("depreciation and amorti", r"depreciation", "C_13_dep"),
    ("raw material", r"indigenous", "H_11"),
]
_HEADS = re.compile(
    r"employee benefit|financial? cost|depreciation and amorti|other expenses|"
    r"value of raw material|value of imports|change in inventor|"
    r"cash\s*(?:&|and)\s*cash equivalents|short.?term loans\s*(?:&|and)\s*advances|"
    r"other current assets|trade receivables|trade payables|short.?term borrowing|"
    r"other current liabilities|short.?term provisions", re.I)


# face statements and other headings end a note, so their rows are never added to it
_FACE_PAGE = re.compile(r"equity (?:and|&) liabilities|earnings? per (?:equity )?share", re.I)
_END_NOTE = re.compile(r"^\s*(?:[ivx\d]+[.)]\s*)?(?:balance sheet|statement of profit|non.?current|current assets$|"
                       r"property,? plant|inventories|equity|share capital|reserves|revenue from|cash flow)", re.I)

def _once(lines):
    """Drop a line read twice, and a subtotal that repeats the lines beside it."""
    kept, seen = [], set()
    for n, v, m in lines:
        key = (re.sub(r"\W", "", n.lower()), v)
        if key not in seen:
            seen.add(key); kept.append((n, v, m))
    for x in sorted(kept, key=lambda x: -abs(x[1])):
        rest = [y[1] for y in kept if y is not x]
        named = re.search(r"^(sub.?total|trade receivables?|sundry debtors)\b", x[0].strip(), re.I)
        if named and x[1] and rest and abs(sum(rest) - x[1]) <= 2:
            return [y for y in kept if y is not x]
    return kept

def read_notes(pages):
    found, section, note = {}, "", ""
    # Separate balance-sheet note values by their printed note heading.  The current
    # year amount is the first monetary column; note headings, not fuzzy row matches,
    # determine the ASI destination.
    note_values = {"D_8": [], "D_9": [], "D_10": [], "D_12": [], "D_13": [], "D_14": []}
    section_totals = {}
    for pn, page in enumerate(pages):
        if _FACE_PAGE.search(" ".join(str(b.get("text") or " ".join(map(str, b.get("cells") or []))) for b in page)):
            section = ""
            continue
        for block in page:
            text = block.get("text") or " ".join(block.get("cells", []))
            label, amount = row(block)
            head = _HEADS.search(text)
            if head and (not amount or "raw material" in text.lower() or "cash" in text.lower()
                         or "trade receivable" in text.lower() or "trade payable" in text.lower()
                         or "current assets" in text.lower() or "current liabilities" in text.lower()
                         or "borrowing" in text.lower()):
                section = re.sub(r"[-\u2013\s]+", " ", head[0].lower())
                number = re.search(r"\bnote\s*(?:no\.?)?\s*[-:]?\s*(\d{1,2})\b|^\s*(\d{1,2})[.\s]+(?=[A-Za-z])", text, re.I)
                note = (number[1] or number[2]) if number else ""
                if "raw material" in section: section = "raw material"
                if not amount: continue
            if not head and _END_NOTE.search(label or text):
                section = ""
                continue
            if not label or amount is None:
                continue
            low = label.strip().lower()
            if 2000 <= amount <= 2099 and re.search(r"as at|march|year", low): continue
            cells = _split_row(block.get("cells") or [])
            meta = {"prev": _amounts(cells)[1] if cells else None, "note": note,
                    "page": pn + 1, "statement": "Notes to accounts"}
            if re.match(r"^(total|grand total)\b", low):
                key = ("D_10" if ("short term loans" in section or "other current assets" in section)
                       else "D_14" if ("other current liabilities" in section or "short term provisions" in section)
                       else "D_8" if "cash" in section else "D_9" if "trade receivables" in section
                       else "D_12" if "trade payables" in section else "D_13" if "borrowing" in section else None)
                if key: section_totals[key] = section_totals.get(key, 0) + amount
                continue
            if re.fullmatch(r"finance costs?", low, re.I):
                out_finance = amount
                found[("F_10", -1, "finance")] = amount
            # Note 15: cash and cash equivalents. Individual accounts are retained;
            # total may differ by a few rupees because of rounding.
            if "advances from customer" in low or "advance from customer" in low:
                note_values["D_12"].append((label, amount, meta))
            elif "cash" in section and ("hand" in low or "deposit" in low or "bank" in low or "sbi" in low):
                note_values["D_8"].append((label, amount, meta))
            elif "trade receivables" in section and ("trade receivable" in low or "debtor" in low):
                note_values["D_9"].append((label, amount, meta))
            elif "short term loans" in section:
                if any(x in low for x in ("advance recoverable", "advances recoverable", "gst recoverable", "balance with revenue", "advance tax")):
                    note_values["D_10"].append((label, amount, meta))
            elif "other current assets" in section:
                note_values["D_10"].append((label, amount, meta))
            elif "trade payables" in section:
                if "trade payable" in low:
                    note_values["D_12"].append((label, amount, meta))
            elif "short term borrowing" in section:
                if "bank" in low or "borrowing" in low:
                    note_values["D_13"].append((label, amount, meta))
            elif "other current liabilities" in section:
                if "advances from customer" in low or "advance from customer" in low:
                    note_values["D_12"].append((label, amount, meta))
                else:
                    note_values["D_14"].append((label, amount, meta))
            elif "short term provisions" in section:
                note_values["D_14"].append((label, amount, meta))

            for i, (sec, pattern, code) in enumerate(RULES):
                if section.startswith(sec) and re.fullmatch(pattern, label.strip(), re.I):
                    # E_12 is employer contributions only. Employee contribution rows
                    # in Form 3CD clause 20(b) are never accepted here.
                    found[(code, i, label.lower())] = amount
    out = {}
    for (code, _, _), amount in found.items(): out[code] = round(out.get(code, 0) + amount)
    for code, lines in note_values.items():
        lines = _once(lines)
        if lines:
            out[code] = round(section_totals[code] if code == "D_10" and code in section_totals else sum(v for _, v, _ in lines))
            out[code + "_lines"] = [{"particulars": n, "amount": v, **m} for n, v, m in lines]
    # D10 is the sum of Note 16 and Note 17; each note's printed total is authoritative.
    if "D_10" in section_totals:
        out["D_10"] = round(section_totals["D_10"])
    return out


def used(label):
    return any(re.fullmatch(p, label.strip(), re.I) for _, p, _ in RULES)


def apply(result, values):
    from asi.blocks import build_totals
    from asi.derive_pl import derive_pl
    from asi.scrutiny import scrutiny
    V = result["V"]
    for code, value in values.items():
        if code.endswith("_lines"): continue
        # Note 15 components can differ from the balance-sheet face total by ₹10
        # due to rounding. Preserve the audited face total within that tolerance.
        if code == "D_8" and V.get("D_8") is not None and abs(int(V["D_8"]) - int(value)) <= 10:
            value = int(V["D_8"])
        if code == "E_10":   # a subtotal code is rebuilt from E_4..E_9: keep salaries in E_8
            paid = any(x["code"] in ("E_4", "E_8") and "salar" in x.get("particulars", "").lower()
                       for x in result["fill"].get("lines", []))
            if not paid and any(V.get(k) for k in ("E_4", "E_5", "E_7", "E_8", "E_9")):
                code = "E_8"
                value += int(V.get("E_8") or 0)
        V[code] = value
        result["fill"]["filled"][code] = {"value": value, "source": "balance-sheet face total + note breakdown" if code == "D_8" else "notes to accounts"}
    # Keep line-level provenance visible for D8 and other note-derived items.
    for code, lines in values.items():
        if code.endswith("_lines"):
            base = code[:-6]
            # the note breakdown replaces the face line, so nothing is listed twice
            result["fill"]["lines"] = [x for x in result["fill"].get("lines", []) if x["code"] != base]
            prevs = [x.get("prev") for x in lines]
            if base + "_open" not in V and None not in prevs: V[base + "_open"] = round(sum(prevs))
            for line in lines:
                result["fill"].setdefault("lines", []).append({"code": base, **line})
    build_totals(V)
    result["fill"]["warnings"] = [w for w in result["fill"]["warnings"] if w["item"] != "P&L"]
    result["derived"], result["scrutiny"] = derive_pl(V), scrutiny(V)
