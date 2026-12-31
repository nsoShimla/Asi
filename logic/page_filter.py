"""Drop Income-tax depreciation annexure pages, never use them as ASI expenses."""
import re
from .common import page_text

_TAX = re.compile(
    r"depreciation allowable|as per the income[- ]?tax act|annexure\s*[\"']?a\b"
    r"|written down value|block of assets|depreciation rate|\bblock\s*\d{1,2}\s*%", re.I)

def filter_pages(pages):
    kept = [p for p in pages if not _TAX.search(page_text(p))]
    return kept, len(pages) - len(kept)
