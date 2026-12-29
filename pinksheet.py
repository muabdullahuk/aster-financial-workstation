"""Read named, unit-checked series from the World Bank monthly workbook."""

import io
import re
from datetime import date
from functools import lru_cache
from zipfile import ZipFile
from xml.etree import ElementTree as ET

URL = "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx"
SERIES = {
    "BRENT": ("Crude oil, Brent", "bbl"),
    "WTI": ("Crude oil, WTI", "bbl"),
    "GAS": ("Natural gas, US", "mmbtu"),
    "COPPER": ("Copper", "mt"),
    "GOLD": ("Gold", "troy oz"),
    "SILVER": ("Silver", "troy oz"),
    "PLATINUM": ("Platinum", "troy oz"),
    "MAIZE": ("Maize", "mt"),
}


@lru_cache(maxsize=1)
def read(raw):
    with ZipFile(io.BytesIO(raw)) as z:

        def xml(member):
            if z.getinfo(member).file_size > 25_000_000:
                raise ValueError("Oversized worksheet")
            return ET.fromstring(z.read(member))

        sheet = next(
            s
            for s in xml("xl/workbook.xml").findall(".//{*}sheet")
            if s.get("name") == "Monthly Prices"
        )
        rid = next(v for k, v in sheet.attrib.items() if k.endswith("}id"))
        rel = next(r for r in xml("xl/_rels/workbook.xml.rels") if r.get("Id") == rid)
        strings = ["".join(s.itertext()) for s in xml("xl/sharedStrings.xml")]
        sheetrows = xml("xl/" + rel.get("Target")).findall(".//{*}sheetData/{*}row")

    def cells(row):
        out = {}
        for c in row:
            val = c.findtext("{*}v")
            if val is None:
                continue
            col = re.match("[A-Z]+", c.get("r")).group()
            out[col] = strings[int(val)] if c.get("t") == "s" else val
        return out

    records = iter(map(cells, sheetrows))
    header = next(r for r in records if "Crude oil, Brent" in r.values())
    units = next(records)
    columns = {
        k: next(
            c for c, h in header.items() if h == title and units[c] == f"($/{unit})"
        )
        for k, (title, unit) in SERIES.items()
    }
    out = {k: [] for k in columns}
    for row in records:
        period = row.get("A", "")
        if not re.fullmatch(r"\d{4}M(0[1-9]|1[0-2])", period):
            continue
        d = period.replace("M", "-")
        if d > date.today().isoformat()[:7]:
            raise ValueError("Future benchmark")
        for k, col in columns.items():
            val = row.get(col)
            if val not in (None, "…", "...", "..", ""):
                out[k].append((d, val))
    return out
