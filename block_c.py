"""Read the company's fixed asset schedule (Companies Act books) for ASI Block C.
A row is accepted only when its own arithmetic agrees, so tax annexures and misread rows are not used."""
import re

# first match wins
KINDS = [(12, r"capital work|cwip"), (2, r"land (develop|improv)"), (1, r"\bland\b"), (3, r"building|\bsheds?\b|\broads?\b|borewell"),
         (6, r"pollution|effluent|\betp\b"), (8, r"software"), (7, r"computer|laptop|server|mobile|telephone"),
         (5, r"vehicle|\bcar\b|truck|scooter|motor ?cycle|fork ?lift"), (9, r"patent|trade ?mark|goodwill|research|licen"),
         (4, r"plant|machin|tool|\bdies?\b|electric|\blab|equipment(?!.*office)|generator"), (10, r".")]
KEYS = ("opening", "revaluation", "addition", "deduction", "dep_start", "dep_year", "adjustment")

def _num(cell):
    s = str(cell).strip().replace(",", "").replace(" ", "")
    if s in ("-", "\u2013", "\u2014", "nil", "Nil"): return 0.0
    m = re.fullmatch(r"(\()?(-?\d+(?:\.\d+)?)(?(1)\))", s)
    return (-float(m[2]) if m[1] else float(m[2])) if m else None

def _fit(n):
    """Try the usual column layouts: with or without revaluation, adjustment and last year's net."""
    near = lambda a, b: abs(a - b) <= 2
    for reval in (0, 1):
        for adj in (1, 0):
            size = 8 + reval + adj
            for extra in (0, 1):               # previous year net column
                if len(n) != size + extra: continue
                v = iter(n)
                o = next(v); r = next(v) if reval else 0.0
                a, d, c, do, dy = (next(v) for _ in range(5))
                da = next(v) if adj else 0.0
                dc, net = next(v), next(v)
                d, da = abs(d), abs(da)
                if near(o + r + a - d, c) and near(do + dy - da, dc) and near(c - dc, net):
                    return dict(zip(KEYS, (o, r, a, d, do, dy, da)))
    return None

def read(pages):
    """pages: [[{'cells': [...]} or {'text': ...}]] already in rupees. Returns (rows, unread)."""
    rows, unread, seen = [], [], set()
    for pn, page in enumerate(pages, 1):
        if tax_page(page): continue
        for block in page:
            cells = [str(c).strip() for c in block.get("cells") or []]
            at = next((i for i, c in enumerate(cells) if re.search(r"[A-Za-z]{3}", c)), None)
            if at is None: continue
            label = cells[at]
            nums = [x for x in map(_num, cells[at + 1:]) if x is not None]
            key = re.sub(r"\W", "", label.lower())
            if key in seen or re.search(r"total|previous year", label, re.I): continue
            item = next(k for k, p in KINDS if re.search(p, label, re.I))
            fit = _fit(nums)
            if not fit and item == 12 and len(nums) == 2:
                fit = dict(dict.fromkeys(KEYS, 0.0), opening=nums[1], addition=max(nums[0] - nums[1], 0),
                           deduction=max(nums[1] - nums[0], 0))
            if fit and any(fit.values()):
                seen.add(key); rows.append({"asset": label, "item": item, "page": pn, **fit})
            elif len(nums) >= 8:
                unread.append({"item": label, "why": f"Asset row on page {pn} does not add up: check the scan", "amount": None})
    return rows, unread


_PAGE = r"balance sheet|property,? plant|fixed assets|tangible assets|capital work"
_NOT_ASSET = r"finished|goods|stock|inventor|depreciat|amorti|repair|rent|loan|advance|payable|sale|purchase|profit|loss|expense|insurance|deposit|income"
_TAX = r"written down value|block of assets|rate of depreciation|depreciation rate|put to use"

def tax_page(page):
    """Income-tax depreciation tables: their values are not the book values Block C needs."""
    cells = [str(c).strip() for b in page for c in (b.get("cells") or [b.get("text", "")])]
    return bool(re.search(_TAX, " ".join(cells), re.I)) or sum(bool(re.fullmatch(r"\d{1,2}(\.\d+)?\s?%", c)) for c in cells) >= 2

_TOTAL = r"property,? ?plant|tangible assets|fixed assets|total"

def from_balance(pages, rows):
    """Net opening/closing from the balance sheet and its notes, by ASI asset type.
    The asset schedule wins: a type it already covers is not added again."""
    from extract import _amounts, _split_row
    have = {a["item"] for a in rows}
    new, seen = [], set()
    for pn, page in enumerate(pages, 1):
        whole = " ".join(str(c) for b in page for c in (b.get("cells") or [b.get("text", "")]))
        if tax_page(page) or not re.search(_PAGE, whole, re.I) or re.search(r"cash flow", whole, re.I): continue
        for block in page:
            cells = _split_row(block.get("cells") or [])
            if not cells: continue
            label = str(cells[0]).strip()
            net, prev = _amounts(cells)
            if net is None or re.search(_NOT_ASSET, label, re.I): continue
            total = bool(re.search(_TOTAL, label, re.I))
            item = 0 if total else next(k for k, p in KINDS if re.search(p, label, re.I))
            if not total and re.search(KINDS[-1][1], label) and item == 10 and not re.search(r"furniture|fixture|office equip", label, re.I):
                continue                       # not recognisably an asset
            key = re.sub(r"\W", "", label.lower())
            if key in seen or (item in have and not total): continue
            seen.add(key)
            new.append({"asset": label, "item": item, "page": pn, "net_only": True, "net_open": prev, "net_close": net})
    return rows + new
