# ASI Portal — scan → refine → extract → fill → audit → P&L derive/reconcile

Flow:
  data/samples/<unit>.pdf
    → refine.py (deskew/crop/denoise/contrast/blank-drop + page map)
    → scan_bridge.py → mineru_scan.scan()   (UNCHANGED)
    → extract.py → match.py → asi/filler.py
    → asi/scrutiny.py + asi/audit.py
    → asi/derive_pl.py → asi/reconcile.py

## Run
pip install -r requirements.txt
python server.py              # http://127.0.0.1:8766
python -m unittest -v tests/test_all.py

## Base instructions (Firebase)
Synonyms, exclusion rules, item placement and instructions are read from the Realtime Database
(`asi_2025_26`) on each scan. If it cannot be read, `data/base.json` is used and the page says so.

    export FIREBASE_URL=https://<your-db-url>   # copy from Firebase console > Realtime Database
    export FIREBASE_AUTH=<token>                # only if reads are not public

## Routes
GET /api/scan/<unit>          full pipeline on data/samples/<unit>.pdf
GET /api/refine/<unit>        refine only → refined PDF + map
GET /api/schedule/<unit>      populated items V (fixture units)
GET /api/scrutiny/<unit>      Block R
GET /api/audit/<unit>         wrong + conflicts + definitions
GET /api/pl/<unit>            derived ASI P&L
GET /api/pl-reconcile/<unit>  derived vs book P&L
GET /api/roundtrip/<unit>     fill → derive → reconcile

## Scanner contract (unchanged)
mineru_scan.scan(path) -> list[page]; page -> list[block]
  block = {'type':'text','page_idx':n,'text':...}
        | {'type':'table','page_idx':n,'table_body':'<table>…'}
        | {'cells':[...]}
## Combined financial-PDF workflow (corrected)

Upload the Balance Sheet and Form 3CD PDFs together in one selection. The browser stages
all selected PDFs and starts one combined scan after the final file is uploaded. The server
then runs the note-reading pass before final ASI item values are produced. Do not upload
these source PDFs one at a time as separate runs if you want note breakdowns reconciled;
select them together so they are treated as one document set.

The notes pass now maps Note 15 cash components to D8, Note 14 trade receivables to D9,
Notes 16+17 to D10, trade payables plus customer advances to D12, bank short-term
borrowings to D13, and other current liabilities plus short-term provisions to D14.
The ₹10 Note 15 rounding difference preserves the audited balance-sheet face total.
Income-tax depreciation annexure pages are filtered out so asset schedule values do not
enter Block F operating expenses. Employer EPF/ESI comes from the employee-benefit note,
not employee contributions in Form 3CD clause 20(b).
