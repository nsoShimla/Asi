"""Read the company's fixed asset schedule (Companies Act books) for ASI Block C.
A row is accepted only when its own arithmetic agrees, so tax annexures and misread rows are not used."""
import re

# first match wins
KINDS = [(12, r"capital work|cwip"), (2, r"land (develop|improv)"), (1, r"\bland\b"), (3, r"building|shed|road|borewell"),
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
