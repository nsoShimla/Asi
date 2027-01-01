"""Final table: every ASI item with its entries; green when the entries add up to the item total."""
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Font, PatternFill

def _fill(colour):
    return PatternFill(start_color=colour, end_color=colour, fill_type="solid")

def add(wb, unit, items, lines):
    ws = wb.create_sheet("Final table")
    ws.append([f"{unit} | ASI 2025-26 | Final table (amounts in \u20b9)"])
    ws.append(["ASI item", "Particulars / entry", "Opening / previous year", "Closing / this year", "Source", "Status"])
    for c in ws[1] + ws[2]: c.font = Font(bold=True)
    for col, width in zip("ABCDEF", (11, 55, 22, 22, 42, 18)): ws.column_dimensions[col].width = width
    for item in items:
        own = [x for x in lines if x["code"] == item["code"]]
        head = ws.max_row + 1
        first, last = head + 1, head + len(own)
        ws.append([item["code"].replace("_", ""), item.get("name", ""), item.get("previous"), item.get("value")])
        for x in own:
            where = ", ".join(str(v) for v in (x.get("statement"), x.get("document"), f"p. {x['page']}" if x.get("page") else "") if v)
            ws.append([None, x.get("particulars", ""), x.get("prev"), x.get("amount"), where])
        if own:
            ws.append([None, "Total of entries", f'=IF(COUNT(C{first}:C{last})=0,"",SUM(C{first}:C{last}))',
                       f'=IF(COUNT(D{first}:D{last})=0,"",SUM(D{first}:D{last}))'])
            t = ws.max_row
            same = lambda c: f'OR(AND({c}{head}="",{c}{t}=""),AND(COUNT({c}{head},{c}{t})=2,ABS(N({c}{head})-N({c}{t}))<1,COUNT({c}{first}:{c}{last})={len(own)}))'
            ws.cell(head, 6).value = f'=IF(AND(COUNT(D{head})=1,{same("C")},{same("D")}),"MATCH","CHECK")'
        else:
            ws.cell(head, 6).value = "NO BREAKDOWN"
        for c in ws[head]: c.font = Font(bold=True)
        for row in ws.iter_rows(min_row=head, max_row=ws.max_row):
            for c in row:
                if c.column in (3, 4): c.number_format = "#,##0;-#,##0;0"
                if c.data_type == "f" and c.column < 3: c.data_type = "s"
        area = f"A{head}:F{ws.max_row}"
        ws.conditional_formatting.add(area, FormulaRule(formula=[f'$F${head}="MATCH"'], fill=_fill("C6EFCE")))
        ws.conditional_formatting.add(area, FormulaRule(formula=[f'$F${head}="CHECK"'], fill=_fill("FFE699")))
    ws.freeze_panes = "A3"
