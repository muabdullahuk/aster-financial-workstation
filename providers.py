"""Allow-listed, read-only financial series. Dates retain provider precision."""

import pinksheet
import re
import os
import csv
import io
import json
import math
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime

CATALOG = {}


def register(key, name, group, source, currency, cadence, url, ttl, venue):
    CATALOG[key] = dict(
        id=key,
        name=name,
        group=group,
        source=source,
        unit=currency,
        cadence=cadence,
        url=url,
        ttl=ttl,
        venue=venue,
    )


for coin, name in [("BTC", "Bitcoin"), ("ETH", "Ethereum"), ("SOL", "Solana")]:
    register(
        coin + "USDT",
        name,
        "Digital assets",
        "Binance",
        "USDT",
        "Daily closed candle",
        "https://data-api.binance.vision/api/v3/klines?interval=1d&limit=366&symbol="
        + coin
        + "USDT",
        900,
        "Binance spot",
    )
FX = ["GBPUSD", "EURGBP", "EURUSD", "GBPJPY", "GBPCHF", "GBPCAD", "GBPAUD"]
FXURL = "https://data-api.ecb.europa.eu/service/data/EXR/D.USD+GBP+JPY+CHF+CAD+AUD.EUR.SP00.A?lastNObservations=365&format=csvdata"
for pair in FX:
    register(
        pair,
        pair[:3] + " / " + pair[3:],
        "Foreign exchange",
        "European Central Bank",
        pair[3:],
        "Daily reference",
        FXURL,
        14400,
        "Reference fixing",
    )
for country, region in [
    ("GBR", "United Kingdom"),
    ("USA", "United States"),
    ("EMU", "Euro area"),
    ("CHN", "China"),
    ("JPN", "Japan"),
]:
    for metric, label, indicator in [
        ("CPI", "Consumer price inflation", "FP.CPI.TOTL.ZG"),
        ("GDP", "Real GDP growth", "NY.GDP.MKTP.KD.ZG"),
    ]:
        register(
            country + "-" + metric,
            region + " · " + label,
            "Macro economy",
            "World Bank WDI",
            "%",
            "Annual observation",
            f"https://api.worldbank.org/v2/country/{country}/indicator/{indicator}?source=2&format=json&per_page=70",
            86400,
            "National aggregate",
        )
register(
    "UST",
    "Treasury par curve",
    "Fixed income",
    "US Treasury",
    "%",
    "Daily par yields",
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value=",
    14400,
    "US Treasury reference",
)
register(
    "FED",
    "Board press releases",
    "Policy wire",
    "Federal Reserve Board",
    "",
    "Official release",
    "https://www.federalreserve.gov/feeds/press_all.xml",
    1800,
    "Publisher",
)
TENORS = [
    "1MONTH",
    "3MONTH",
    "6MONTH",
    "1YEAR",
    "2YEAR",
    "3YEAR",
    "5YEAR",
    "7YEAR",
    "10YEAR",
    "20YEAR",
    "30YEAR",
]

for key, (label, unit) in pinksheet.SERIES.items():
    register(
        key,
        label,
        "Commodities",
        "World Bank Pink Sheet",
        "USD/" + unit,
        "Monthly benchmark",
        pinksheet.URL,
        86400,
        "Published benchmark",
    )
COMPANIES = {
    "AAPL": ("Apple Inc.", "0000320193"),
    "HSBA": ("HSBC Holdings plc", "0001089113"),
}
for key, (label, cik) in COMPANIES.items():
    register(
        key,
        label,
        "Equity filings",
        "SEC EDGAR",
        "",
        "Filing disclosure",
        "https://data.sec.gov/submissions/CIK" + cik + ".json",
        3600,
        "SEC registrant",
    )

FACTS = {
    "AAPL-REV": ("Revenue", "RevenueFromContractWithCustomerExcludingAssessedTax"),
    "AAPL-NET": ("Net income", "NetIncomeLoss"),
    "AAPL-ASSETS": ("Total assets", "Assets"),
}
for key, (title, concept) in FACTS.items():
    register(
        key,
        "Apple · " + title,
        "Company accounts",
        "SEC EDGAR",
        "USD",
        "Annual 10-K observation",
        "https://data.sec.gov/api/xbrl/companyconcept/CIK0000320193/us-gaap/"
        + concept
        + ".json",
        86400,
        "US GAAP consolidated",
    )


def fetch(url):
    agent = "AsterPrivateResearch/1.0"
    if url.startswith("https://data.sec.gov/") and os.environ.get("ASTER_SEC_CONTACT"):
        agent += " " + os.environ["ASTER_SEC_CONTACT"]
    req = urllib.request.Request(url, headers={"User-Agent": agent, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=15) as response:
        raw = response.read(6_000_001)
    if len(raw) > 6_000_000:
        raise ValueError("Response too large")
    return raw


def number(x):
    v = float(x)
    if not math.isfinite(v):
        raise ValueError("Non-finite observation")
    return v


def daily(s):
    d = date.fromisoformat(s[:10])
    if d > datetime.now(timezone.utc).date():
        raise ValueError("Future observation")
    return d.isoformat()


def normalize(rows):
    result = {}
    for row in rows:
        key = row["date"]
        if key in result and result[key] != row:
            raise ValueError("Conflicting duplicate observation")
        result[key] = row
    if not result:
        raise ValueError("No valid observations returned")
    return [result[k] for k in sorted(result)]


def decode(key, raw):
    group = CATALOG[key]["group"]
    rows = []
    if key in pinksheet.SERIES:
        rows = [dict(date=d, value=number(v)) for d, v in pinksheet.read(raw)[key]]
    elif key in FACTS:
        obj = json.loads(raw)
        if (
            int(obj["cik"]) != 320193
            or obj["tag"] != FACTS[key][1]
            or obj["taxonomy"] != "us-gaap"
        ):
            raise ValueError("Financial concept mismatch")
        latest = {}
        for f in obj["units"]["USD"]:
            if f["form"] not in ("10-K", "10-K/A"):
                continue
            start = f.get("start")
            if key != "AAPL-ASSETS" and (
                not start
                or not 350
                <= (date.fromisoformat(f["end"]) - date.fromisoformat(start)).days
                <= 375
            ):
                continue
            if key == "AAPL-ASSETS" and (start or f["end"][5:7] not in ("09", "10")):
                continue
            end = daily(f["end"])
            filed = daily(f["filed"])
            acc = f["accn"]
            if not re.fullmatch(r"\d{10}-\d{2}-\d{6}", acc):
                raise ValueError("Invalid accession")
            data = dict(
                date=end,
                start=start,
                filed=filed,
                value=number(f["val"]),
                accession=acc,
                link=f"https://www.sec.gov/Archives/edgar/data/320193/{acc.replace('-', '')}/{acc}-index.htm",
            )
            if end not in latest or (filed, acc) > (
                latest[end]["filed"],
                latest[end]["accession"],
            ):
                latest[end] = data
        rows = list(latest.values())
    elif key in COMPANIES:
        obj = json.loads(raw)
        cik = COMPANIES[key][1]
        if int(obj["cik"]) != int(cik):
            raise ValueError("Registrant mismatch")
        f = obj["filings"]["recent"]
        for day, form, acc, report in zip(
            f["filingDate"],
            f["form"],
            f["accessionNumber"],
            f["reportDate"],
            strict=True,
        ):
            if re.fullmatch(r"\d{10}-\d{2}-\d{6}", acc):
                link = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{acc}-index.htm"
                rows.append(
                    dict(
                        date=daily(day),
                        form=form,
                        report=report,
                        accession=acc,
                        link=link,
                    )
                )
        if not rows:
            raise ValueError("No valid filings")
        return sorted(rows[:100], key=lambda r: (r["date"], r["accession"]))
    elif group == "Digital assets":
        for bar in json.loads(raw):
            if int(bar[6]) >= time.time() * 1000:
                continue
            o, h, l, c, v = map(number, bar[1:6])
            if min(o, l, c) <= 0 or h < max(o, c, l) or l > min(o, c) or v < 0:
                raise ValueError("Invalid candle")
            d = datetime.fromtimestamp(int(bar[0]) / 1000, timezone.utc)
            if d.hour or d.minute or int(bar[6]) - int(bar[0]) != 86399999:
                raise ValueError("Unexpected candle period")
            rows.append(
                dict(
                    date=daily(d.date().isoformat()),
                    value=c,
                    open=o,
                    high=h,
                    low=l,
                    volume=v,
                )
            )
    elif key in FX:
        rates = {}
        for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
            if (
                row["CURRENCY_DENOM"] != "EUR"
                or row["FREQ"] != "D"
                or row["EXR_TYPE"] != "SP00"
                or not row["OBS_VALUE"]
            ):
                continue
            day = rates.setdefault(daily(row["TIME_PERIOD"]), {"EUR": 1.0})
            v = number(row["OBS_VALUE"])
            if v <= 0 or day.get(row["CURRENCY"], v) != v:
                raise ValueError("Invalid reference rate")
            day[row["CURRENCY"]] = v
        for d, day in rates.items():
            if key[:3] in day and key[3:] in day:
                rows.append(dict(date=d, value=day[key[3:]] / day[key[:3]]))
    elif group == "Macro economy":
        for row in json.loads(raw)[1]:
            if (
                row["countryiso3code"] != key[:3]
                or row["indicator"]["id"] not in CATALOG[key]["url"]
            ):
                raise ValueError("Series mismatch")
            if row["value"] is not None:
                year = int(row["date"])
                if not 1900 <= year <= date.today().year:
                    raise ValueError("Invalid year")
                rows.append(dict(date=str(year), value=number(row["value"])))
    elif key == "UST":
        for props in ET.fromstring(raw).findall(".//{*}properties"):
            fields = {node.tag.split("}")[-1]: node.text for node in props}
            curve = {
                t: number(fields["BC_" + t]) for t in TENORS if fields.get("BC_" + t)
            }
            if "10YEAR" in curve:
                rows.append(
                    dict(
                        date=daily(fields["NEW_DATE"]),
                        value=curve["10YEAR"],
                        curve=curve,
                    )
                )
    else:
        for item in ET.fromstring(raw).findall(".//item"):
            link = item.findtext("link", "")
            if link.startswith("https://www.federalreserve.gov/") and item.findtext(
                "pubDate"
            ):
                rows.append(
                    dict(
                        date=parsedate_to_datetime(item.findtext("pubDate"))
                        .astimezone(timezone.utc)
                        .isoformat(),
                        title=item.findtext("title", ""),
                        link=link,
                    )
                )
        if not rows:
            raise ValueError("No dated releases")
        return sorted(rows, key=lambda r: r["date"])
    return normalize(rows)
