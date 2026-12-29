"""Pure analytics. Price return observations only; no look-forward interpolation."""

from datetime import date
import math
import statistics as st


def analyse(rows, periods):
    p = [r["value"] for r in rows]
    if len(p) < 2 or min(p) <= 0:
        return {}
    returns = [b / a - 1 for a, b in zip(p, p[1:])]
    peak = p[0]
    dd = 0.0
    for x in p:
        peak = max(peak, x)
        dd = min(dd, x / peak - 1)
    return dict(
        change=p[-1] / p[-2] - 1,
        total=p[-1] / p[0] - 1,
        drawdown=dd,
        volatility=st.stdev(returns) * math.sqrt(periods) if len(returns) > 1 else None,
        sma20=st.mean(p[-20:]) if len(p) >= 20 else None,
        n=len(p),
        periods=periods,
    )


def option(s, k, t, r, sigma):
    if min(s, k, t, sigma) <= 0:
        raise ValueError("Spot, strike, tenor and volatility must be positive")
    cdf = lambda x: 0.5 * math.erfc(-x / math.sqrt(2))
    d1 = (math.log(s / k) + (r + sigma**2 / 2) * t) / (sigma * math.sqrt(t))
    d2 = d1 - sigma * math.sqrt(t)
    discount = math.exp(-r * t)
    return dict(
        call=s * cdf(d1) - k * discount * cdf(d2),
        put=k * discount * cdf(-d2) - s * cdf(-d1),
        call_delta=cdf(d1),
        put_delta=cdf(d1) - 1,
    )


def dcf(fcf, growth, wacc, terminal, years, net_debt, shares):
    if (
        wacc <= terminal
        or min(wacc, growth, terminal) <= -1
        or shares <= 0
        or not 1 <= years <= 50
        or int(years) != years
    ):
        raise ValueError(
            "Check growth, discount rate, horizon and shares; WACC must exceed terminal growth"
        )
    cash = [fcf * (1 + growth) ** i for i in range(1, int(years) + 1)]
    pv = sum(v / (1 + wacc) ** i for i, v in enumerate(cash, 1))
    tv = cash[-1] * (1 + terminal) / (wacc - terminal) / (1 + wacc) ** years
    return dict(
        forecast_pv=pv,
        terminal_pv=tv,
        enterprise=pv + tv,
        equity=pv + tv - net_debt,
        per_share=(pv + tv - net_debt) / shares,
    )


def backtest(rows, window, bps):
    if int(window) != window or not 2 <= window < len(rows) - 1 or not 0 <= bps <= 500:
        raise ValueError("Insufficient history or invalid window / cost")
    if rows and "date" in rows[0]:
        dates = [date.fromisoformat(row["date"]) for row in rows]
        if any((b - a).days != 1 for a, b in zip(dates, dates[1:])):
            raise ValueError("Daily spot history has a gap; backtest unavailable")
    # Close signal at t-1, execute at t open, hold until next open. Final exit at last open.
    p = [r["value"] for r in rows]
    wealth = 1.0
    held = False
    trades = 0
    peak = 1.0
    dd = 0.0
    for i in range(int(window), len(p) - 1):
        signal = p[i - 1] > st.mean(p[i - int(window) : i])
        if held != signal:
            wealth *= 1 - bps / 10000
            trades += 1
        held = signal
        if held:
            wealth *= rows[i + 1]["open"] / rows[i]["open"]
        peak = max(peak, wealth)
        dd = min(dd, wealth / peak - 1)
    if held:
        wealth *= 1 - bps / 10000
        trades += 1
    return dict(
        net_return=wealth - 1,
        max_drawdown=min(dd, wealth / peak - 1),
        one_way_trades=trades,
        buy_hold_return=(1 - bps / 10000) ** 2
        * rows[-1]["open"]
        / rows[int(window)]["open"]
        - 1,
    )


def bond(face, coupon, ytm, years, frequency):
    if (
        face <= 0
        or coupon < 0
        or frequency not in (1, 2, 4)
        or not 0 < years <= 100
        or ytm <= -frequency
    ):
        raise ValueError("Check face, coupon, yield, tenor and payment frequency")
    n = years * frequency
    if int(n) != n:
        raise ValueError("Tenor must span whole coupon periods")
    n = int(n)
    rate = 1 + ytm / frequency
    flows = [
        (face * coupon / frequency + (face if i == n else 0)) / rate**i
        for i in range(1, n + 1)
    ]
    price = sum(flows)
    mac = sum(i * v / frequency for i, v in enumerate(flows, 1)) / price
    convex = sum(i * (i + 1) * v for i, v in enumerate(flows, 1)) / (
        frequency**2 * price * rate**2
    )
    return dict(
        price=price,
        macaulay_years=mac,
        modified_duration=mac / rate,
        convexity=convex,
        dv01=price * mac / rate * 0.0001,
    )


def correlation(a, b):
    def changes(rows):
        return {
            (p["date"], q["date"]): q["value"] / p["value"] - 1
            for p, q in zip(rows, rows[1:])
            if p["value"] > 0
        }

    x, y = changes(a), changes(b)
    periods = sorted(x.keys() & y.keys())
    if len(periods) < 3:
        raise ValueError("Fewer than three matching return intervals")
    v = [x[d] for d in periods]
    w = [y[d] for d in periods]
    if not st.stdev(v) or not st.stdev(w):
        raise ValueError("Undefined correlation for a constant sample")
    return dict(
        pearson=st.correlation(v, w),
        sample_covariance=st.covariance(v, w),
        intervals=len(v),
        first=periods[0][0],
        last=periods[-1][1],
    )


def technical(rows):
    """Trailing indicators. SMA-seeded EMA; Wilder seeds first 14 changes."""
    prices = [v["value"] for v in rows]

    def ema(values, n):
        state = None
        out = [None] * len(values)
        for i in range(n - 1, len(values)):
            state = (
                st.mean(values[:n])
                if state is None
                else state + 2 / (n + 1) * (values[i] - state)
            )
            out[i] = state
        return out

    short, long = ema(prices, 12), ema(prices, 26)
    macd = [s - l for s, l in zip(short, long) if l is not None]
    diffs = [b - a for a, b in zip(prices, prices[1:])]
    gains = [max(d, 0) for d in diffs]
    losses = [max(-d, 0) for d in diffs]

    def wilder(values):
        if len(values) < 14:
            return None
        v = st.mean(values[:14])
        for x in values[14:]:
            v = (13 * v + x) / 14
        return v

    gain, loss = wilder(gains), wilder(losses)
    rsi = (
        None
        if gain is None or (loss == 0 and gain == 0)
        else 100
        if loss == 0
        else 100 - 100 / (1 + gain / loss)
    )
    avg = st.mean(prices[-20:]) if len(prices) >= 20 else None
    sd = st.pstdev(prices[-20:]) if avg is not None else None
    tr = []
    if rows and "high" in rows[0]:
        for i, r in enumerate(rows):
            prev = rows[i - 1]["value"] if i else r["open"]
            tr.append(
                max(r["high"] - r["low"], abs(r["high"] - prev), abs(r["low"] - prev))
            )
    return dict(
        sma20=avg,
        ema20=ema(prices, 20)[-1] if prices else None,
        rsi14=rsi,
        macd=macd[-1] if macd else None,
        signal9=ema(macd, 9)[-1] if macd else None,
        upper_band=avg + 2 * sd if avg is not None else None,
        lower_band=avg - 2 * sd if avg is not None else None,
        atr14=wilder(tr),
    )
