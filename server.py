"""Upload a scan, read it with the scanner, show the result. No typed-in figures."""
import json, os, re, threading, traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import scan_bridge
import manual
import learned

# "standard" loads a vision model that needs more memory than a small Codespace has
os.environ.setdefault("MINERU_TIER", "basic")

PORT, LAST = 8766, "data/results/last.json"
UNITS = "data/results/units"

def safe(unit):
    """A unit name usable as a file name; no folders can be reached through it."""
    return re.sub(r"[^\w .&()-]", "_", unit).strip(" .")[:80]
jobs = {}                               # unit name -> its own job
lock = threading.Lock()
slots = threading.BoundedSemaphore(2)   # scans running together; the rest wait
BUSY = ("queued", "running")

def run_job(job, target, *args):
    with slots:
        job["state"] = "running"
        target(job, *args)

def work(job, path, name, unit, factor=None):
    try:
        from pipeline import run, ENTRIES
        import base
        try:
            r, note = run(path, unit=unit, factor=factor, progress=job["progress"]), ""
        except (ImportError, ValueError, OSError) as e:   # clean-up failed: scan the original
            r, note = run(path, unit=unit, refine=False, factor=factor, progress=job["progress"]), f"Page clean-up skipped: {e}"
        V, filled, gaps = r["V"], r["fill"]["filled"], r["fill"]["gaps"]
        items = [{"code": c, "name": ENTRIES.get(c.split("_close")[0], {}).get("name", ""),
                  "value": v["value"], "source": v["source"]}
                 for c, v in filled.items() if not c.endswith(("_open", "_close"))]
        for i in items:
            i["previous"] = V.get(i["code"] + "_open") if i["code"].startswith("D_") else None
        for i in items:
            label, i["guide"] = base.guide(r["base"], i["code"])
            i["name"] = i["name"] or label
        note = f"{note} Instructions: {r['source']}.".strip()
        unmatched = [g for g in gaps if "no item matched" in g["why"] or "asset schedule" in g["why"]]
        n = r["extracted"].get("skipped", 0)
        if n: note = f"{note} {n} heading, total, cash flow and non-ASI rows skipped.".strip()
        result = {
            "unit": unit, "file": name, "pages": r["pages"], "note": note, "items": items,
            "lines": r["fill"].get("lines", []), "assets": r["assets"][0], "figures": [{**x, "file": names[x["file_index"]] if "file_index" in x else name} for x in r["figures"]],
            "unmatched": unmatched, "problems": r["fill"]["errors"] + r["fill"]["warnings"] + r["assets"][1],
            "scrutiny": r["scrutiny"], "pl": r["derived"]}
        os.makedirs(UNITS, exist_ok=True)
        saved = os.path.join(UNITS, unit + ".json")
        read = {r["particulars"] for r in r["extracted"]["pl_rows"]} | set(r["extracted"]["bs"])
        placed = {}
        with lock:
            if os.path.isfile(saved):
                from merge import merge
                with open(saved) as f: old = json.load(f)
                placed = old.get("manual", {})
                fresh = result["unmatched"]
                fresh_codes = {x["code"] for x in result["lines"]}
                lines = [{**x, "document": x.get("document") or old.get("file", "")}
                         for x in old.get("lines", []) if x["code"] not in fresh_codes] + result["lines"]
                result = merge(manual.strip(old), result)
                result["lines"] = lines
                files = {x["file"] for x in result["figures"]}
                result["figures"] = [x for x in old.get("figures", []) if x["file"] not in files] + result["figures"]
                result["assets"] = result.get("assets") or old.get("assets", [])
                result["unmatched"] = fresh
            result = learned.reuse(unit, result, placed, read)
        with open(saved, "w") as f: json.dump(result, f, default=str)
        job.update(state="done", result=result)
    except Exception as e:
        traceback.print_exc()
        job.update(state="error", error=str(e))

def work_batch(job, paths, names, unit, factor=None):
    """Scan all selected accounts PDFs together, then read notes before filling."""
    try:
        from logic import standard_fs
        found = next((i for i, p in enumerate(paths) if standard_fs.detect(p)), None)
        if found is not None:
            result = standard_fs.result(paths[found], unit, names[found])
            os.makedirs(UNITS, exist_ok=True)
            with lock:
                with open(os.path.join(UNITS, unit + ".json"), "w") as f: json.dump(result, f, default=str)
            return job.update(state="done", result=result)
        from run_all import run_all
        from pipeline import ENTRIES
        import base
        r = run_all(paths, unit=unit, refine=False)
        V, filled, gaps = r["V"], r["fill"]["filled"], r["fill"]["gaps"]
        items = [{"code": c, "name": ENTRIES.get(c.split("_close")[0], {}).get("name", ""),
                  "value": v["value"], "source": v["source"]}
                 for c, v in filled.items() if not c.endswith(("_open", "_close"))]
        for item in items:
            item["previous"] = V.get(item["code"] + "_open") if item["code"].startswith("D_") else None
            label, item["guide"] = base.guide(r["base"], item["code"])
            item["name"] = item["name"] or label
        unmatched = [g for g in gaps if "no item matched" in g["why"] or "asset schedule" in g["why"]]
        result = {"unit": unit, "file": "; ".join(names), "pages": r["pages"],
                  "note": f"Combined {len(paths)} source files. Notes-to-accounts pass applied before schedule totals.",
                  "items": items, "lines": r["fill"].get("lines", []), "assets": r["assets"][0], "figures": [{**x, "file": names[x["file_index"]]} for x in r["figures"]],
                  "unmatched": unmatched, "problems": r["fill"]["errors"] + r["fill"]["warnings"] + r["assets"][1],
                  "scrutiny": r["scrutiny"], "pl": r["derived"], "from_notes": r.get("from_notes", {})}
        for line in result["lines"]:
            if "file_index" in line: line["document"] = names[line["file_index"]]
        # The source bundle is authoritative for this run. Preserve manual map choices only.
        os.makedirs(UNITS, exist_ok=True)
        saved = os.path.join(UNITS, unit + ".json")
        with lock:
            if os.path.isfile(saved):
                with open(saved) as f: old = json.load(f)
                result["manual"] = old.get("manual", {})
            with open(saved, "w") as f: json.dump(result, f, default=str)
        job.update(state="done", result=result)
    except Exception as e:
        traceback.print_exc()
        job.update(state="error", error=str(e))

def work_hr(job, path, name, unit):
    """HR upload: only the unit's HR part changes; accounts figures stay as saved."""
    try:
        import hr
        saved = os.path.join(UNITS, unit + ".json")
        old = {}
        if os.path.isfile(saved):
            with open(saved) as f: old = json.load(f)
        with scan_bridge.ENGINE:
            grid = hr.grid(path)
        data = hr.update(old.get("hr"), hr.parse(grid))
        result = {"unit": unit, "pages": 0, "items": [], "unmatched": [], "problems": [],
                  "pl": {}, "scrutiny": {}, **old, "file": name, "note": "HR data loaded."}
        result["hr"] = hr.compare(data, result["items"])
        os.makedirs(UNITS, exist_ok=True)
        with open(saved, "w") as f: json.dump(result, f, default=str)
        job.update(state="done", result=result)
    except Exception as e:
        traceback.print_exc()
        job.update(state="error", error=str(e))

# Local only by default. Opening it to other devices needs a password.
HOST = os.environ.get("ASI_HOST", "127.0.0.1")
PASSWORD = os.environ.get("ASI_PASSWORD", "")

class H(BaseHTTPRequestHandler):
    def parse_request(self):
        if not super().parse_request(): return False
        import base64, hmac
        want = "Basic " + base64.b64encode(f"asi:{PASSWORD}".encode()).decode()
        if not PASSWORD or hmac.compare_digest(self.headers.get("Authorization", "").encode(), want.encode()):
            return True
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="ASI Portal"')
        self.send_header("Content-Length", "0")
        self.end_headers()
        return False
    def send(self, body, kind="application/json", code=200):
        if not isinstance(body, bytes): body = json.dumps(body, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/":
            with open("index.html", "rb") as f: return self.send(f.read(), "text/html; charset=utf-8")
        if p == "/status":
            from urllib.parse import urlparse, parse_qs
            unit = safe(parse_qs(urlparse(self.path).query).get("unit", [""])[0])
            return self.send(jobs.get(unit, {"state": "idle"}))
        if p == "/workbook":
            from urllib.parse import urlparse, parse_qs
            from asi.workbook import build
            unit = safe(parse_qs(urlparse(self.path).query).get("unit", [""])[0])
            file = os.path.join(UNITS, unit + ".json")
            if unit and os.path.isfile(file):
                with open(file) as f: result = json.load(f)
                return self.send(build(result), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            return self.send({"error": "Saved unit not found."}, code=404)
        if p == "/codes": return self.send(manual.codes())
        if p == "/units":
            names = sorted(n[:-5] for n in os.listdir(UNITS) if n.endswith(".json")) if os.path.isdir(UNITS) else []
            return self.send(names)
        if p == "/unit":
            from urllib.parse import urlparse, parse_qs
            unit = safe(parse_qs(urlparse(self.path).query).get("name", [""])[0])
            file = os.path.join(UNITS, unit + ".json")
            if unit and os.path.isfile(file):
                with open(file, "rb") as f: return self.send(f.read())
        self.send({"error": "not found"}, code=404)

    def do_map(self):
        """Save one hand-mapped row for a unit."""
        from urllib.parse import urlparse, parse_qs
        unit = safe(parse_qs(urlparse(self.path).query).get("unit", [""])[0])
        saved = os.path.join(UNITS, unit + ".json")
        size = int(self.headers.get("Content-Length", 0))
        if not unit or not os.path.isfile(saved) or not 0 < size <= 10_000:
            return self.send({"error": "Saved unit not found."}, code=400)
        try:
            body = json.loads(self.rfile.read(size))
            with lock:
                if jobs.get(unit, {}).get("state") in BUSY: return self.send({"error": "Wait for the scan to finish."}, code=409)
                with open(saved) as f: result = json.load(f)
                result = manual.assign(result, str(body["row"]), str(body.get("code", "")), body.get("value") or 0)
                learned.remember(unit, str(body["row"]), str(body.get("code", "")))
                for path in (saved, LAST):
                    with open(path, "w") as f: json.dump(result, f, default=str)
                if jobs.get(unit, {}).get("result"): jobs[unit]["result"] = result
        except (ValueError, KeyError, TypeError) as e:
            return self.send({"error": str(e)}, code=400)
        self.send(result)

    def do_POST(self):
        if self.path.startswith("/map?"): return self.do_map()
        if not self.path.startswith("/scan"): return self.send({"error": "not found"}, code=404)
        size = int(self.headers.get("Content-Length", 0))
        from urllib.parse import urlparse, parse_qs
        name = os.path.basename(parse_qs(urlparse(self.path).query).get("name", ["scan.pdf"])[0])
        unit = safe(parse_qs(urlparse(self.path).query).get("unit", [""])[0])
        if not unit: return self.send({"error": "Enter the unit name first."}, code=400)
        ext = os.path.splitext(name)[1].lower()
        is_hr = parse_qs(urlparse(self.path).query).get("kind", [""])[0] == "hr"
        allowed = (".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff") + ((".xls", ".xlsx", ".docx") if is_hr else ())
        if ext not in allowed or not 0 < size <= 50_000_000:
            return self.send({"error": "Choose a PDF or image (or Excel for HR) under 50 MB."}, code=400)
        factor = parse_qs(urlparse(self.path).query).get("factor", [""])[0]
        factor = int(factor) if factor in ("1", "1000", "100000", "10000000") else None
        os.makedirs("data/samples", exist_ok=True)
        body = self.rfile.read(size)
        if not is_hr:
            batch = safe(parse_qs(urlparse(self.path).query).get("batch", [""])[0])
            last = parse_qs(urlparse(self.path).query).get("last", ["1"])[0] == "1"
            batch_dir = os.path.join("data", "samples", "batches", unit, batch or "single")
            os.makedirs(batch_dir, exist_ok=True)
            path = os.path.join(batch_dir, f"{len(os.listdir(batch_dir)):02d}-{name}")
            with open(path, "wb") as f: f.write(body)
            if not last:
                return self.send({"state": "staged", "file": name, "unit": unit})
            paths = sorted(os.path.join(batch_dir, n) for n in os.listdir(batch_dir) if os.path.isfile(os.path.join(batch_dir, n)))
            names = [os.path.basename(p).split("-", 1)[-1] for p in paths]
            with lock:
                if jobs.get(unit, {}).get("state") in BUSY:
                    return self.send({"error": "A scan is already running for this unit."}, code=409)
                job = jobs[unit] = {"state": "queued", "file": "; ".join(names), "unit": unit,
                                    "progress": {"done": 0, "total": 0}}
            threading.Thread(target=run_job, args=(job, work_batch, paths, names, unit, factor), daemon=True).start()
            return self.send(job)
        path = f"data/samples/hr-{unit}{ext}"
        with open(path, "wb") as f: f.write(body)
        with lock:
            if jobs.get(unit, {}).get("state") in BUSY:
                return self.send({"error": "A scan is already running for this unit."}, code=409)
            job = jobs[unit] = {"state": "queued", "file": name, "unit": unit,
                                "progress": {"done": 0, "total": 0}}
        threading.Thread(target=run_job, args=(job, work_hr, path, name, unit), daemon=True).start()
        self.send(job)

if __name__ == "__main__":
    print(f"ASI Portal running on port {PORT}")
    if HOST != "127.0.0.1" and len(PASSWORD) < 8:
        raise SystemExit("Set ASI_PASSWORD (8 characters or more) before opening the server to other devices.")
    ThreadingHTTPServer((HOST, PORT), H).serve_forever()
