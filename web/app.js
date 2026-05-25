const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const number = new Intl.NumberFormat("en-US");

async function boot() {
  bindActions();
  const result = await fetch("results/latest_result.json", { cache: "no-store" }).then((res) => res.json());
  window.latestResult = result;
  renderHeader(result);
  renderMetrics(result.summary);
  renderStrategyNotes(result.strategy_notes);
  renderScreener(result.screener);
  renderCurve(result.equity_curve);
  renderPrices(result.latest_prices);
  renderTrades(result.trades);
  renderSignals(result.signals);
}

function bindActions() {
  const actions = [
    ["runSample", "sample", "正在运行本地样本测试..."],
    ["runYahoo", "yfinance", "正在下载真实行情并回测..."],
    ["runScreen", "screen", "正在运行选股扫描..."],
  ];

  actions.forEach(([id, mode, text]) => {
    const button = document.getElementById(id);
    if (!button || button.dataset.bound) return;
    button.dataset.bound = "1";
    button.addEventListener("click", () => runServerBacktest(mode, text));
  });
}

async function runServerBacktest(mode, runningText) {
  const status = document.getElementById("runStatus");
  const buttons = document.querySelectorAll(".action");
  status.textContent = runningText;
  status.className = "run-status running";
  buttons.forEach((button) => { button.disabled = true; });

  try {
    const response = await fetch("/api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        mode,
        cash: Number(document.getElementById("cashInput").value || 10000),
        commission: Number(document.getElementById("commissionInput").value || 2.5),
        start: document.getElementById("startInput").value || "2023-05-01",
        end: document.getElementById("endInput").value || "2026-05-01",
        top: 8,
      }),
    });
    const contentType = response.headers.get("content-type") || "";
    if (!contentType.includes("application/json")) {
      throw new Error("当前页面不是通过 8766 本地策略服务打开的，请使用 http://127.0.0.1:8766/web/index.html");
    }
    const payload = await response.json();
    if (!payload.ok) throw new Error(payload.error || "运行失败");

    const result = await fetch("results/latest_result.json", { cache: "no-store" }).then((res) => res.json());
    window.latestResult = result;
    renderHeader(result);
    renderMetrics(result.summary);
    renderStrategyNotes(result.strategy_notes);
    renderScreener(result.screener);
    renderCurve(result.equity_curve);
    renderPrices(result.latest_prices);
    renderTrades(result.trades);
    renderSignals(result.signals);
    status.textContent = `完成：收益率 ${result.summary.total_return_pct.toFixed(2)}%，期末 ${money.format(result.summary.final_value)}`;
    status.className = "run-status ok";
  } catch (error) {
    status.textContent = `失败：${error.message}。请确认使用 python local_dashboard.py 打开页面。`;
    status.className = "run-status error";
  } finally {
    buttons.forEach((button) => { button.disabled = false; });
  }
}

function renderHeader(result) {
  document.getElementById("dataSource").textContent = `数据源: ${result.data_source}`;
  document.getElementById("generatedAt").textContent = result.generated_at;
}

function renderMetrics(summary) {
  const items = [
    ["期初资金", money.format(summary.initial_cash)],
    ["期末权益", money.format(summary.final_value), summary.final_value >= summary.initial_cash],
    ["净利润", money.format(summary.net_profit), summary.net_profit >= 0],
    ["收益率", `${summary.total_return_pct.toFixed(2)}%`, summary.total_return_pct >= 0],
    ["最大回撤", `${summary.max_drawdown_pct.toFixed(2)}%`, false],
    ["胜率", `${summary.win_rate_pct.toFixed(2)}%`],
  ];

  document.getElementById("metrics").innerHTML = items.map(([label, value, positive]) => {
    const tone = positive === undefined ? "" : positive ? "up" : "down";
    return `<div class="metric"><span>${label}</span><strong class="${tone}">${value}</strong></div>`;
  }).join("");
}

function renderStrategyNotes(notes) {
  if (!notes) return;
  document.getElementById("screenerExplain").innerHTML = [
    ...notes.screener_steps,
    "评分公式: 趋势 + 动量 + RSI + 风险 + 流动性 + 板块强度。",
  ].map((text) => `<div class="explain-item">${text}</div>`).join("");

  document.getElementById("tradeExplain").innerHTML = notes.trade_rules
    .map((text) => `<div class="explain-item">${text}</div>`)
    .join("");
}

function renderScreener(screener) {
  if (!screener) return;
  document.getElementById("selectedTickers").textContent = `入选: ${screener.selected_tickers.join(", ")}`;
  document.getElementById("sectorList").innerHTML = screener.sector_rank.map((item, index) => `
    <div class="sector-item">
      <div>
        <div class="ticker">${index + 1}. ${item.sector}</div>
        <div class="muted">代理ETF ${item.proxy} · 近3个月 ${item.return_3m_pct.toFixed(2)}% · 近6个月 ${item.return_6m_pct.toFixed(2)}%</div>
      </div>
      <div>
        <strong class="${item.trend === "BULL" ? "up" : "down"}">${item.score.toFixed(2)}</strong>
        <span class="badge">${item.trend}</span>
      </div>
    </div>
  `).join("");

  document.getElementById("candidateRows").innerHTML = screener.candidates.slice(0, 15).map((item) => `
    <tr>
      <td>${item.ticker}</td>
      <td>${item.sector}</td>
      <td><strong>${item.score.toFixed(2)}</strong></td>
      <td><span class="badge ${item.label === "CANDIDATE" ? "buy" : ""}">${item.label}</span></td>
      <td class="reason">${item.reason}</td>
      <td>${money.format(item.close)}</td>
      <td>${item.rsi.toFixed(2)}</td>
      <td class="${item.return_3m_pct >= 0 ? "up" : "down"}">${item.return_3m_pct.toFixed(2)}%</td>
      <td>${item.score_details.trend.toFixed(2)}</td>
      <td>${item.score_details.momentum.toFixed(2)}</td>
      <td>${item.score_details.risk.toFixed(2)}</td>
      <td class="${item.drawdown_6m_pct >= -8 ? "up" : "down"}">${item.drawdown_6m_pct.toFixed(2)}%</td>
    </tr>
  `).join("");
}

function renderCurve(curve) {
  if (!curve.length) return;
  document.getElementById("curveRange").textContent = `${curve[0].date} 至 ${curve[curve.length - 1].date}`;

  const canvas = document.getElementById("equityChart");
  const ctx = canvas.getContext("2d");
  const width = canvas.width;
  const height = canvas.height;
  const pad = 34;
  const values = curve.map((d) => d.value);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;

  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = "#1d252d";
  ctx.fillRect(0, 0, width, height);

  ctx.strokeStyle = "#2b3540";
  ctx.lineWidth = 1;
  for (let i = 0; i < 5; i += 1) {
    const y = pad + ((height - pad * 2) / 4) * i;
    ctx.beginPath();
    ctx.moveTo(pad, y);
    ctx.lineTo(width - pad, y);
    ctx.stroke();
  }

  ctx.strokeStyle = values[values.length - 1] >= values[0] ? "#2fd37f" : "#ff5f6d";
  ctx.lineWidth = 3;
  ctx.beginPath();
  curve.forEach((point, index) => {
    const x = pad + (index / Math.max(curve.length - 1, 1)) * (width - pad * 2);
    const y = height - pad - ((point.value - min) / span) * (height - pad * 2);
    if (index === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.stroke();

  ctx.fillStyle = "#8fa0ad";
  ctx.font = "18px Arial";
  ctx.fillText(money.format(max), pad, 24);
  ctx.fillText(money.format(min), pad, height - 10);
}

function renderPrices(prices) {
  document.getElementById("priceList").innerHTML = prices.map((item) => `
    <div class="price-item">
      <div>
        <div class="ticker">${item.ticker}</div>
        <div class="muted">${item.sector} · RSI ${item.rsi.toFixed(2)} · ${item.date}</div>
      </div>
      <div>
        <div>${money.format(item.close)}</div>
        <span class="badge">${item.market_bull ? "Risk On" : "Risk Off"}</span>
      </div>
    </div>
  `).join("");
}

function renderTrades(trades) {
  document.getElementById("tradeCount").textContent = `${trades.length} 笔`;
  document.getElementById("tradeRows").innerHTML = trades.slice().reverse().map((trade) => `
    <tr>
      <td>${trade.date}</td>
      <td>${trade.ticker}</td>
      <td class="${trade.side === "BUY" ? "up" : "down"}">${trade.side}</td>
      <td>${number.format(Math.abs(trade.size))}</td>
      <td>${money.format(trade.price)}</td>
      <td>${money.format(Math.abs(trade.value))}</td>
      <td>${money.format(trade.commission)}</td>
    </tr>
  `).join("");
}

function renderSignals(signals) {
  const recent = signals.slice(-12).reverse();
  document.getElementById("signalList").innerHTML = recent.map((signal) => `
    <div class="signal-item">
      <div>
        <div class="ticker">${signal.ticker}</div>
        <div class="muted">${signal.date} · ${signal.reason}</div>
      </div>
      <span class="badge ${signal.signal === "BUY" ? "buy" : "sell"}">${signal.signal}</span>
    </div>
  `).join("");
}

boot().catch((error) => {
  document.body.innerHTML = `<main class="app"><h1>看板数据未生成</h1><p class="muted">${error.message}</p></main>`;
});
