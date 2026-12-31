"""Saved unit result -> all-blocks Excel workbook. Block cells are formulas on the Item-wise sheet."""
import io, json
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

HEAD, INPUT, CHECK = (PatternFill("solid", fgColor=c) for c in ("1F3A5F", "F8CBAD", "FFF2A8"))
NUM = '#,##0.00;(#,##0.00);-'
ROWS = "$4:{c}$2000"

def _font(**k): return Font(name="Arial", size=10, **k)

def _sheet(wb, title, unit, head, widths):
    ws = wb.create_sheet(title)
    ws.append([f"{unit} | ASI schedule | {title} | amounts in Rs"]); ws.append([]); ws.append(head)
    for i, w in enumerate(widths): ws.column_dimensions["ABCDEFGHIJKLM"[i]].width = w
    for c in ws[3]:
        c.font, c.fill, c.alignment = _font(bold=True, color="FFFFFF"), HEAD, Alignment(wrap_text=True)
    ws["A1"].font = _font(bold=True); ws.freeze_panes = "A4"
    ws.page_setup.orientation, ws.page_setup.fitToHeight = "landscape", 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    return ws

def _row(ws, values, inputs=()):
    ws.append(values); r = ws.max_row
    for i in range(1, len(values) + 1):
        c = ws.cell(r, i); c.font = _font(); c.alignment = Alignment(wrap_text=True, vertical="top")
        if i in inputs: c.fill = INPUT
        if isinstance(c.value, (int, float)) and i > 1 or str(c.value).startswith("="): c.number_format = NUM
    return r

def _sum(code_cell, col="C"):
    return f"SUMIFS('Item-wise'!${col}$4:${col}$2000,'Item-wise'!$A$4:$A$2000,{code_cell})"

def _lines(result):
    """Emit every source component. Differences remain visible as reconciliation rows."""
    by = {}
    for line in result.get("lines", []):
        by.setdefault(line["code"], []).append(line)
    for item in result.get("items", []):
        code, value = item["code"], item.get("value") or 0
        lines = by.get(code, [])
        if lines:
            line_sum = sum(float(line.get("amount") or 0) for line in lines)
            for line in lines:
                details = [line.get("particulars", "")]
                for key, label in (("document", "Document"), ("note", "Note"), ("page", "Page"), ("source", "Source")):
                    if line.get(key) not in (None, ""):
                        details.append(f"{label}: {line[key]}")
                yield code, " | ".join(str(x) for x in details if x), line.get("amount"), line.get("prev")
            difference = float(value) - line_sum
            if abs(difference) >= 0.01:
                yield code, f"RECONCILIATION DIFFERENCE (item total minus listed source lines; verify): {difference:.2f}", difference, None
        else:
            yield code, item.get("source", ""), value, item.get("previous")

def build(result):
    unit = result.get("unit") or "Unit"
    names = {k: v.get("name", "") for k, v in json.load(open("data/entries.json", encoding="utf-8")).items()}
    wb = Workbook(); wb.remove(wb.active)

    iw = _sheet(wb, "Item-wise", unit, ["ASI item (editable)", "Ledger line / source", "This year", "Previous year", "Name"], [20, 70, 18, 18, 50])
    hr = result.get("hr") or {}
    for code, text, now, prev in _lines(result):
        if any(x[0] == code and x[5] is not None for x in hr.get("rows", [])):
            continue   # man-day record replaces the accounts figure in Block E
        _row(iw, [code, text, now, prev, names.get(code, "")])
    for x in hr.get("rows", []):
        if x[5] is not None: _row(iw, [x[0], "Man-day record", x[5], None, x[1]])

    lists = {"D": range(1, 18), "F": ["1", "2i", "2ii"] + [str(n) for n in range(3, 16)],
             "G": range(1, 13), "H": range(1, 25), "I": range(1, 8)}
    totals_d = {4: (1, 2, 3), 7: (4, 5, 6), 11: (7, 8, 9, 10), 15: (12, 13, 14)}
    sheets = {}
    for block, numbers in lists.items():
        head = ["Code", "Item"] + (["3 Opening", "4 Closing"] if block == "D" else ["Value"])
        ws = sheets[block] = _sheet(wb, f"Blk {block}", unit, head, [10, 60, 20, 20])
        at = {}
        for n in numbers:
            code = f"{block}_{n}"; r = ws.max_row + 1; at[str(n)] = r
            cols = ["D", "C"] if block == "D" else ["C"]
            cells = []
            for i, col in enumerate(cols):
                L = "CD"[i]
                if block == "D" and n in totals_d: f = "=" + "+".join(f"{L}{at[str(k)]}" for k in totals_d[n])
                elif block == "D" and n == 16: f = f"={L}{at['11']}-{L}{at['15']}"
                elif block == "G" and n == 5: f = f'={_sum(chr(34) + "G_11" + chr(34))}-{_sum(chr(34) + "F_11" + chr(34))}'
                elif block == "H" and n == 12: f = f"=SUM({L}{at['1']}:{L}{at['11']})"
                elif block == "H" and n == 22: f = f"=SUM({L}{at['13']}:{L}{at['21']})"
                elif block == "H" and n == 23: f = f"={L}{at['12']}+{L}{at['22']}"
                elif block == "I" and n == 7: f = f"=SUM({L}{at['1']}:{L}{at['6']})"
                else: f = "=" + _sum(f"$A{r}", col)
                cells.append(f)
            _row(ws, [code, names.get(code, "")] + cells)

    es = _sheet(wb, "Blk E", unit, ["Code", "Category", "3 Man-days mfg", "4 Man-days non-mfg", "5 Total", "6 Avg persons", "7 Man-days paid", "8 Wages / amount"], [10, 48, 16, 16, 14, 14, 16, 20])
    staff = {x[0]: x for x in hr.get("rows", [])}
    for n in range(1, 16):
        code, r = f"E_{n}", es.max_row + 1
        x = staff.get(code)
        days = [x[2], x[3], f"=C{r}+D{r}", None, x[4]] if x else [None] * 5
        need = [] if x or n in (4, 6, 9, 10, 11, 12, 13, 14, 15) else [3, 4, 6, 7]
        if x: need = [6]
        wage = "=" + _sum(f"$A{r}")
        if n in (4, 6):
            a, b = (4, 6) if n == 4 else (7, 8)
            days = [f"=SUM({c}{a}:{c}{b})" for c in "CDEFG"]; wage = f"=SUM(H{a}:H{b})"
        if n == 10:
            days = [f"={c}9+{c}10+{c}11+{c}12" for c in "CDEFG"]; wage = "=H9+H10+H11+H12"
        if n == 14: wage, need = None, [8]
        if n == 15:
            wage = f"=H13+H14+H15+H16+SUM('Blk F'!C4:C14)+'Blk H'!C26+'Blk I'!C10"
        _row(es, [code, names.get(code, "")] + days + [wage], need)

    cs = _sheet(wb, "Blk C", unit, ["Code", "Type of asset", "3 Opening", "4 Revaluation", "5 Addition", "6 Deduction", "7 Closing", "8 Dep. start", "9 Dep. year", "10 Adjustment", "11 Dep. end", "12 Net opening", "13 Net closing"], [8, 34] + [15] * 11)
    assets = ["Land", "Land improvement", "Building", "Plant and machinery", "Transport equipment", "Pollution control", "Computer and telecom", "Software", "R&D and IP", "Others", "Sub-total (2 to 10)", "Capital work in progress", "Total (1+11+12)"]
    for n, name in enumerate(assets, 1):
        r = cs.max_row + 1
        if n == 11: v = [f"=SUM({c}5:{c}13)" for c in "CDEFGHIJKLM"]; need = []
        elif n == 13: v = [f"={c}4+{c}14+{c}15" for c in "CDEFGHIJKLM"]; need = []
        else:
            v = [None, None, None, None, f"=C{r}+D{r}+E{r}-F{r}", None, None, None, f"=H{r}+I{r}-J{r}", f"=C{r}-H{r}", f"=G{r}-K{r}"]
            need = [3, 4, 5, 6, 8, 9, 10]
        _row(cs, [n, name] + v, need)
    _row(cs, ["", "Depreciation read from P&L (compare with column 9 total)", None, None, None, None, None, None, "=" + _sum('"C_13_dep"')])

    js = _sheet(wb, "Blk J", unit, ["Sl.", "Product", "3 Code", "4 Unit", "5 Made", "6 Sold", "7 Gross sale", "8 GST", "9 Other tax", "10 Distributive", "11 Subsidy", "12 Net/unit", "13 Ex-factory"], [6, 30, 10, 8, 10, 10, 18, 14, 12, 16, 12, 10, 18])
    for n in range(1, 12):
        r = js.max_row + 1
        money = ["=" + _sum(f'"J_{n}_{c}"') for c in "GHIJK"]
        _row(js, [n, "Other products" if n == 11 else None, None, None, None, None] + money + [None, f"=G{r}-(H{r}+I{r}+J{r}-K{r})"], [2, 3, 4, 5, 6])
    _row(js, [12, "Total", None, None, None, None] + [f"=SUM({c}4:{c}14)" for c in "GHIJK"] + [None, "=SUM(M4:M14)"])

    for title, head, rows in [
        ("Blk A", ["No.", "Identification", "Entry"], ["DSL No.", "PSL No.", "Scheme code", "Industry code (frame)", "Industry code (return)", "Description", "State code", "District code", "Sector", "RO/SRO code", "No. of units", "Status of unit"]),
        ("Blk B", ["No.", "Factory particulars", "Entry"], ["Name and address", "Email", "Mobile", "Type of organisation", "CIN", "ISO 14000", "Year of initial production", "Accounting year", "Months of operation", "Foreign share capital", "R&D unit", "Contact person", "Formal training", "GSTIN"]),
        ("Blk K", ["No.", "Digital infrastructure", "Response"], ["Digital infrastructure used", "Purpose of sensors / IoT", "Use of AI/ML", "Level of automation", "Robotics", "Main barrier"]),
        ("Blk L", ["No.", "Energy management", "Response"], ["Energy audit", "Efficiency equipment", "Main reason if none", "Renewable energy", "Type", "Capacity (kW)"])]:
        ws = _sheet(wb, title, unit, head, [8, 45, 50])
        for n, label in enumerate(rows, 1): _row(ws, [n, label, None], [3])

    p2 = _sheet(wb, "Part II", unit, ["Month", "Scheduled days", "Man-days worked", "Absent", "Workers first day", "Workers last day"], [14] * 6)
    for row in hr.get("part2") or [[m] + [None] * 5 for m in "Apr May Jun Jul Aug Sep Oct Nov Dec Jan Feb Mar".split()]:
        _row(p2, list(row), [i + 1 for i, v in enumerate(row) if v is None])

    sc = _sheet(wb, "Scrutiny", unit, ["No.", "Item", "Amount"], [6, 50, 22])
    f_in = "+".join(f"'Blk F'!C{r}" for r in (4, 5, 6, 7, 8, 10, 11, 12, 15))
    _row(sc, [1, "Total input", f"={f_in}+'Blk H'!C26+'Blk I'!C10"])                       # 4
    _row(sc, [2, "Total output", "='Blk J'!M15+('Blk D'!D9-'Blk D'!C9)+SUM('Blk G'!C4:C7)+SUM('Blk G'!C9:C11)+'Blk G'!C14+'Blk F'!C11"])  # 5
    _row(sc, [3, "Gross value added", "=C5-C4"])
    _row(sc, [4, "Net value added", "=C6-IF('Blk C'!I16=0,'Blk C'!I17,'Blk C'!I16)"])
    _row(sc, [5, "Net income", "=C7-'Blk F'!C13-'Blk F'!C14"])
    _row(sc, [6, "Profit", "=C8-'Blk E'!H13-'Blk E'!H14-'Blk E'!H15-'Blk E'!H16"])

    np_ = _sheet(wb, "Not placed", unit, ["Ledger line", "Reason", "This year", "Previous year"], [60, 60, 18, 18])
    for g in result.get("unmatched", []):
        _row(np_, [g.get("item"), g.get("why"), g.get("amount"), g.get("previous")], [1])

    ck = _sheet(wb, "Checks", unit, ["Check", "Schedule", "Audited accounts (type in)", "Difference"], [50, 20, 26, 18])
    for name, f in [("Total current assets, closing", "='Blk D'!D14"), ("Total current liabilities, closing", "='Blk D'!D18"),
                    ("Depreciation", "='Blk C'!I17"), ("Profit before tax (reconcile interest, insurance, excluded lines)", "='Scrutiny'!C9")]:
        r = ck.max_row + 1
        _row(ck, [name, f, None, f'=IF(C{r}="","not checked",B{r}-C{r})'], [3])
    for p in result.get("problems", []):
        _row(ck, [f"{p.get('item')}: {p.get('why')}"])

    lg = _sheet(wb, "Legend", unit, ["Colour", "Meaning"], [20, 100])
    _row(lg, ["No fill", "Figure read from the files, or a formula on them"])
    _row(lg, ["Orange", "Not read by the tool: enter it"], [1])
    _row(lg, ["Note", "To move a ledger line, change its ASI item code on Item-wise; the blocks follow. Check every figure before filing."])

    order = ["Legend"] + [f"Blk {c}" for c in "ABCDEFGHIJKL"] + ["Scrutiny", "Part II", "Item-wise", "Not placed", "Checks"]
    wb._sheets = [wb[n] for n in order]
    out = io.BytesIO(); wb.save(out)
    return out.getvalue()
