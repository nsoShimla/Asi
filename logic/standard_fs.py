"""Exact reader for the standard typed statement layout (has a text layer, no OCR).
Rows are placed by their printed label, and every note is checked against its printed total."""
import re

NUM = r"(\(?\d{1,3}(?:,\d{2,3})*\)?|\u2014)"
ROW = re.compile(rf"^(.*?)\s*{NUM}\s+{NUM}$")

def _n(s):
    if s == "\u2014": return 0
    v = int(s.strip("()").replace(",", ""))
    return -v if s.startswith("(") else v

def _text(path):
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        return [p.extract_text() or "" for p in pdf.pages]

def detect(path):
    if not path.lower().endswith(".pdf"): return False
    try: t = " ".join(_text(path))
    except Exception: return False
    return all(x in t for x in ("Statement of Profit and Loss", "Note 12: Cost of materials consumed", "Note 17: Other expenses"))

# label pattern, ASI item (None = the officer decides), note
MAP = [
 (r"Inventories: (raw|packing) materials", "D_1", 5), (r"Inventories: finished goods", "D_6", 5),
 (r"\(Note 6\)", "D_9", 6), (r"Cash in hand", "D_8", 7),
 (r"Short-term loans and advances \(Note 8\)|Advance to suppliers.*|Security deposit|Prepaid expenses|Other receivables", "D_10", 9),
 (r"Creditors other than MSME|Micro and small enterprises", "D_12", 2),
 (r"Scheme to customer payable|Employee dues|Statutory dues payable|Expenses payable", "D_14", 3),
 (r"Interest income", "G_10", 11), (r"Raw materials consumed", "H_11", 12), (r"Packing materials consumed", "H_14", 12),
 (r"Direct expenses", None, 12), (r"Salaries, wages and bonus", "E_8", 14), (r"Provident and other funds", "E_12", 14),
 (r"Staff welfare", "E_13", 14), (r"Bank charges \(Note 15\)", "F_3", 15), (r"Depreciation and amortisation \(Note 16\)", "C_13_dep", 16),
 (r"Insurance", "F_5", 17), (r"Repairs and maintenance|Vehicle running and maintenance", "F_2ii", 17),
 (r"Rates and taxes|Scheme, discount and damages", None, 17),
 (r"Printing and stationery|Postage and courier|Guest house expenses|Staff recruitment|Travelling|Subscription and membership|"
  r"Security service charges|Clearing, forwarding and freight|Advertisement and publicity|Auditor expenses|Business promotion|"
  r"Commission|Legal and professional charges|Business auxiliary services|Payment to auditors: .*|Miscellaneous", "F_3", 17),
]
CONFIRM = {"E_8": "salaries, wages and bonus are one figure: split into E_4, E_7, E_8 and E_11",
           "F_2ii": "repairs are one figure: move any building repairs to F_2i",
           "F_3": "bank charges kept with the printed (negative) sign, and freight may include inward (F_12): confirm"}
ASSETS = {"Freehold land": 1, "Buildings": 3, "Plant and machinery": 4, "Electrical installations": 4, "Furniture and fixtures": 10,
          "Office equipment": 10, "Lab equipment": 4, "Air conditioner": 10, "Computers": 7, "Computer software": 8,
          "Plant and machinery under construction": 12}

def read(path):
    rows, cost, dep, pages = [], {}, {}, _text(path)
    part = ""
    for pn, page in enumerate(pages, 1):
        held = ""
        for line in page.split("\n"):
            line = line.strip()
            if line.startswith("4A."): part = "cost"
            elif line.startswith("4B."): part = "dep"
            elif line.startswith("Note 5"): part = ""
            if part == "cost":
                m = re.match(rf"^(.*?)\s+{NUM}\s+{NUM}\s+{NUM}$", line)
                if m: cost[m[1]] = [_n(x) for x in m.groups()[1:]]
                continue
            if part == "dep":
                m = re.match(rf"^(.*?)\s*{NUM}\s+{NUM}\s+{NUM}\s+{NUM}$", line)
                if m: dep[m[1] or held] = [_n(x) for x in m.groups()[1:]]
                held = line
                continue
            m = ROW.match(line)
            if m: rows.append((f"{held} {m[1]}".strip() if m[1].startswith(("(", "brackets")) else m[1], _n(m[2]), _n(m[3]), pn))
            held = line
    return rows, cost, dep, len(pages)

def build(path):
    rows, cost, dep, pages = read(path)
    lines, unmatched, problems, V, used = [], [], [], {}, {}
    for label, now, was, pn in rows:
        if pn < 4: continue                      # summary and face pages repeat the notes
        for pat, code, note in MAP:
            if re.fullmatch(pat, label) or (pat.startswith(r"\(Note") and label.endswith("(Note 6)")):
                used[label] = (now, was)
                if code is None:
                    unmatched.append({"item": label, "why": "no item matched - decide the ASI item", "amount": now, "previous": was})
                else:
                    lines.append({"code": code, "particulars": label, "amount": now, "prev": was,
                                  "note": str(note), "page": pn, "statement": "Notes to accounts"})
                break
    face = {}
    for label, now, was, pn in rows:
        if pn in (2, 3): face.setdefault(re.sub(r"\s+\d{1,2}$", "", label), (now, was))
    def check(name, got, printed):
        want = face.get(printed)
        for k, year in enumerate(("this year", "previous year")):
            if not want or abs(got[k] - want[k]) > 2:
                problems.append({"item": name, "why": f"{year}: rows read {got[k]:,}, printed {want[k] if want else 'not found'}"})
    def total(*labels):
        found = [v for l, v in used.items() if any(re.search(p, l) for p in labels)]
        return [sum(v[k] for v in found) for k in (0, 1)]
    check("D_1/D_6", total("^Inventories:"), "Inventories")
    check("D_14", total("Scheme to customer", "Employee dues", "Statutory", "Expenses payable"), "Other current liabilities")
    check("D_10", total("Advance to", "Security deposit", "Prepaid", "Other receivables"), "Other current assets")
    check("Note 12", total("materials consumed", "Direct expenses"), "Cost of materials consumed")
    check("Note 14", total("Salaries", "Provident", "Staff welfare"), "Employee benefits expense")
    other = [(l, a, b) for l, a, b, pn in rows if pn >= 7 and l in used and any(n == 17 and re.fullmatch(p, l) for p, _, n in MAP)]
    check("Note 17", [sum(x[1] for x in other), sum(x[2] for x in other)], "Other expenses")
    unmatched.append(dict(zip(("item", "why", "amount", "previous"), ("Branch balance", "not placed: decide whether it belongs in D_10", *face.get("Branch balance", (0, 0))))))
    for code, why in CONFIRM.items(): problems.append({"item": code, "why": why})

    for l in lines:
        c = l["code"]
        V[c] = V.get(c, 0) + l["amount"]
        V[c + "_open"] = V.get(c + "_open", 0) + l["prev"]
    for c in [k for k in V if k.startswith("D_") and not k.endswith("_open")]: V[c + "_close"] = V[c]
    revenue, change = face["Revenue from operations"], face["Changes in inventories (finished goods)"]
    for c, k in (("J_1_G", (0, 0)), ("J_1_M", change)):
        V[c], V[c + "_open"] = revenue[0] - k[0], revenue[1] - k[1]
    lines.append({"code": "J_1_G", "particulars": "Revenue from operations", "amount": revenue[0], "prev": revenue[1], "page": 3})
    sources = {}
    for l in lines: sources.setdefault(l["code"], []).append(l["particulars"])
    sources["J_1_M"] = ["Sales + finished stock change"]
    items = [{"code": c, "value": V[c], "previous": V[c + "_open"], "source": ", ".join(s)} for c, s in sources.items()]
    assets = []
    for name, item in ASSETS.items():
        key = next((k for k in cost if k == name or k == name + " (intangible)"), None)
        if not key: continue
        o, add, close = cost[key]
        year, to_date = (dep.get(name) or dep.get(name + " (intangible)") or [0, 0])[:2]
        if name == "Computer software": year, to_date = next((v[:2] for k, v in dep.items() if k.startswith(("(intangible", "Computer software"))), [0, 0])
        assets.append({"asset": name, "item": item, "page": 5, "opening": o, "revaluation": 0, "addition": add,
                       "deduction": 0, "dep_start": to_date - year, "dep_year": year, "adjustment": 0})
    if cost.get("Total"):
        got, want = sum(x["opening"] + x["addition"] for x in assets), cost["Total"][2]
        if got != want: problems.append({"item": "C", "why": f"asset cost read {got:,}, printed {want:,}"})
    return V, items, lines, unmatched, problems, assets, pages

def result(path, unit, name):
    """The same result shape the scanner path saves."""
    import base
    from pipeline import ENTRIES
    from asi.blocks import build_totals
    from asi.derive_pl import derive_pl
    from asi.scrutiny import scrutiny
    V, items, lines, unmatched, problems, assets, pages = build(path)
    build_totals(V)
    ins = base.load() if hasattr(base, "load") else None
    for i in items:
        i["name"] = ENTRIES.get(i["code"], {}).get("name", "")
        i["guide"] = base.guide(ins[0] if isinstance(ins, tuple) else ins, i["code"])[1] if ins else ""
    return {"unit": unit, "file": name, "pages": pages, "note": "Read from the typed text, no OCR.", "items": items,
            "lines": [{**x, "document": name} for x in lines], "assets": assets, "figures": [], "unmatched": unmatched,
            "problems": problems, "scrutiny": scrutiny(V), "pl": derive_pl(V)}
