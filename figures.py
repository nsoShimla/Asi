"""Every scanned row that carries a figure, exactly as read, so nothing is silently dropped."""
import re

def number(text):
    s = str(text).strip().replace(",", "")
    m = re.fullmatch(r"(\()?(-?\d+(?:\.\d+)?)(?(1)\))", s)
    if not m: return str(text).strip()
    return -float(m[2]) if m[1] else float(m[2])

def read(pages):
    """pages: [[{'cells': [...]} or {'text': ...}]] before unit scaling."""
    out = []
    for pn, page in enumerate(pages, 1):
        for block in page:
            cells = block.get("cells") or str(block.get("text", "")).splitlines()
            if any(re.search(r"\d|@", str(c)) for c in cells):
                out.append({"page": pn, "cells": [str(c) for c in cells]})
    return out
