"use strict";
const $ = (id) => document.getElementById(id);
const esc = (v) =>
  String(v ?? "—").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const fmt = (x, n = 4) =>
  Number.isFinite(x)
    ? x.toLocaleString("en-GB", { maximumFractionDigits: n })
    : "—";
const pct = (x) => (Number.isFinite(x) ? fmt(100 * x, 2) + "%" : "—");
const utc = (t) =>
  t
    ? new Date(t * 1000).toISOString().replace("T", " ").slice(0, 19) + " UTC"
    : "—";
const menu = {
  MARKETS: ["◫", "Market desk"],
  FACTS: ["≡", "Company accounts"],
  EQUITY: ["▧", "Equity filings"],
  CMDTY: ["◩", "Commodities"],
  FX: ["⇄", "Foreign exchange"],
  CRYPTO: ["◇", "Digital assets"],
  ECON: ["◎", "Macro economy"],
  YIELD: ["⌁", "Yield curve"],
  NEWS: ["≡", "Policy wire"],
  SCREEN: ["⊞", "Series explorer"],
  QUANT: ["∿", "Quant laboratory"],
  MODELS: ["ƒ", "Valuation models"],
  RISK: ["△", "Portfolio exposure"],
  CORR: ["≈", "Correlations"],
  AI: ["◇", "Evidence search"],
  PORT: ["▤", "Portfolio ledger"],
  ALERTS: ["◌", "Alert monitor"],
  HEALTH: ["◈", "System health"],
  HELP: ["?", "Commands"],
};
function saved(k, f) {
  try {
    return JSON.parse(localStorage.getItem("aster." + k)) ?? f;
  } catch {
    return f;
  }
}
function save(k, v) {
  localStorage.setItem("aster." + k, JSON.stringify(v));
}
let page = saved("page", "MARKETS"),
  key = saved("instrument", "GBPUSD"),
  range = saved("range", 90),
  watch = saved("watch", ["GBPUSD", "BTCUSDT", "EURGBP", "UST"]),
  history = saved("history", []),
  historyPos = 0;
let desk,
  series,
  generation = 0,
  socket,
  timer,
  retry = 1000,
  tape = [],
  lastTrade = 0,
  streamKey = "",
  streamVia = "",
  relayState = "",
  selectedModel = "options",
  filter = saved("screenFilter", ""),
  sortBy = saved("screenSort", "id"),
  chartStyle = saved("chart", "line");
const catalog = () => desk?.catalog ?? [],
  find = (k) => catalog().find((r) => r.id === k);
const instrument = (k) =>
  '<button data-key="' + esc(k) + '">' + esc(k) + "</button>";
const panel = (title, body, hint = "") =>
  '<section class="panel"><div class="panelhead"><h2>' +
  esc(title) +
  "</h2>" +
  hint +
  "</div>" +
  body +
  "</section>";
const wrap = (s) => '<div class="body">' + s + "</div>";
const empty = (s) => '<div class="empty">' + esc(s) + "</div>";
const badge = (s) => '<span class="tag">' + esc(s) + "</span>";
function table(headers, rows) {
  return (
    '<div class="tablewrap"><table><thead><tr>' +
    headers.map((h) => "<th>" + esc(h) + "</th>").join("") +
    "</tr></thead><tbody>" +
    rows
      .map(
        (r) => "<tr>" + r.map((c) => "<td>" + c + "</td>").join("") + "</tr>",
      )
      .join("") +
    "</tbody></table></div>"
  );
}
function fields(entries) {
  return (
    "<dl>" +
    entries
      .map(([k, v]) => "<dt>" + esc(k) + "</dt><dd>" + esc(v) + "</dd>")
      .join("") +
    "</dl>"
  );
}
function change(r) {
  return r?.last?.value > 0 && r?.previous?.value > 0
    ? r.last.value / r.previous.value - 1
    : null;
}
function move(r) {
  let x = change(r);
  return (
    '<span class="' +
    (x < 0 ? "negative" : "positive") +
    '">' +
    (x > 0 ? "+" : "") +
    pct(x) +
    "</span>"
  );
}
function getData(path, options) {
  return fetch(path, options).then(async (r) => {
    let v = await r.json();
    if (!r.ok) throw Error(v.error ?? "Request failed");
    return v;
  });
}
const post = (path, v) =>
  getData(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Aster-Token": desk.token,
    },
    body: JSON.stringify(v),
  });
function error(msg) {
  $("error").textContent = msg;
}
function go(p, k) {
  if (!(p in menu)) p = "MARKETS";
  page = p;
  if (k) key = k;
  save("page", p);
  save("instrument", key);
  error("");
  render();
}
function openSeries(k) {
  let r = find(k);
  if (!r) return;
  go(
    {
      "Company accounts": "FACTS",
      "Equity filings": "EQUITY",
      Commodities: "CMDTY",
      "Foreign exchange": "FX",
      "Digital assets": "CRYPTO",
      "Fixed income": "YIELD",
      "Policy wire": "NEWS",
      "Macro economy": "ECON",
    }[r.group],
    k,
  );
}
function controls(ids) {
  return (
    '<select id="pick" aria-label="Select series">' +
    ids
      .map(
        (r) =>
          '<option value="' +
          r.id +
          '" ' +
          (r.id === key ? "selected" : "") +
          ">" +
          esc(r.id + " · " + r.name) +
          "</option>",
      )
      .join("") +
    "</select>"
  );
}
function chartPanel(r) {
  let a = r.analytics,
    price = r.group === "Digital assets" || r.group === "Foreign exchange",
    visible = range === 365 ? r.rows : r.rows.slice(-range);
  return panel(
    r.name,
    '<div class="quote"><div><small>' +
      esc(r.id + "  /  " + r.unit) +
      "</small><br><strong>" +
      fmt(r.last?.value) +
      "</strong> " +
      (price ? move(r) : "") +
      '</div><div class="tabs">' +
      [30, 90, 365]
        .map(
          (n) =>
            '<button class="' +
            (n === range ? "active" : "") +
            '" data-range="' +
            n +
            '">' +
            (n === 365 ? "ALL" : n + " obs") +
            "</button>",
        )
        .join("") +
      '</div></div><div class="resizeplot"><canvas class="plot" id="plot" aria-label="Historical ' +
      esc(r.id) +
      ' observations"></canvas></div><div class="hint" id="point">' +
      esc(visible[0]?.date) +
      " — " +
      esc(r.last?.date) +
      " · " +
      esc(r.cadence) +
      '</div><div class="metrics">' +
      (price
        ? [
            ["Full sample return", pct(a.total)],
            ["Peak drawdown", pct(a.drawdown)],
            ["Annualised vol.", pct(a.volatility)],
          ]
        : [
            ["Observations", r.count],
            ["Period", r.last?.date],
            ["Unit", r.unit],
          ]
      )
        .map(
          ([k, v]) =>
            "<div><small>" + esc(k) + "</small><b>" + esc(v) + "</b></div>",
        )
        .join("") +
      "</div>",
    '<div class="charttools">' +
      (r.group === "Digital assets"
        ? '<select id="chartstyle" aria-label="Chart style">' +
          ["line", "candles"]
            .map(
              (t) =>
                "<option " +
                (t === chartStyle ? "selected" : "") +
                ">" +
                t +
                "</option>",
            )
            .join("") +
          "</select>"
        : "") +
      '<button id="full" title="Full-screen chart">Expand</button><button id="png" title="Download chart image">PNG</button><button id="export">CSV ↓</button></div>',
  );
}
function draw(r, index = null) {
  let canvas = $("plot");
  if (!canvas) return;
  let rows = range === 365 ? r.rows : r.rows.slice(-range),
    box = canvas.getBoundingClientRect(),
    w = box.width,
    h = box.height;
  if (!w || !h) return;
  let dpr = window.devicePixelRatio || 1;
  canvas.width = w * dpr;
  canvas.height = h * dpr;
  let ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);
  ctx.font = "10px monospace";
  ctx.fillStyle = "#a1ada5";
  if (!rows.length) {
    ctx.fillText("Awaiting verified observations", 16, h / 2);
    return;
  }
  let candles = r.group === "Digital assets" && chartStyle === "candles",
    left = 12,
    right = w - 67,
    top = 15,
    bottom = h - 25;
  let low = Math.min(...rows.map((v) => (candles ? v.low : v.value))),
    high = Math.max(...rows.map((v) => (candles ? v.high : v.value)));
  let pad = (high - low) * 0.08 || Math.abs(high) * 0.01 || 1;
  low -= pad;
  high += pad;
  const x = (i) => left + ((right - left) * i) / Math.max(1, rows.length - 1),
    y = (v) => bottom - ((v - low) / (high - low)) * (bottom - top);
  for (let i = 0; i < 5; i++) {
    let v = low + ((high - low) * i) / 4;
    ctx.strokeStyle = "#303830";
    ctx.beginPath();
    ctx.moveTo(left, y(v));
    ctx.lineTo(right, y(v));
    ctx.stroke();
    ctx.fillText(fmt(v), right + 5, y(v) + 3);
  }
  if (candles) {
    let width = Math.max(1, ((right - left) / rows.length) * 0.65);
    rows.forEach((v, i) => {
      ctx.fillStyle = ctx.strokeStyle =
        v.value >= v.open ? "#c4f58a" : "#ffaaa0";
      ctx.beginPath();
      ctx.moveTo(x(i), y(v.high));
      ctx.lineTo(x(i), y(v.low));
      ctx.stroke();
      ctx.fillRect(
        x(i) - width / 2,
        Math.min(y(v.open), y(v.value)),
        width,
        Math.max(1, Math.abs(y(v.open) - y(v.value))),
      );
    });
  } else {
    ctx.beginPath();
    rows.forEach((v, i) =>
      i ? ctx.lineTo(x(i), y(v.value)) : ctx.moveTo(x(i), y(v.value)),
    );
    ctx.strokeStyle = "#c4f58a";
    ctx.lineWidth = 1.8;
    ctx.stroke();
    ctx.lineTo(x(rows.length - 1), bottom);
    ctx.lineTo(left, bottom);
    ctx.closePath();
    ctx.fillStyle = "rgba(184,228,137,.075)";
    ctx.fill();
  }
  ctx.fillStyle = "#a1ada5";
  for (let i of new Set([0, Math.floor(rows.length / 2), rows.length - 1])) {
    ctx.fillText(rows[i].date, Math.min(x(i), right - 58), h - 5);
  }
  if (index !== null) {
    let i = Math.max(
      0,
      Math.min(
        rows.length - 1,
        Math.round(((index - left) / (right - left)) * (rows.length - 1)),
      ),
    );
    let v = rows[i];
    ctx.strokeStyle = "#b6c9aa";
    ctx.setLineDash([3, 4]);
    ctx.beginPath();
    ctx.moveTo(x(i), top);
    ctx.lineTo(x(i), bottom);
    ctx.stroke();
    $("point").textContent =
      v.date +
      "  ·  " +
      fmt(v.value) +
      " " +
      r.unit +
      (candles
        ? "  O " + fmt(v.open) + "  H " + fmt(v.high) + "  L " + fmt(v.low)
        : "");
  }
  canvas.onpointermove = (e) =>
    draw(r, e.clientX - canvas.getBoundingClientRect().left);
  canvas.onpointerleave = () => {
    draw(r);
    $("point").textContent =
      rows[0].date + " — " + rows.at(-1).date + " · " + r.cadence;
  };
}
function provenance(r) {
  let age = r.last
    ? Math.floor(
        (Date.now() -
          Date.parse(
            r.last.date.length === 4 ? r.last.date + "-12-31" : r.last.date,
          )) /
          86400000,
      )
    : null;
  return panel(
    "Source record",
    wrap(
      fields([
        ["Provider", r.source],
        ["Instrument", r.id],
        ["Venue", r.venue],
        ["Unit", r.unit || "—"],
        ["Classification", r.cadence],
        ["Observation", r.last?.date],
        [
          "Observation age",
          age === null ? "—" : Math.max(age, 0) + " days (period basis)",
        ],
        ["Last retrieval", utc(r.success)],
        ["Feed status", r.status],
        [
          "Market status",
          r.group === "Digital assets"
            ? "24/7 schedule · venue health unverified"
            : "Reference publication",
        ],
        ["History", r.count + " observations"],
      ]) +
        '<p class="note">' +
        esc(r.error || "") +
        '</p><a href="' +
        esc(r.url + (r.id === "UST" ? new Date().getUTCFullYear() : "")) +
        '" target="_blank" rel="noreferrer">Provider endpoint ↗</a>',
    ),
  );
}
function seriesTable(rows) {
  return table(
    ["Instrument", "Observation", "Unit", "As of", "Feed"],
    rows.map((r) => [
      instrument(r.id),
      fmt(r.last?.value),
      esc(r.unit),
      esc(r.last?.date),
      esc(r.status),
    ]),
  );
}
function watchPanel() {
  return panel(
    "My watchlist",
    watch.length
      ? seriesTable(watch.map(find).filter(Boolean))
      : empty("Open a series and select Watch."),
    "<small>" + watch.length + " SERIES</small>",
  );
}
function stories(r, n = 10) {
  return r?.rows?.length
    ? r.rows
        .slice(-n)
        .reverse()
        .map(
          (v) =>
            '<a class="story" target="_blank" rel="noreferrer" href="' +
            esc(v.link) +
            '"><small>FEDERAL RESERVE BOARD · ' +
            esc(v.date) +
            "</small>" +
            esc(v.title) +
            " ↗</a>",
        )
        .join("")
    : empty(r?.error || "Waiting for publisher data");
}
function strip() {
  return (
    '<div class="strip">' +
    ["GBPUSD", "BTCUSDT", "EURGBP", "UST"]
      .map((k) => {
        let r = find(k);
        return (
          '<button class="tile" data-key="' +
          k +
          '"><small>' +
          esc(k === "UST" ? "US 10Y PAR · %" : k + " · " + r.unit) +
          "</small><strong>" +
          fmt(r.last?.value) +
          "</strong><em>" +
          esc(r.last?.date ?? r.status) +
          " · " +
          esc(r.status) +
          "</em></button>"
        );
      })
      .join("") +
    "</div>"
  );
}
function modelForm(model) {
  const config = {
    bond: [
      ["face", "Face value"],
      ["coupon", "Annual coupon (decimal)"],
      ["ytm", "Annual yield (decimal)"],
      ["years", "Years to maturity"],
      ["frequency", "Coupons per year (1, 2, 4)"],
    ],
    options: [
      ["s", "Spot"],
      ["k", "Strike"],
      ["t", "Years to expiry"],
      ["r", "Risk-free rate (decimal)"],
      ["sigma", "Annual volatility (decimal)"],
    ],
    dcf: [
      ["fcf", "Base annual free cash flow"],
      ["growth", "Forecast growth (decimal)"],
      ["wacc", "WACC (decimal)"],
      ["terminal", "Terminal growth (decimal)"],
      ["years", "Forecast years"],
      ["net_debt", "Net debt"],
      ["shares", "Shares outstanding"],
    ],
  };
  return panel(
    model === "options"
      ? "European option valuation"
      : model === "bond"
        ? "Fixed-rate bond pricing"
        : "Discounted cash flow",
    wrap(
      '<p class="note">' +
        (model === "bond"
          ? "Valuation on a coupon date, flat nominal yield, level coupons, principal repaid at maturity. DV01 reports the approximate price decline for a one-basis-point rise."
          : model === "options"
            ? "Black–Scholes with continuous compounding, constant volatility and zero dividends. Outputs are theoretical values in the input currency."
            : "Enter unlevered cash flows and net debt in the same currency and scale. End-of-year discounting, constant forecast growth and a Gordon terminal value.") +
        '</p><form id="model"><div class="fields">' +
        config[model]
          .map(
            ([k, v]) =>
              "<label>" +
              v +
              '<input name="' +
              k +
              '" type="number" step="any" required></label>',
          )
          .join("") +
        '</div><button class="primary">Calculate valuation</button></form><div class="result" id="result"></div>',
    ),
  );
}
function exportRows(rows, name) {
  if (!rows.length) return;
  let keys = Object.keys(rows[0]);
  let csv = [
    keys,
    ...rows.map((r) =>
      keys.map((k) => (typeof r[k] === "object" ? JSON.stringify(r[k]) : r[k])),
    ),
  ]
    .map((row) =>
      row
        .map((v) => '"' + String(v ?? "").replaceAll('"', '""') + '"')
        .join(","),
    )
    .join("\r\n");
  let url = URL.createObjectURL(new Blob([csv], { type: "text/csv" })),
    a = document.createElement("a");
  a.href = url;
  a.download = name + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
function stopStream() {
  streamKey = "";
  clearTimeout(timer);
  if (socket) {
    socket.onclose = null;
    socket.onmessage = null;
    socket.close();
    socket = null;
  }
  tape = [];
  lastTrade = 0;
  streamVia = "";
  relayState = "";
  retry = 1000;
}
function live(k) {
  if (streamKey === k) return;
  stopStream();
  streamKey = k;
  function connect() {
    if (streamKey !== k) return;
    socket = new WebSocket(
      "wss://data-stream.binance.vision/ws/" + k.toLowerCase() + "@trade",
    );
    socket.onmessage = (e) => {
      try {
        let d = JSON.parse(e.data);
        if (
          d.s !== k ||
          d.e !== "trade" ||
          !Number.isFinite(d.T) ||
          !Number.isFinite(+d.p) ||
          +d.p <= 0 ||
          +d.q <= 0 ||
          !Number.isFinite(+d.q) ||
          d.T > Date.now() + 5000 ||
          d.T < lastTrade
        )
          return;
        lastTrade = d.T;
        streamVia = "DIRECT";
        retry = 1000;
        tape.unshift([
          new Date(d.T).toISOString().slice(11, 23),
          fmt(+d.p),
          fmt(+d.q, 6),
        ]);
        tape = tape.slice(0, 6);
        if ($("trades"))
          $("trades").innerHTML = table(
            ["UTC", "Price · USDT", "Quantity"],
            tape,
          );
      } catch {}
    };
    socket.onclose = () => {
      if (streamKey === k) {
        timer = setTimeout(connect, retry);
        retry = Math.min(retry * 2, 60000);
      }
    };
  }
  connect();
}
function command(raw) {
  let q = raw.trim().toUpperCase();
  if (!q) return;
  history = [...history.filter((x) => x !== q), q].slice(-40);
  save("history", history);
  historyPos = history.length;
  let first = q.split(" ")[0];
  let suffix = {
    "Equity filings": "EQUITY",
    "Digital assets": "MARKET",
    "Foreign exchange": "FX",
    Commodities: "CMDTY",
    "Macro economy": "ECON",
  }[find(first)?.group];
  if (find(first) && (q === first || q === first + " " + suffix))
    openSeries(first);
  else if (q === "BTC MARKET") openSeries("BTCUSDT");
  else if (q === "UK ECON") openSeries("GBR-CPI");
  else if (q === "OPTIONS" || q === "DCF") {
    selectedModel = q === "DCF" ? "dcf" : "options";
    go("MODELS");
  } else if (q === "BACKTEST") go("QUANT", "BTCUSDT");
  else if (menu[q]) go(q);
  else {
    error("Unknown command “" + raw + "”. Type HELP for available functions.");
    return;
  }
  $("cmd").value = "";
}
function formField(key, label, type = "text", value = "") {
  return (
    "<label>" +
    esc(label) +
    '<input required name="' +
    key +
    '" type="' +
    type +
    '" ' +
    (type === "number" ? 'step="any"' : "") +
    ' value="' +
    esc(value) +
    '"></label>'
  );
}
function sel(name, label, items) {
  return (
    "<label>" +
    esc(label) +
    '<select name="' +
    name +
    '">' +
    items.map((x) => "<option>" + esc(x) + "</option>").join("") +
    "</select></label>"
  );
}
const values = (form) => Object.fromEntries(new FormData(form));
const resultFields = (data) =>
  fields(
    Object.entries(data).map(([k, v]) => [
      k.replaceAll("_", " "),
      typeof v === "number" ? fmt(v, 6) : v,
    ]),
  );
let book, news;
async function render() {
  if (!desk) return;
  const version = ++generation;
  const group = {
    FACTS: "Company accounts",
    CMDTY: "Commodities",
    EQUITY: "Equity filings",
    FX: "Foreign exchange",
    CRYPTO: "Digital assets",
    ECON: "Macro economy",
    YIELD: "Fixed income",
    QUANT: "Digital assets",
  }[page];
  if (group && find(key)?.group !== group)
    key = catalog().find((r) => r.group === group).id;
  if (
    page === "MARKETS" &&
    (!find(key) || ["FED", "AAPL", "HSBA"].includes(key))
  )
    key = "GBPUSD";
  if (page !== "CRYPTO" || streamKey !== key) stopStream();
  $("crumb").textContent = page;
  $("nav").innerHTML = Object.entries(menu)
    .map(
      ([p, [icon, label]]) =>
        '<button data-page="' +
        p +
        '" class="' +
        (p === page ? "active" : "") +
        '"><i>' +
        icon +
        "</i>" +
        label +
        "</button>",
    )
    .join("");
  let current, wire, ledgerData;
  try {
    const need = Boolean(group || page === "MARKETS");
    [current, wire, ledgerData] = await Promise.all([
      need ? getData("/api/series/" + key) : null,
      ["MARKETS", "NEWS"].includes(page) ? getData("/api/series/FED") : null,
      ["PORT", "RISK"].includes(page) ? getData("/api/ledger") : null,
    ]);
  } catch (e) {
    if (version === generation) error(e.message);
    return;
  }
  if (version !== generation) return;
  series = current;
  news = wire;
  book = ledgerData;
  const names = {
    FACTS: "Company accounts",
    RISK: "Portfolio exposure",
    AI: "Evidence search",
    CORR: "Return correlations",
    EQUITY: "Company filings",
    CMDTY: "Commodity benchmarks",
    MARKETS: "Market overview",
    FX: "Foreign exchange",
    CRYPTO: "Digital assets",
    ECON: "Economic monitor",
    YIELD: "Treasury yield curve",
    NEWS: "Policy wire",
    SCREEN: "Series explorer",
    QUANT: "Strategy laboratory",
    MODELS: "Valuation models",
    PORT: "Portfolio ledger",
    ALERTS: "Alert monitor",
    HEALTH: "System health",
    HELP: "Command directory",
  };
  let subtitle = {
    FACTS:
      "Apple annual US GAAP observations from SEC EDGAR. Each period uses the latest available filing.",
    RISK: "Dated manual marks, unrealised profit and loss, and position weights in book currency.",
    AI: "A local language model selects relevant source records from the connected dataset.",
    CORR: "Pairwise Pearson correlation using identical start and end dates for both return series.",
    EQUITY:
      "SEC EDGAR registrant disclosures. Open a filing to inspect the original documents.",
    CMDTY: "World Bank Pink Sheet · monthly nominal USD benchmark prices.",
    MARKETS: "Cross-asset observations and official policy releases.",
    FX: "Daily ECB reference rates. Non-EUR crosses use same-date euro fixings.",
    CRYPTO: "Binance spot · Completed UTC candles and a separate trade stream.",
    ECON: "Annual observations from World Development Indicators. Historical values may be revised.",
    YIELD: "US Treasury daily par yields · chart tracks the 10-year maturity.",
    NEWS: "Original announcements from the Federal Reserve Board.",
    SCREEN:
      "Search the instrument, source or series name. Missing observations remain visible.",
    QUANT: "Long-only moving-average strategy on completed daily spot candles.",
    MODELS: "User-supplied assumptions · theoretical outputs.",
    PORT: "Manual transactions at book-currency execution prices. Average-cost accounting.",
    ALERTS:
      "One-shot thresholds on new daily observations after the creation date.",
    HEALTH:
      "Retrieval attempts, source timestamps and ingestion worker heartbeat.",
    HELP: "Press / to focus the command line. Use ↑ and ↓ for command history.",
  }[page];
  let html =
    '<div class="heading"><div><h1>' +
    names[page] +
    "</h1><p>" +
    subtitle +
    "</p></div>" +
    (group
      ? controls(catalog().filter((r) => r.group === group))
      : badge("PRIVATE WORKSPACE")) +
    "</div>";
  let r = series;
  if (page === "MARKETS") {
    html +=
      strip() +
      '<div class="grid"><div>' +
      chartPanel(r) +
      watchPanel() +
      "</div><div>" +
      panel(
        "Policy wire",
        stories(news, 3),
        '<button data-page="NEWS">All ↗</button>',
      ) +
      provenance(r) +
      "</div></div>";
  }
  if (["FX", "ECON", "CRYPTO", "YIELD", "CMDTY", "FACTS"].includes(page)) {
    let extra = "";
    if (page === "YIELD" && r.last) {
      let prior = r.rows.at(-2)?.curve ?? {};
      extra =
        panel(
          "Term structure",
          table(
            ["Maturity", "Latest %", "Previous %", "Δ bp"],
            Object.entries(r.last.curve).map(([t, v]) => [
              esc(t),
              fmt(v),
              fmt(prior[t]),
              fmt(100 * (v - prior[t]), 1),
            ]),
          ),
          badge(r.last.date),
        ) +
        panel(
          "Compare yield curves",
          wrap(
            '<label>Compare latest with <select id="curveDate" aria-label="Historical curve date">' +
              r.rows
                .slice(0, -1)
                .reverse()
                .map((v) => "<option>" + esc(v.date) + "</option>")
                .join("") +
              '</select></label><canvas id="curve" class="plot" aria-label="Par yield across maturities"></canvas><div class="hint" id="curveNote"></div>',
          ),
        );
    }
    if (page === "FX")
      extra = panel(
        "Reference conversion",
        wrap(
          '<form id="convert"><div class="fields">' +
            formField("amount", "Amount in " + key.slice(0, 3), "number") +
            '</div><button>Convert</button></form><div id="result" class="result"></div>',
        ),
      );
    if (page === "CRYPTO")
      extra =
        panel(
          "Exchange trade tape",
          '<div id="trades">' + empty("Waiting for exchange trades") + "</div>",
          '<small id="stream">CONNECTING</small>',
        ) +
        panel(
          "Recent reported trades",
          '<div id="polled">' +
            empty("Requesting exchange snapshot") +
            "</div>",
          badge("REST · 20s poll"),
        );
    if (page === "FACTS") {
      extra = panel(
        "Filing evidence",
        table(
          ["Period end", "Period start", "Filed", "Reported USD", "Source"],
          r.rows
            .slice()
            .reverse()
            .map((v) => [
              esc(v.date),
              esc(v.start ?? "Instant"),
              esc(v.filed),
              fmt(v.value, 0),
              '<a rel="noreferrer" target="_blank" href="' +
                esc(v.link) +
                '">10-K filing ↗</a>',
            ]),
        ),
      );
      let rev = find("AAPL-REV")?.last,
        net = find("AAPL-NET")?.last;
      if (
        rev?.value > 0 &&
        net &&
        rev.date === net.date &&
        rev.start === net.start &&
        rev.accession === net.accession
      )
        extra += panel(
          "Calculated net profit margin",
          wrap(
            fields([
              ["Net income ÷ revenue", pct(net.value / rev.value)],
              ["Period end", rev.date],
              ["Shared filing", rev.accession],
            ]),
          ),
        );
    }
    if (r.indicators)
      extra += panel(
        "Technical readings",
        wrap(resultFields(r.indicators)),
        badge("TRAILING · " + (r.last?.date ?? "PENDING")),
      );
    html +=
      '<div class="grid"><div>' +
      chartPanel(r) +
      extra +
      panel(
        "Observation history",
        table(
          ["Period", "Value", "Unit"],
          r.rows
            .slice(-12)
            .reverse()
            .map((v) => [esc(v.date), fmt(v.value), esc(r.unit)]),
        ),
      ) +
      "</div><div>" +
      panel(
        "Workspace",
        wrap(
          '<button id="watch">' +
            (watch.includes(key)
              ? "Remove from watchlist"
              : "Add to watchlist") +
            "</button>",
        ),
      ) +
      provenance(r) +
      "</div></div>";
  }
  if (page === "EQUITY" && key === "AAPL")
    html += wrap(
      '<button data-key="AAPL-REV">Open reported accounts ↗</button>',
    );
  if (page === "EQUITY")
    html +=
      '<div class="grid"><div>' +
      panel(
        r.name,
        table(
          ["Filed", "Form", "Report date", "Original filing"],
          r.rows
            .slice()
            .reverse()
            .map((v) => [
              esc(v.date),
              esc(v.form),
              esc(v.report),
              '<a href="' +
                esc(v.link) +
                '" target="_blank" rel="noreferrer">' +
                esc(v.accession) +
                " ↗</a>",
            ]),
        ),
      ) +
      "</div><div>" +
      provenance(r) +
      "</div></div>";
  if (page === "NEWS")
    html +=
      panel(
        "Official announcements",
        wrap(
          '<label>Search release titles<input id="newsfilter" placeholder="e.g. interest rates"></label>',
        ) +
          '<div id="releases">' +
          stories(news, 80) +
          "</div>",
      ) + provenance(news);
  if (page === "SCREEN")
    html += panel(
      "Coverage universe",
      wrap(
        '<div class="optionsline"><label>Filter series<input id="filter" value="' +
          esc(filter) +
          '" placeholder="e.g. GBP, inflation, Treasury"></label><label>Sort by <select id="sortBy">' +
          ["id", "group", "source", "date"]
            .map(
              (v) =>
                "<option " +
                (v === sortBy ? "selected" : "") +
                ">" +
                v +
                "</option>",
            )
            .join("") +
          "</select></label></div>",
      ) + '<div id="matches"></div>',
      '<button id="screenexport">CSV ↓</button>',
    );
  if (page === "QUANT")
    html +=
      '<div class="grid"><div>' +
      chartPanel(r) +
      panel(
        "Moving-average backtest",
        wrap(
          '<form id="backtest"><div class="fields">' +
            formField("window", "Lookback (observations)", "number", 20) +
            formField("bps", "All-in cost per side (bp)", "number", 10) +
            '</div><button class="primary">Run backtest</button></form><div id="result" class="result"></div><p class="note">Prior close determines next-open exposure. Cash earns zero. Fees and slippage are combined in the per-side cost. Final liquidation included. Selected surviving instrument only.</p>',
        ),
      ) +
      "</div><div>" +
      provenance(r) +
      "</div></div>";
  if (page === "MODELS")
    html +=
      '<div class="tabs"><button data-model="options">Options</button><button data-model="dcf">DCF</button><button data-model="bond">Fixed-rate bond</button></div>' +
      modelForm(selectedModel);
  if (page === "ALERTS")
    html +=
      panel(
        "New daily threshold",
        wrap(
          '<form id="alertform"><div class="fields">' +
            sel(
              "instrument",
              "Instrument",
              catalog()
                .filter((r) =>
                  ["Digital assets", "Foreign exchange"].includes(r.group),
                )
                .map((r) => r.id),
            ) +
            sel("direction", "Condition", ["above", "below"]) +
            formField("threshold", "Threshold in quote currency", "number") +
            '</div><button class="primary">Save alert</button></form>',
        ),
      ) +
      panel(
        "Rules and triggers",
        desk.alerts.length
          ? table(
              [
                "Series",
                "Condition",
                "Threshold",
                "Observed",
                "Observation date",
                "Trigger (UTC)",
                "",
              ],
              desk.alerts.map((a) => [
                instrument(a.instrument),
                esc(a.direction),
                fmt(a.threshold),
                fmt(a.observed),
                esc(a.seen),
                a.triggered ? utc(a.triggered) : "Armed",
                '<button data-remove="' + a.id + '">Remove</button>',
              ]),
            )
          : empty("No alert rules saved."),
      );
  if (page === "RISK") {
    let books = [...new Set(book.entries.map((v) => v.book))],
      today = new Date().toISOString().slice(0, 10);
    html += books.length
      ? panel(
          "Record a valuation mark",
          wrap(
            '<form id="mark"><div class="fields">' +
              sel("book", "Portfolio", books) +
              formField("symbol", "Instrument identifier") +
              formField("day", "Mark date", "date", today) +
              formField("price", "Manual price in book currency", "number") +
              "</div><button>Save dated mark</button></form>",
          ),
        ) +
        panel(
          "As-of holdings valuation",
          wrap(
            '<form id="valuation"><div class="fields">' +
              sel("book", "Portfolio", books) +
              formField("day", "Valuation date", "date", today) +
              '</div><button class="primary">Value holdings</button></form><div class="result" id="result"></div><p class="note">Open holdings require a mark dated on the valuation day. Totals exclude cash. An incomplete set of marks leaves the total and weights unavailable.</p>',
          ),
        )
      : panel(
          "Portfolio exposure",
          empty("Record a transaction in the portfolio ledger to begin."),
        );
  }
  if (page === "AI")
    html += panel(
      "Search public evidence",
      wrap(
        '<form id="research"><div class="fields">' +
          formField("query", "Financial research question") +
          '</div><button class="primary">Retrieve evidence</button></form><p class="note">Requires a locally running Ollama model. Results reproduce sourced observations selected by the model. Evidence selection does not establish causation.</p><div class="result" id="result"></div>',
      ),
    );
  if (page === "CORR") {
    let ids = catalog()
      .filter((v) =>
        ["Digital assets", "Foreign exchange", "Commodities"].includes(v.group),
      )
      .map((v) => v.id);
    html += panel(
      "Paired return observations",
      wrap(
        '<form id="corr"><div class="fields">' +
          sel("left", "First instrument", ids) +
          sel("right", "Second instrument", [...ids.slice(1), ids[0]]) +
          '</div><button class="primary">Calculate correlation</button></form><div class="result" id="result"></div><p class="note">Choose instruments in the same asset class. Sample covariance is per matched interval. Missing periods are excluded from the pair.</p>',
      ),
    );
  }
  if (page === "PORT")
    html +=
      panel(
        "Record transaction",
        wrap(
          '<form id="entry"><div class="fields">' +
            formField("book", "Portfolio", "text", "Personal") +
            sel("currency", "Book currency", ["GBP", "USD", "EUR"]) +
            formField("symbol", "Instrument identifier") +
            formField(
              "day",
              "Trade date",
              "date",
              new Date().toISOString().slice(0, 10),
            ) +
            sel("side", "Side", ["buy", "sell"]) +
            formField("quantity", "Quantity", "number") +
            formField("price", "Unit price in book currency", "number") +
            formField("fee", "Total fee in book currency", "number", 0) +
            '</div><button class="primary">Record transaction</button></form>',
        ),
      ) +
      panel(
        "Position accounting",
        book.positions.length
          ? table(
              [
                "Book",
                "Symbol",
                "Currency",
                "Units",
                "Avg cost",
                "Cost basis",
                "Realised P&L",
              ],
              book.positions.map((p) => [
                esc(p.book),
                esc(p.symbol),
                esc(p.currency),
                fmt(+p.quantity, 8),
                p.average === null ? "—" : fmt(+p.average),
                fmt(+p.cost),
                fmt(+p.realised),
              ]),
            )
          : empty("No transactions recorded."),
      ) +
      panel(
        "Transaction journal",
        book.entries.length
          ? table(
              [
                "Date",
                "Book",
                "Symbol",
                "Side",
                "Quantity",
                "Price",
                "Fee",
                "Currency",
              ],
              book.entries
                .slice()
                .reverse()
                .map((p) =>
                  [
                    "day",
                    "book",
                    "symbol",
                    "side",
                    "quantity",
                    "price",
                    "fee",
                    "currency",
                  ].map((k) => esc(p[k])),
                ),
            )
          : empty("Journal is empty."),
        '<div class="tabs"><button id="ledgerimport">Import CSV</button><button id="ledgerexport">Export CSV</button><input hidden type="file" accept=".csv,text/csv" id="csvfile"></div>',
      );
  if (page === "HEALTH")
    html +=
      panel(
        "Ingestion worker",
        wrap(
          fields([
            ["Last heartbeat", utc(desk.worker)],
            [
              "Worker",
              Date.now() / 1000 - desk.worker < 30 ? "Running" : "Overdue",
            ],
            ["Storage", "SQLite · local private state"],
          ]),
        ),
      ) +
      panel(
        "Feed health",
        table(
          [
            "Series",
            "Source",
            "Feed status",
            "Observed",
            "Retrieved UTC",
            "Attempts",
            "Last error",
          ],
          catalog().map((r) => [
            instrument(r.id),
            esc(r.source),
            esc(r.status),
            esc(r.last?.date),
            utc(r.success),
            r.attempts,
            esc(r.error),
          ]),
        ),
      );
  if (page === "HELP")
    html += panel(
      "Available functions",
      table(
        ["Command", "Function"],
        Object.entries(menu)
          .map(([p, v]) => [
            '<button data-page="' + p + '">' + p + "</button>",
            esc(v[1]),
          ])
          .concat([
            ["GBPUSD FX", "Open the selected cross"],
            ["BTC MARKET", "Open Bitcoin candles and trade tape"],
            ["UK ECON", "Open UK inflation"],
            ["OPTIONS / DCF", "Open theoretical valuation model"],
            ["BACKTEST", "Run a cost-adjusted price strategy"],
            ["Instrument ID", "Open any identifier in the explorer"],
          ]),
      ),
    );
  $("view").innerHTML = html;
  layout();
  if (r) {
    draw(r);
    if ($("export")) $("export").onclick = () => exportRows(r.rows, r.id);
  }
  if (page === "CRYPTO") {
    pollTrades();
    live(key);
    relayTrades();
    if (tape.length)
      $("trades").innerHTML = table(["UTC", "Price · USDT", "Quantity"], tape);
  }
  if ($("newsfilter"))
    $("newsfilter").oninput = (e) => {
      $("releases").innerHTML = stories(
        {
          ...news,
          rows: news.rows.filter((v) =>
            v.title.toLowerCase().includes(e.target.value.toLowerCase()),
          ),
        },
        80,
      );
    };
  if ($("png"))
    $("png").onclick = () => {
      const a = document.createElement("a");
      a.href = $("plot").toDataURL("image/png");
      a.download = r.id + "-observations.png";
      a.click();
    };
  if ($("full"))
    $("full").onclick = async () => {
      try {
        if (document.fullscreenElement) await document.exitFullscreen();
        else await $("plot").closest("section").requestFullscreen();
      } catch (err) {
        error(err.message);
      }
    };
  if ($("watch"))
    $("watch").onclick = () => {
      watch = watch.includes(key)
        ? watch.filter((x) => x !== key)
        : [...watch, key];
      save("watch", watch);
      render();
    };
  if ($("curveDate")) {
    const compare = () => drawCurve(r, $("curveDate").value);
    $("curveDate").onchange = compare;
    compare();
  }
  if ($("pick")) $("pick").onchange = (e) => go(page, e.target.value);
  if ($("chartstyle"))
    $("chartstyle").onchange = (e) => {
      chartStyle = e.target.value;
      save("chart", chartStyle);
      draw(r);
    };
  if ($("filter")) {
    function matched() {
      return catalog()
        .filter((r) =>
          (r.id + " " + r.name + " " + r.source)
            .toLowerCase()
            .includes(filter.toLowerCase()),
        )
        .sort((a, b) =>
          String(
            sortBy === "date" ? (b.last?.date ?? "") : a[sortBy],
          ).localeCompare(
            String(sortBy === "date" ? (a.last?.date ?? "") : b[sortBy]),
          ),
        );
    }
    const update = () => {
      $("matches").innerHTML = seriesTable(matched());
    };
    update();
    $("filter").oninput = (e) => {
      filter = e.target.value;
      save("screenFilter", filter);
      update();
    };
    $("sortBy").onchange = (e) => {
      sortBy = e.target.value;
      save("screenSort", sortBy);
      update();
    };
    $("screenexport").onclick = () =>
      exportRows(
        matched().map((v) => ({
          id: v.id,
          provider: v.source,
          unit: v.unit,
          date: v.last?.date,
          value: v.last?.value,
          status: v.status,
        })),
        "aster-universe",
      );
  }
  if ($("ledgerimport")) {
    $("ledgerimport").onclick = () => $("csvfile").click();
    $("csvfile").onchange = async (e) => {
      try {
        let file = e.target.files[0];
        if (!file) return;
        if (file.size > 230000) throw Error("CSV exceeds import size limit");
        await post("/api/ledger/import", { csv: await file.text() });
        await render();
      } catch (err) {
        error(err.message);
      }
    };
  }
  if ($("ledgerexport"))
    $("ledgerexport").onclick = () => exportRows(book.entries, "aster-ledger");
}
async function refresh(redraw = true) {
  desk = await getData("/api/desk");
  $("connection").textContent =
    "LOCAL · " +
    catalog().filter((v) => v.status === "retrieved").length +
    "/" +
    catalog().length +
    " SERIES RETRIEVED";
  $("suggest").innerHTML = [
    ...Object.keys(menu),
    ...catalog().map((r) => r.id),
    "BTC MARKET",
    "UK ECON",
    "DCF",
    "OPTIONS",
    "BACKTEST",
  ]
    .map((v) => '<option value="' + v + '"></option>')
    .join("");
  const latest = series && find(series.id);
  const updated =
    latest &&
    (series.success !== latest.success || series.status !== latest.status);
  const editing = document.querySelector(
    "#view input:focus, #view select:focus",
  );
  if (redraw || (updated && !editing && !document.fullscreenElement))
    await render();
}
document.addEventListener("click", async (e) => {
  let b = e.target.closest("button");
  if (!b) return;
  try {
    if (b.dataset.page) go(b.dataset.page);
    else if (b.dataset.key) openSeries(b.dataset.key);
    else if (b.dataset.range) {
      range = +b.dataset.range;
      save("range", range);
      render();
    } else if (b.dataset.model) {
      selectedModel = b.dataset.model;
      render();
    } else if (b.dataset.remove) {
      await post("/api/alerts/remove", { id: b.dataset.remove });
      await refresh();
    }
  } catch (err) {
    error(err.message);
  }
});
document.addEventListener("submit", async (e) => {
  e.preventDefault();
  let form = e.target,
    btn = form.querySelector("button");
  if (btn) btn.disabled = true;
  error("");
  try {
    if (form.id === "commands") return command($("cmd").value);
    let v = values(form),
      out = $("result");
    if (form.id === "convert") {
      if (!series?.last) throw Error("Reference observation unavailable");
      out.textContent =
        fmt(+v.amount * series.last.value) +
        " " +
        series.unit +
        " · " +
        series.last.date;
    }
    if (form.id === "model")
      out.innerHTML = resultFields(
        await post("/api/model/" + selectedModel, v),
      );
    if (form.id === "mark") {
      await post("/api/ledger/mark", v);
      out.textContent = "Manual mark saved for " + v.symbol + " · " + v.day;
    }
    if (form.id === "valuation") {
      let v1 = await post("/api/ledger/valuation", v);
      out.innerHTML =
        table(
          [
            "Symbol",
            "Currency",
            "Units",
            "Manual mark",
            "Value",
            "Unrealised P&L",
            "Weight",
          ],
          v1.positions.map((p) => [
            esc(p.symbol),
            esc(p.currency),
            esc(p.quantity),
            esc(p.mark),
            esc(p.value),
            esc(p.unrealised),
            pct(p.weight),
          ]),
        ) +
        wrap(
          fields([
            ["Total holdings value", v1.total ?? "Incomplete marks"],
            ["As of", v1.day],
          ]),
        );
    }
    if (form.id === "corr")
      out.innerHTML = resultFields(await post("/api/correlation", v));
    if (form.id === "research") {
      let reply = await post("/api/research", v);
      out.innerHTML = reply.items.length
        ? table(
            ["Series", "Observation", "Period", "Source"],
            reply.items.map((r) => [
              instrument(r.id),
              esc(r.title ?? fmt(r.value) + " " + r.unit),
              esc(r.date),
              '<a target="_blank" rel="noreferrer" href="' +
                esc(r.url) +
                '">' +
                esc(r.source) +
                " ↗</a>",
            ]),
          )
        : empty("No matching evidence selected.");
    }
    if (form.id === "backtest") {
      let q = await post("/api/backtest", { ...v, instrument: key });
      out.innerHTML = fields(
        Object.entries(q).map(([k, x]) => [
          k.replaceAll("_", " "),
          k === "one_way_trades" ? x : pct(x),
        ]),
      );
    }
    if (form.id === "entry") {
      form.dataset.request ??= crypto.randomUUID();
      await post("/api/ledger", { ...v, id: form.dataset.request });
      await render();
    }
    if (form.id === "alertform") {
      await post("/api/alerts", v);
      await refresh();
    }
  } catch (err) {
    error(err.message);
  } finally {
    if (btn) btn.disabled = false;
  }
});
document.addEventListener("keydown", (e) => {
  if (
    e.key === "/" &&
    !["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement.tagName)
  ) {
    e.preventDefault();
    $("cmd").focus();
  }
  if (
    e.target === $("cmd") &&
    ["ArrowUp", "ArrowDown"].includes(e.key) &&
    history.length
  ) {
    e.preventDefault();
    historyPos = Math.max(
      0,
      Math.min(history.length, historyPos + (e.key === "ArrowUp" ? -1 : 1)),
    );
    $("cmd").value = history[historyPos] ?? "";
  }
});
window.addEventListener("resize", () => {
  if (series) draw(series);
});
setInterval(() => {
  $("clock").textContent =
    new Date().toLocaleTimeString("en-GB", { timeZone: "Europe/London" }) +
    " LDN";
  if ($("stream"))
    $("stream").textContent =
      lastTrade &&
      Date.now() - lastTrade < 30000 &&
      (streamVia === "RELAY"
        ? relayState === "connected"
        : socket?.readyState === 1)
        ? "LIVE " +
          streamVia +
          " · " +
          new Date(lastTrade).toISOString().slice(11, 19) +
          " UTC"
        : lastTrade
          ? "STALE · " +
            new Date(lastTrade).toISOString().slice(11, 19) +
            " UTC"
          : socket?.readyState === 1
            ? "CONNECTED · AWAITING TRADE"
            : "DISCONNECTED / CONNECTING";
}, 1000);
setInterval(
  () =>
    refresh(
      (["MARKETS", "HEALTH", "NEWS"].includes(page) &&
        !document.fullscreenElement &&
        !document.querySelector("#view input:focus") &&
        !$("newsfilter")?.value) ||
        Boolean(
          series && !series.count && !document.querySelector("form :focus"),
        ),
    ).catch((e) => {
      error(e.message);
      $("connection").textContent = "LOCAL SERVER DISCONNECTED";
    }),
  15000,
);
refresh().catch((e) => error(e.message));

async function pollTrades() {
  if (page !== "CRYPTO" || !$("polled")) return;
  const id = key,
    target = $("polled");
  try {
    const v = await getData("/api/tape/" + id);
    if (target !== $("polled") || id !== key) return;
    let age = v.rows.length ? (Date.now() - v.rows[0].ms) / 1000 : null;
    target.innerHTML =
      (v.rows.length
        ? table(
            ["Exchange UTC", "Price · USDT", "Base qty"],
            v.rows
              .slice(0, 6)
              .map((t) => [
                esc(
                  new Date(t.ms).toISOString().replace("T", " ").slice(0, 19),
                ),
                fmt(t.price),
                fmt(t.quantity, 6),
              ]),
          )
        : empty(v.error ?? "Unavailable")) +
      '<div class="hint">' +
      esc(
        v.venue +
          " · " +
          id +
          " · " +
          v.status +
          " · retrieved " +
          utc(v.success) +
          (age !== null
            ? " · " +
              (age > 60 ? "STALE · " : "") +
              Math.floor(age) +
              "s since trade"
            : ""),
      ) +
      "</div>";
  } catch (e) {
    target.textContent = e.message;
  }
}
setInterval(pollTrades, 20000);

function drawCurve(r, date) {
  const canvas = $("curve"),
    ctx = canvas.getContext("2d"),
    latest = r.last,
    prior = r.rows.find((v) => v.date === date);
  if (!prior) return;
  const maturities = [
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
  ];
  const w = canvas.clientWidth,
    h = canvas.clientHeight,
    dpr = window.devicePixelRatio || 1;
  canvas.width = w * dpr;
  canvas.height = h * dpr;
  ctx.scale(dpr, dpr);
  ctx.font = "10px monospace";
  const vals = [...Object.values(prior.curve), ...Object.values(latest.curve)],
    lo = Math.min(...vals) - 0.05,
    hi = Math.max(...vals) + 0.05;
  const x = (i) => 32 + ((w - 64) * i) / (maturities.length - 1),
    y = (v) => h - 35 - ((h - 62) * (v - lo)) / (hi - lo);
  for (let i = 0; i < 4; i++) {
    let v = lo + ((hi - lo) * i) / 3;
    ctx.strokeStyle = "#303830";
    ctx.beginPath();
    ctx.moveTo(30, y(v));
    ctx.lineTo(w - 16, y(v));
    ctx.stroke();
    ctx.fillStyle = "#a1ada5";
    ctx.fillText(fmt(v, 2), 0, y(v) + 3);
  }
  maturities.forEach((t, i) => {
    if (w > 500 || i % 2 === 0)
      ctx.fillText(
        t.replace("MONTH", "m").replace("YEAR", "y"),
        x(i) - 5,
        h - 11,
      );
  });
  for (let [curve, colour] of [
    [prior.curve, "#94b9dd"],
    [latest.curve, "#c4f58a"],
  ]) {
    ctx.strokeStyle = colour;
    ctx.lineWidth = 2;
    ctx.beginPath();
    let start = true;
    maturities.forEach((t, i) => {
      if (curve[t] == null) {
        start = true;
        return;
      }
      if (start) ctx.moveTo(x(i), y(curve[t]));
      else ctx.lineTo(x(i), y(curve[t]));
      start = false;
    });
    ctx.stroke();
  }
  $("curveNote").textContent =
    "Green " +
    latest.date +
    " · Blue " +
    prior.date +
    " · Par yield (%) · Maturities equally spaced";
}

let resizeObserver;
function layout() {
  resizeObserver?.disconnect();
  const chart = document.querySelector(".resizeplot");
  if (chart) {
    const height = saved("chartHeight", 250);
    chart.style.height = height + "px";
    resizeObserver = new ResizeObserver(() => {
      if (series && $("plot")) {
        draw(series);
        if (!document.fullscreenElement)
          save("chartHeight", Math.round(chart.getBoundingClientRect().height));
      }
    });
    resizeObserver.observe(chart);
  }
  const grid = document.querySelector(".grid");
  if (!grid) return;
  const columns = [...grid.children],
    panels = [...grid.querySelectorAll("section.panel")];
  const label = (p) => p.querySelector("h2").textContent;
  const prefs = saved("layout." + page, []);
  prefs.forEach((titles, i) =>
    titles.forEach((title) => {
      let panel = panels.find((p) => label(p) === title);
      if (panel && columns[i]) columns[i].append(panel);
    }),
  );
  let dragged;
  panels.forEach((p) => {
    const head = p.querySelector(".panelhead");
    head.draggable = true;
    head.title = "Drag to arrange workspace panels";
    head.ondragstart = (e) => {
      if (e.target !== head) return;
      dragged = p;
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", label(p));
    };
    p.ondragover = (e) => {
      if (dragged) e.preventDefault();
    };
    p.ondrop = (e) => {
      e.preventDefault();
      if (dragged && dragged !== p) {
        p.before(dragged);
        save(
          "layout." + page,
          columns.map((c) =>
            [...c.querySelectorAll("section.panel")].map(label),
          ),
        );
        if (series) draw(series);
      }
      dragged = null;
    };
    head.ondragend = () => {
      dragged = null;
    };
  });
}

async function relayTrades() {
  if (page !== "CRYPTO" || !$("trades")) return;
  const id = key;
  try {
    const v = await getData("/api/stream/" + id);
    if (id !== key || page !== "CRYPTO") return;
    relayState = v.status;
    if (!v.rows.length || v.rows[0].ms <= lastTrade) return;
    lastTrade = v.rows[0].ms;
    streamVia = "RELAY";
    tape = v.rows
      .slice(0, 6)
      .map((t) => [
        new Date(t.ms).toISOString().slice(11, 23),
        fmt(t.price),
        fmt(t.quantity, 6),
      ]);
    $("trades").innerHTML = table(["UTC", "Price · USDT", "Quantity"], tape);
  } catch {
    relayState = "unavailable";
  }
}
setInterval(relayTrades, 2000);
