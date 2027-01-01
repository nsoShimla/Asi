"""Run every logic together:  python run_all.py balance_sheet.pdf 3cd.pdf [--unit NAME]"""
import argparse, json
import pipeline
from checks import printed_pbt
from logic import common, page_filter, units, notes_map, reconcile, fresh_run

def _aligned(found, kept, scaled):
    by = {id(k): s for k, s in zip(kept, scaled)}
    return [by.get(id(p), []) for p in found]

def run_all(paths, unit="unit", scan=None, refine=True):
    scan = scan or pipeline.scan_pages
    seen = {}

    def prepared(path, progress=None):
        pages = []
        for p in [path] if len(paths) == 1 else paths:
            found = common.normalise(scan(p, progress))
            kept, dropped = page_filter.filter_pages(found)
            seen["skipped"] = seen.get("skipped", 0) + dropped
            index = paths.index(p)
            import figures
            seen.setdefault("figures", []).extend({**x, "file_index": index} for x in figures.read(found))
            seen.setdefault("raw", []).extend(units.to_rupees(found))
            # dropped pages stay as blanks so page numbers match the source file
            for n, (page, scaled) in enumerate(zip(found, _aligned(found, kept, units.to_rupees(kept)))):
                seen.setdefault("docs", []).append((index, n + 1))
                pages.append(scaled)
        seen["pages"] = pages
        return pages

    original, pipeline.scan_pages = pipeline.scan_pages, prepared
    try:   # factor=1: pages are already in rupees
        result = pipeline.run(paths[0], unit=unit, factor=1,
                              refine=refine and len(paths) == 1)
    finally:
        pipeline.scan_pages = original
    notes = notes_map.read_notes(seen["pages"])
    notes_map.apply(result, notes)
    import block_c
    rows, unread = block_c.read(seen["raw"])
    rows = block_c.from_balance(seen["raw"], rows)
    for a in rows:
        a["file_index"], a["page"] = seen["docs"][a["page"] - 1]
    result["assets"] = (rows, unread)
    result["figures"] = seen.get("figures", [])
    for line in result["fill"].get("lines", []):
        if line.get("page"):
            line["file_index"], line["page"] = seen["docs"][line["page"] - 1]
    result["check"] = reconcile.check(result, printed_pbt(seen["pages"]))
    result["tax_pages_skipped"], result["from_notes"] = seen["skipped"], notes
    return result

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf", nargs="+")
    ap.add_argument("--unit", default="unit")
    ap.add_argument("--clear", metavar="FOLDER", help="saved-results folder used by server.py")
    a = ap.parse_args()
    if a.clear:
        print("Old result cleared:", fresh_run.clear(a.unit, a.clear))
    r = run_all(a.pdf, a.unit)
    out = {k: r[k] for k in ("tax_pages_skipped", "from_notes", "derived", "check")}
    out["items"], out["warnings"] = r["fill"]["filled"], r["fill"]["warnings"]
    with open(a.unit + "_result.json", "w") as f:
        json.dump(out, f, indent=2, default=str)
    print(json.dumps({"check": r["check"], "from_notes": r["from_notes"]}, indent=2))
    raise SystemExit(0 if r["check"]["ok"] else 1)
