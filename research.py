"""Local model selects public evidence identifiers. Values and links are server-rendered."""

import json
import os
import urllib.request
from urllib.error import URLError
import engine


def evidence(query):
    if not isinstance(query, str) or not 2 <= len(query.strip()) <= 500:
        raise ValueError("Enter a research question of 2–500 characters")
    model = os.environ.get("ASTER_LOCAL_MODEL", "").strip()
    if not model:
        raise ValueError(
            "Local model is unconfigured. Set ASTER_LOCAL_MODEL to an installed Ollama model."
        )
    items = {}
    for k in engine.CATALOG:
        r = engine.snapshot(k)
        if not r["last"]:
            continue
        row = r["last"]
        items[k] = dict(
            id=k,
            name=r["name"],
            group=r["group"],
            date=row["date"],
            value=row.get("value"),
            unit=r["unit"],
            title=row.get("title") or row.get("form"),
            source=r["source"],
            status=r["status"],
            url=row.get("link")
            or r["url"] + (str(engine.datetime.now().year) if k == "UST" else ""),
        )
    schema = {
        "type": "object",
        "properties": {
            "ids": {
                "type": "array",
                "items": {"type": "string", "enum": list(items)},
                "maxItems": 5,
            }
        },
        "required": ["ids"],
    }
    prompt = "Choose up to five directly relevant evidence IDs for the question. Return an empty list if the facts cannot answer it. Only select. Never infer causes, forecasts or missing values."
    body = dict(
        model=model,
        stream=False,
        format=schema,
        options={"temperature": 0},
        messages=[
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": json.dumps(
                    dict(question=query, catalog=list(items.values()))
                ),
            },
        ],
    )
    req = urllib.request.Request(
        "http://127.0.0.1:11434/api/chat",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as response:
            ids = json.loads(json.load(response)["message"]["content"])["ids"]
    except (URLError, TimeoutError, KeyError, ValueError) as exc:
        raise ValueError(
            "Local model unavailable or response invalid. Check Ollama and the configured model."
        ) from exc
    if (
        not isinstance(ids, list)
        or len(ids) > 5
        or any(not isinstance(k, str) or k not in items for k in ids)
    ):
        raise ValueError("Model selected invalid evidence")
    return dict(model=model, items=[items[k] for k in dict.fromkeys(ids)])
