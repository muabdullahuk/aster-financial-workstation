"""Long-only manual ledger. Amounts are entered in each book's reporting currency."""

from datetime import date
from decimal import Decimal, InvalidOperation
import re
import uuid


def amount(v, positive=False):
    try:
        x = Decimal(str(v))
    except InvalidOperation:
        raise ValueError("Invalid decimal")
    if (
        not x.is_finite()
        or x < 0
        or x > Decimal("1e14")
        or x.as_tuple().exponent < -12
        or (positive and not x)
    ):
        raise ValueError("Enter a valid positive amount with at most 12 decimals")
    return x


def positions(rows):
    result = {}
    for r in rows:
        key = (r["book"], r["currency"], r["symbol"])
        pos = result.setdefault(key, [Decimal(0), Decimal(0), Decimal(0)])
        q, p, f = [Decimal(r[k]) for k in ("quantity", "price", "fee")]
        if r["side"] == "buy":
            pos[0] += q
            pos[1] += q * p + f
        else:
            if q > pos[0]:
                raise ValueError("Sale exceeds holdings on transaction date")
            removed = pos[1] if q == pos[0] else pos[1] * q / pos[0]
            pos[2] += q * p - f - removed
            pos[1] -= removed
            pos[0] -= q
    return [
        dict(
            book=k[0],
            currency=k[1],
            symbol=k[2],
            quantity=str(q),
            average=str(cost / q) if q else None,
            cost=str(cost),
            realised=str(realised),
        )
        for k, (q, cost, realised) in result.items()
    ]


def report(c):
    rows = [dict(r) for r in c.execute("SELECT * FROM entries ORDER BY day,rowid")]
    return dict(entries=rows, positions=positions(rows))


def append(c, args):
    book = args["book"].strip()
    symbol = args["symbol"].strip().upper()
    if not re.fullmatch(r"[\w .-]{1,40}", book) or not re.fullmatch(
        r"[A-Z0-9.:/-]{1,30}", symbol
    ):
        raise ValueError("Invalid book or instrument")
    if args["currency"] not in ("GBP", "USD", "EUR") or args["side"] not in (
        "buy",
        "sell",
    ):
        raise ValueError("Invalid currency or side")
    day = date.fromisoformat(args["day"])
    if day > date.today():
        raise ValueError("Future trade dates are invalid")
    values = [str(amount(args[k], k != "fee")) for k in ("quantity", "price", "fee")]
    ident = str(uuid.UUID(args["id"]))
    if not c.in_transaction:
        c.execute("BEGIN IMMEDIATE")
    old = c.execute("SELECT * FROM entries WHERE id=?", (ident,)).fetchone()
    entry = (ident, book, args["currency"], symbol, str(day), args["side"], *values)
    if old:
        if tuple(old) != entry:
            raise ValueError("Transaction identifier already used")
        return report(c)
    if c.execute(
        "SELECT 1 FROM entries WHERE book=? AND currency<>?", (book, args["currency"])
    ).fetchone():
        raise ValueError("Use the existing book currency")
    c.execute("INSERT INTO entries VALUES(?,?,?,?,?,?,?,?,?)", entry)
    return report(c)


def mark(c, args):
    book, symbol = args["book"], args["symbol"].strip().upper()
    day = date.fromisoformat(args["day"])
    if day > date.today():
        raise ValueError("Future mark dates are invalid")
    price = str(amount(args["price"]))
    if not c.execute(
        "SELECT 1 FROM entries WHERE book=? AND symbol=? AND day<=?",
        (book, symbol, str(day)),
    ).fetchone():
        raise ValueError("No matching transaction as of mark date")
    c.execute(
        "INSERT INTO marks VALUES(?,?,?,?) ON CONFLICT(book,symbol,day) DO UPDATE SET price=excluded.price",
        (book, symbol, str(day), price),
    )


def valuation(c, book, day):
    day = str(date.fromisoformat(day))
    if day > date.today().isoformat():
        raise ValueError("Future valuation dates are invalid")
    rows = [
        dict(r)
        for r in c.execute(
            "SELECT * FROM entries WHERE book=? AND day<=? ORDER BY day,rowid",
            (book, day),
        )
    ]
    items = positions(rows)
    total = Decimal(0)
    complete = True
    for p in items:
        quantity = Decimal(p["quantity"])
        m = c.execute(
            "SELECT * FROM marks WHERE book=? AND symbol=? AND day=?",
            (book, p["symbol"], day),
        ).fetchone()
        value = (
            quantity * Decimal(m["price"])
            if m
            else Decimal(0)
            if not quantity
            else None
        )
        p.update(
            mark=m["price"] if m else None,
            value=str(value) if value is not None else None,
            unrealised=str(value - Decimal(p["cost"])) if value is not None else None,
        )
        if value is None:
            complete = False
        else:
            total += value
    for p in items:
        p["weight"] = float(Decimal(p["value"]) / total) if complete and total else None
    return dict(
        positions=items,
        total=str(total) if complete and items else None,
        complete=complete and bool(items),
        day=day,
        book=book,
    )
