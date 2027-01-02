#!/usr/bin/env python3
"""Metadata-driven MoSPI/eSankhyiki fetcher.

Only requests filter combinations advertised by metadata. Failed datasets keep
their previous CSVs; diagnostics explain exactly which stage failed.
"""
from __future__ import annotations
import csv, json, sys, time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT, DATA = ROOT / "mospi_statewise", ROOT / "data"
NOW = datetime.now(timezone.utc)
STATES = {"All_India": "all india", "Himachal_Pradesh": "himachal pradesh"}

def load(name, default):
    try: return json.loads((DATA / name).read_text(encoding="utf-8"))
    except Exception: return default

def save(name, obj):
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / name).write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

def objects(value):
    """Yield dictionaries nested in dict/list metadata without losing list roots."""
    if isinstance(value, dict):
        yield value
        for child in value.values(): yield from objects(child)
    elif isinstance(value, list):
        for child in value: yield from objects(child)

def records(value, key):
    """Return metadata records from a named collection, tolerating list wrappers."""
    found = []
    for obj in objects(value):
        candidate = obj.get(key)
        if isinstance(candidate, list):
            found.extend(x for x in candidate if isinstance(x, dict))
    return found

def code_for_state(meta, wanted):
    # Require the name and its corresponding state_code in the SAME record.
    for row in records(meta, "state"):
        name = str(row.get("state_name", "")).strip().lower()
        if name == wanted:
            return row.get("state_code")
    # Some client versions return the list directly under a different wrapper.
    for row in objects(meta):
        if str(row.get("state_name", "")).strip().lower() == wanted and "state_code" in row:
            return row["state_code"]
    return None

def values(meta, collection, field):
    out = []
    for row in records(meta, collection):
        if field in row and row[field] not in (None, "") and row[field] not in out:
            out.append(row[field])
    return out

def period_key(row):
    """Sort months by date, not alphabetically."""
    text = str(row.get("period", ""))
    try:
        return (1, datetime.strptime(text, "%B %Y").strftime("%Y-%m"))
    except ValueError:
        return (0, text)

def tidy(rows):
    clean = []
    for original in rows:
        r = {str(k).strip().lower().replace(" ", "_"): v for k, v in dict(original).items()}
        year = r.get("year") or r.get("financial_year") or ""
        period = r.get("period")
        if not period:
            bits = [r.get("month") or r.get("quarter"), year]
            period = " ".join(str(x) for x in bits if x)
        if period: r["period"] = period
        if "inflation" in r: r.setdefault("inflation_rate_yoy", r["inflation"])
        if "index" in r: r.setdefault("general_index", r["index"])
        if "growth_rate" in r: r.setdefault("growth_yoy", r["growth_rate"])
        clean.append(r)
    return sorted(clean, key=period_key)

def main():
    import esankhyiki as es
    meta = load("statewise_meta.json", {"schemes": {}})
    meta.setdefault("schemes", {})
    diag, successful = {}, []

    def lookup(label, dataset, **filters):
        try:
            result = es.get_metadata(dataset, **filters)
            diag[f"metadata {label}"] = "OK"
            return result
        except Exception as exc:
            diag[f"metadata {label}"] = f"{type(exc).__name__}: {exc}"
            return None

    def fetch(scheme, state, dataset, filters, years=None):
        try:
            rows = []
            requested = years or [None]
            for year in requested:
                params = dict(filters)
                if year is not None: params["year"] = year
                # Page defensively; the API may return a list or {data: [...]}
                for page in range(1, 51):
                    page_params = dict(params, limit=100)
                    if page > 1: page_params["page"] = page
                    response = es.get_data(dataset, page_params)
                    batch = response if isinstance(response, list) else response.get("data", [])
                    if not batch: break
                    rows.extend(batch)
                    if len(batch) < 100: break
                else:
                    raise RuntimeError("Pagination exceeded 50 pages; narrow the filters")
            if not rows:
                raise ValueError("API returned no rows for metadata-supported filters")
            rows = tidy(rows)
            fields = list(dict.fromkeys(k for row in rows for k in row))
            path = OUT / scheme / f"{state}.csv"
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix(".csv.tmp")
            with temp.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
                writer.writeheader(); writer.writerows(rows)
            temp.replace(path)
            meta["schemes"].setdefault(scheme, {})[state] = {
                "path": str(path.relative_to(ROOT)), "rows": len(rows),
                "columns": fields, "filters": filters, "years_requested": requested,
                "fetched": NOW.isoformat()
            }
            successful.append(f"{scheme}/{state}")
            diag[f"{scheme}/{state}"] = f"OK ({len(rows)} rows)"
        except Exception as exc:
            diag[f"{scheme}/{state}"] = f"{type(exc).__name__}: {exc}"

    # CPI: derive state and year options from the returned metadata, never use
    # a hard-coded future year. The endpoint is called one year at a time.
    cpi_meta = lookup("CPI", "CPI", base_year="2024", level="Group", series="Current")
    if cpi_meta is not None:
        cpi_years = values(cpi_meta, "year", "year")
        if not cpi_years:
            diag["CPI years"] = "No year options returned by CPI metadata"
        for state, name in STATES.items():
            code = code_for_state(cpi_meta, name)
            if code is None:
                diag[f"CPI/{state}"] = f"State '{name}' absent from CPI metadata"
                continue
            if not cpi_years:
                continue
            fetch("CPI", state, "CPI", {
                "base_year": "2024", "series": "Current", "state_code": code,
                "sector_code": 3, "division_code": 0
            }, cpi_years)

    # PLFS metadata requires year_type_code. Probe the two documented code
    # candidates independently, retain only a metadata response with the
    # requested state record, and avoid the former hard-coded All-India code.
    for state, name in STATES.items():
        completed = False
        for year_type in (1, 2):
            plfs_meta = lookup(f"PLFS year_type_code={year_type}", "PLFS",
                               indicator_code=3, frequency_code=1,
                               year_type_code=year_type)
            if plfs_meta is None: continue
            state_code = code_for_state(plfs_meta, name)
            if state_code is None: continue
            plfs_years = values(plfs_meta, "year", "year")
            filters = {"indicator_code": 3, "frequency_code": 1,
                       "year_type_code": year_type, "state_code": state_code,
                       "gender_code": 3, "age_code": 1, "sector_code": 3}
            fetch("PLFS", state, "PLFS", filters, plfs_years or None)
            completed = f"PLFS/{state}" in successful
            if completed: break
        if not completed and f"PLFS/{state}" not in diag:
            diag[f"PLFS/{state}"] = "State not present in PLFS metadata for year_type_code 1 or 2"

    # IIP: 'All' was not a valid metadata type. Use the advertised General type.
    iip_meta = lookup("IIP", "IIP", base_year="2022-23", frequency="Monthly")
    if iip_meta is not None:
        iip_years = values(iip_meta, "year", "year")
        types = values(iip_meta, "type", "type")
        chosen_type = "General" if "General" in types else (types[0] if types else None)
        if not chosen_type:
            diag["IIP/All_India"] = "IIP metadata did not return a valid type"
        else:
            fetch("IIP", "All_India", "IIP", {
                "base_year": "2022-23", "type": chosen_type,
                "month_code": ",".join(str(i) for i in range(1, 13))
            }, iip_years or None)

    # NAS/GDP: discover indicator metadata before querying. Do not assume
    # indicator_code=1 is GDP. Preserve old output if indicator discovery fails.
    nas_meta = lookup("NAS", "NAS", base_year="2022-23",
                      frequency_code=1, series="Current")
    try:
        indicators = es.get_indicators("NAS")
        diag["NAS indicators"] = "OK: " + str(indicators)[:2500]
    except Exception as exc:
        indicators = None
        diag["NAS indicators"] = f"{type(exc).__name__}: {exc}"
    if nas_meta is not None and indicators:
        # Only proceed if a clearly labelled GDP/GVA indicator is discoverable.
        candidates = []
        for row in objects(indicators):
            label = " ".join(str(row.get(k, "")) for k in
                             ("indicator_name", "name", "indicator", "label")).lower()
            code = row.get("indicator_code")
            if code is not None and any(term in label for term in ("gdp", "gross domestic product", "gsdp")):
                candidates.append(code)
        if candidates:
            nas_years = values(nas_meta, "year", "year")
            fetch("GDP", "All_India", "NAS", {
                "indicator_code": candidates[0], "base_year": "2022-23",
                "series": "Current", "frequency_code": 1
            }, nas_years or None)
        else:
            diag["GDP/All_India"] = "No unambiguous GDP/GSDP indicator code found; request not sent"
    else:
        diag["GDP/All_India"] = "Skipped: NAS metadata or indicator discovery unavailable"

    save("diagnostics.json", diag)
    if successful:
        meta.update(last_updated=NOW.isoformat(), access_date=NOW.date().isoformat(),
                    source="https://esankhyiki.mospi.gov.in/",
                    note="Successfully refreshed: " + ", ".join(successful))
        save("statewise_meta.json", meta)
        update_headlines(successful)
    print("SUCCESS:", successful)
    print(json.dumps(diag, indent=2, ensure_ascii=False))
    return 0 if successful else 1

def update_headlines(successful):
    head = load("headlines.json", {"items": {}})
    mapping = (("CPI", "inflation_rate_yoy", "% YoY"),
               ("PLFS", "unemployment_rate", "%"),
               ("IIP", "growth_yoy", "% YoY"))
    for scheme, column, unit in mapping:
        if f"{scheme}/All_India" not in successful: continue
        with (OUT / scheme / "All_India.csv").open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        if not rows: continue
        latest_period = str(max(rows, key=period_key).get("period", ""))
        latest = [r for r in rows if str(r.get("period", "")) == latest_period]
        if len(latest) == 1 and latest[0].get(column) not in (None, ""):
            head.setdefault("items", {}).setdefault(scheme, {"title": scheme}).update(
                value=latest[0][column], unit=unit, period=latest_period, note="")
    head.update(last_updated=NOW.isoformat(), access_date=NOW.date().isoformat())
    save("headlines.json", head)

if __name__ == "__main__":
    sys.exit(main())
