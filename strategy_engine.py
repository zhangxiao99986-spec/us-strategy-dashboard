import json
import math
import random
import shutil
from datetime import datetime
from pathlib import Path

import backtrader as bt
import pandas as pd
import yfinance as yf


DEFAULT_TICKERS = ["AMZN", "MSFT", "NVDA", "DRAM", "AMD", "MU", "JPM", "MS", "ING", "TSLA", "LNG"]
ATTACK_TICKERS = DEFAULT_TICKERS
DEFAULT_UNIVERSE = [
    "AAPL", "MSFT", "NVDA", "AMD", "AMZN", "GOOGL", "META", "ORCL", "AVGO",
    "JPM", "BAC", "MS", "V", "MA",
    "TSLA", "NFLX", "COST", "HD", "MCD",
    "LLY", "UNH", "JNJ", "ABBV",
    "XOM", "CVX", "CAT", "GE", "RTX",
]
MARKET_TICKER = "SPY"
BENCHMARK_TICKERS = ["SPY", "QQQ", "DIA"]

SECTOR_TO_ETF = {
    "TECH": "XLK",
    "FIN": "XLF",
    "BETA": "QQQ",
    "CONSUMER": "XLY",
    "HEALTH": "XLV",
    "ENERGY": "XLE",
    "INDUSTRIAL": "XLI",
    "ETF": "SPY",
}

SECTOR_CONFIG = {
    "TECH": {"fast": 12, "slow": 26, "rsi_limit": 75, "trail_stop": 0.16, "alloc": 0.30},
    "FIN": {"fast": 5, "slow": 20, "rsi_limit": 65, "trail_stop": 0.06, "alloc": 0.15},
    "RENEW": {"fast": 10, "slow": 30, "rsi_limit": 70, "trail_stop": 0.11, "alloc": 0.20},
    "BETA": {"fast": 10, "slow": 30, "rsi_limit": 70, "trail_stop": 0.11, "alloc": 0.20},
    "CONSUMER": {"fast": 15, "slow": 35, "rsi_limit": 70, "trail_stop": 0.10, "alloc": 0.12},
    "HEALTH": {"fast": 15, "slow": 40, "rsi_limit": 68, "trail_stop": 0.09, "alloc": 0.12},
    "ENERGY": {"fast": 10, "slow": 30, "rsi_limit": 72, "trail_stop": 0.11, "alloc": 0.10},
    "INDUSTRIAL": {"fast": 12, "slow": 32, "rsi_limit": 70, "trail_stop": 0.10, "alloc": 0.10},
    "ETF": {"fast": 20, "slow": 60, "rsi_limit": 72, "trail_stop": 0.10, "alloc": 0.12},
}

STOCK_TO_SECTOR = {
    "AMZN": "TECH",
    "MSFT": "TECH",
    "NVDA": "TECH",
    "DRAM": "TECH",
    "AMD": "TECH",
    "MU": "TECH",
    "AAPL": "TECH",
    "GOOGL": "TECH",
    "META": "TECH",
    "ORCL": "TECH",
    "AVGO": "TECH",
    "JPM": "FIN",
    "MS": "FIN",
    "ING": "FIN",
    "BAC": "FIN",
    "V": "FIN",
    "MA": "FIN",
    "TSLA": "RENEW",
    "LNG": "RENEW",
    "NFLX": "BETA",
    "COST": "CONSUMER",
    "HD": "CONSUMER",
    "MCD": "CONSUMER",
    "LLY": "HEALTH",
    "UNH": "HEALTH",
    "JNJ": "HEALTH",
    "ABBV": "HEALTH",
    "XOM": "ENERGY",
    "CVX": "ENERGY",
    "CAT": "INDUSTRIAL",
    "GE": "INDUSTRIAL",
    "RTX": "INDUSTRIAL",
    "SPY": "ETF",
    "QQQ": "ETF",
    "DIA": "ETF",
    "XLK": "ETF",
    "XLF": "ETF",
    "XLY": "ETF",
    "XLV": "ETF",
    "XLE": "ETF",
    "XLI": "ETF",
}


class StrategyData(bt.feeds.PandasData):
    lines = ("sma_fast", "sma_slow", "sma_macro", "rsi", "market_bull")
    params = (
        ("datetime", None),
        ("open", "open"),
        ("high", "high"),
        ("low", "low"),
        ("close", "close"),
        ("volume", "volume"),
        ("openinterest", -1),
        ("sma_fast", "sma_fast"),
        ("sma_slow", "sma_slow"),
        ("sma_macro", "sma_macro"),
        ("rsi", "rsi"),
        ("market_bull", "market_bull"),
    )


class FixedDollarCommission(bt.CommInfoBase):
    params = (("commission", 2.5), ("stocklike", True), ("commtype", bt.CommInfoBase.COMM_FIXED))

    def _getcommission(self, size, price, pseudoexec):
        if size == 0:
            return 0.0
        return float(self.p.commission)


class ExtremeAttackStrategy(bt.Strategy):
    params = (("sector_config", SECTOR_CONFIG), ("stock_to_sector", STOCK_TO_SECTOR))

    def __init__(self):
        self.peak_prices = {}
        self.order_refs = {}
        self.trade_log = []
        self.equity_curve = []
        self.signal_log = []

    def next(self):
        current_date = self.datetime.date(0).isoformat()
        self.equity_curve.append(
            {
                "date": current_date,
                "value": round(float(self.broker.getvalue()), 2),
                "cash": round(float(self.broker.getcash()), 2),
            }
        )

        for data in self.datas:
            ticker = data._name
            if ticker == MARKET_TICKER:
                continue

            if ticker in self.order_refs:
                continue

            position = self.getposition(data)
            sector = self.p.stock_to_sector.get(ticker, "BETA")
            cfg = self.p.sector_config[sector]
            price = float(data.close[0])
            if math.isnan(price) or price <= 0:
                continue

            fast_now = float(data.sma_fast[0])
            fast_prev = float(data.sma_fast[-1])
            slow_now = float(data.sma_slow[0])
            slow_prev = float(data.sma_slow[-1])
            macro = float(data.sma_macro[0])
            rsi = float(data.rsi[0])

            gold_cross = fast_prev <= slow_prev and fast_now > slow_now
            death_cross = fast_prev >= slow_prev and fast_now < slow_now

            if position.size:
                self.peak_prices[ticker] = max(self.peak_prices.get(ticker, price), price)
                peak_price = self.peak_prices[ticker]
                drop_from_peak = (peak_price - price) / peak_price if peak_price else 0

                if drop_from_peak >= cfg["trail_stop"]:
                    self._close_position(data, "TRAILING_STOP")
                elif death_cross:
                    self._close_position(data, "DEATH_CROSS")
            elif gold_cross and price > macro and rsi < cfg["rsi_limit"]:
                target_value = self.broker.getvalue() * cfg["alloc"]
                size = int(target_value / price)
                if size > 0 and self.broker.getcash() >= size * price:
                    order = self.buy(data=data, size=size)
                    self.order_refs[ticker] = order.ref
                    self.peak_prices[ticker] = price
                    self.signal_log.append(
                        {
                            "date": current_date,
                            "ticker": ticker,
                            "signal": "BUY",
                            "reason": "GOLD_CROSS_MA100_RSI_OK",
                            "price": round(price, 2),
                            "size": size,
                        }
                    )

    def _close_position(self, data, reason):
        ticker = data._name
        order = self.close(data=data)
        self.order_refs[ticker] = order.ref
        self.signal_log.append(
            {
                "date": self.datetime.date(0).isoformat(),
                "ticker": ticker,
                "signal": "SELL",
                "reason": reason,
                "price": round(float(data.close[0]), 2),
                "size": abs(self.getposition(data).size),
            }
        )
        self.peak_prices.pop(ticker, None)

    def notify_order(self, order):
        ticker = order.data._name
        if order.status in [order.Completed]:
            side = "BUY" if order.isbuy() else "SELL"
            self.trade_log.append(
                {
                    "date": self.datetime.date(0).isoformat(),
                    "ticker": ticker,
                    "side": side,
                    "size": int(order.executed.size),
                    "price": round(float(order.executed.price), 2),
                    "value": round(float(order.executed.value), 2),
                    "commission": round(float(order.executed.comm), 2),
                }
            )
            self.order_refs.pop(ticker, None)
        elif order.status in [order.Canceled, order.Margin, order.Rejected]:
            self.order_refs.pop(ticker, None)


def run_backtest(tickers, start, end, cash, commission, source, output_path, use_screener=False, top_n=8):
    requested = list(dict.fromkeys(tickers))
    universe = [t for t in requested if t != MARKET_TICKER]
    load_tickers = sorted(set(universe) | ({MARKET_TICKER} if use_screener else set()))
    if use_screener:
        load_tickers = sorted(set(load_tickers) | set(BENCHMARK_TICKERS) | set(SECTOR_TO_ETF.values()))
    frames, data_source = load_price_data(load_tickers, start, end, source)
    prepared_all = prepare_frames(frames)

    screener = screen_stocks(prepared_all, universe, top_n=top_n) if use_screener else attack_universe_manifest(prepared_all, universe)
    if use_screener:
        selected = screener["selected_tickers"]
    else:
        selected = [ticker for ticker in requested if ticker != MARKET_TICKER and ticker in prepared_all]

    if not selected:
        selected = [ticker for ticker in requested if ticker != MARKET_TICKER and ticker in prepared_all]

    prepared = {
        ticker: prepared_all[ticker]
        for ticker in sorted(set(selected) | {MARKET_TICKER})
        if ticker in prepared_all
    }

    cerebro = bt.Cerebro()
    cerebro.broker.setcash(cash)
    cerebro.broker.addcommissioninfo(FixedDollarCommission(commission=commission))

    for ticker, frame in prepared.items():
        cerebro.adddata(StrategyData(dataname=frame), name=ticker)

    cerebro.addstrategy(ExtremeAttackStrategy)
    cerebro.addanalyzer(bt.analyzers.DrawDown, _name="drawdown")
    cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name="trades")

    strategies = cerebro.run(runonce=False)
    strategy = strategies[0]
    final_value = float(cerebro.broker.getvalue())
    drawdown = strategy.analyzers.drawdown.get_analysis()
    trade_analysis = strategy.analyzers.trades.get_analysis()

    closed_trades = int(_nested_get(trade_analysis, ["total", "closed"], 0))
    won_trades = int(_nested_get(trade_analysis, ["won", "total"], 0))
    win_rate = (won_trades / closed_trades * 100) if closed_trades else 0.0

    result = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "data_source": data_source,
        "tickers": [ticker for ticker in prepared.keys() if ticker != MARKET_TICKER],
        "strategy_name": "10,000 USD Extreme Attack Momentum Strategy",
        "strategy_notes": build_strategy_notes(use_screener, top_n),
        "screener": screener,
        "summary": {
            "initial_cash": round(cash, 2),
            "final_value": round(final_value, 2),
            "net_profit": round(final_value - cash, 2),
            "total_return_pct": round((final_value / cash - 1) * 100, 2),
            "max_drawdown_pct": round(float(drawdown.max.drawdown), 2),
            "closed_trades": closed_trades,
            "won_trades": won_trades,
            "win_rate_pct": round(win_rate, 2),
            "commission_rate": commission,
            "commission_model": "fixed_usd_per_order",
        },
        "sector_config": SECTOR_CONFIG,
        "trades": strategy.trade_log,
        "signals": strategy.signal_log[-80:],
        "equity_curve": strategy.equity_curve,
        "latest_prices": latest_prices(prepared),
    }

    write_result(result, output_path)
    return result


def load_price_data(tickers, start, end, source):
    sample_path = Path("data") / "sample_prices.csv"
    if source == "yfinance":
        try:
            frames = download_yfinance(tickers, start, end)
            if frames:
                return frames, "yfinance"
        except Exception as exc:
            print(f"Yahoo Finance unavailable, using sample data instead: {exc}")

    if not sample_path.exists() or sample_prices_missing(sample_path, tickers):
        create_sample_prices(sample_path, tickers, start, end)
    return load_sample_prices(sample_path, tickers), "sample"


def download_yfinance(tickers, start, end):
    frames = {}
    wanted = sorted(set(tickers))
    for ticker in wanted:
        df = yf.download(ticker, start=start, end=end, progress=False, auto_adjust=False)
        if df.empty:
            continue
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.droplevel(1)
        df = df.rename(columns=str.lower)
        df.index = pd.to_datetime(df.index).tz_localize(None)
        frames[ticker] = df[["open", "high", "low", "close", "volume"]].copy()
    return frames


def load_sample_prices(path, tickers):
    raw = pd.read_csv(path, parse_dates=["date"])
    frames = {}
    wanted = sorted(set(tickers))
    for ticker in wanted:
        df = raw[raw["ticker"] == ticker].copy()
        if df.empty:
            continue
        df = df.set_index("date").sort_index()
        frames[ticker] = df[["open", "high", "low", "close", "volume"]]
    return frames


def sample_prices_missing(path, tickers):
    try:
        raw = pd.read_csv(path, usecols=["ticker"])
    except Exception:
        return True
    available = set(raw["ticker"].dropna().unique())
    return bool(set(tickers) - available)


def create_sample_prices(path, tickers, start, end):
    path.parent.mkdir(parents=True, exist_ok=True)
    dates = pd.bdate_range(start=start, end=end)
    rows = []
    seeds = {
        "AAPL": (180, 0.00035, 0.018),
        "MSFT": (310, 0.00045, 0.017),
        "NVDA": (420, 0.00125, 0.035),
        "DRAM": (8, 0.0008, 0.032),
        "AMD": (120, 0.0008, 0.032),
        "MU": (75, 0.00065, 0.028),
        "AMZN": (135, 0.0005, 0.024),
        "GOOGL": (150, 0.00045, 0.019),
        "META": (340, 0.00065, 0.025),
        "ORCL": (120, 0.00035, 0.016),
        "AVGO": (920, 0.0008, 0.026),
        "JPM": (155, 0.00025, 0.014),
        "ING": (14, 0.00012, 0.016),
        "BAC": (34, 0.0001, 0.017),
        "MS": (90, 0.0002, 0.015),
        "V": (250, 0.0003, 0.013),
        "MA": (400, 0.00035, 0.014),
        "TSLA": (220, 0.00075, 0.04),
        "LNG": (160, 0.00022, 0.020),
        "NFLX": (420, 0.00045, 0.026),
        "COST": (640, 0.0003, 0.014),
        "HD": (330, 0.0002, 0.016),
        "MCD": (285, 0.00015, 0.011),
        "LLY": (700, 0.00055, 0.018),
        "UNH": (510, 0.00015, 0.015),
        "JNJ": (155, 0.00005, 0.010),
        "ABBV": (165, 0.00015, 0.013),
        "XOM": (105, 0.0001, 0.018),
        "CVX": (150, 0.00008, 0.017),
        "CAT": (285, 0.00022, 0.018),
        "GE": (120, 0.00035, 0.021),
        "RTX": (90, 0.00018, 0.014),
        "SPY": (420, 0.00025, 0.012),
        "QQQ": (360, 0.00038, 0.016),
        "DIA": (345, 0.00016, 0.010),
        "XLK": (170, 0.00045, 0.017),
        "XLF": (36, 0.00012, 0.013),
        "XLY": (165, 0.0002, 0.016),
        "XLV": (130, 0.00012, 0.010),
        "XLE": (82, 0.00008, 0.018),
        "XLI": (105, 0.0002, 0.012),
    }
    wanted = sorted(set(tickers) | {MARKET_TICKER})
    for ticker in wanted:
        base, drift, vol = seeds.get(ticker, (100, 0.00035, 0.02))
        rnd = random.Random(ticker)
        close = float(base)
        for idx, date in enumerate(dates):
            cycle = math.sin(idx / 28.0) * vol * 0.45
            shock = rnd.gauss(drift + cycle, vol)
            close = max(5.0, close * (1 + shock))
            open_price = close * (1 + rnd.gauss(0, vol / 5))
            high = max(open_price, close) * (1 + abs(rnd.gauss(0, vol / 4)))
            low = min(open_price, close) * (1 - abs(rnd.gauss(0, vol / 4)))
            volume = int(rnd.uniform(4_000_000, 85_000_000))
            rows.append(
                {
                    "date": date.date().isoformat(),
                    "ticker": ticker,
                    "open": round(open_price, 2),
                    "high": round(high, 2),
                    "low": round(low, 2),
                    "close": round(close, 2),
                    "volume": volume,
                }
            )
    pd.DataFrame(rows).to_csv(path, index=False)


def prepare_frames(frames):
    master_index = None
    for frame in frames.values():
        master_index = frame.index if master_index is None else master_index.union(frame.index)
    master_index = master_index.sort_values()

    if MARKET_TICKER in frames:
        spy = frames[MARKET_TICKER].reindex(master_index).ffill().bfill()
        spy_sma200 = spy["close"].rolling(window=200, min_periods=50).mean()
        market_bull = (spy["close"] >= spy_sma200.fillna(spy["close"])).astype(int)
    else:
        market_bull = pd.Series(1, index=master_index)

    prepared = {}
    for ticker, frame in frames.items():
        df = frame.reindex(master_index).ffill().bfill()
        sector = STOCK_TO_SECTOR.get(ticker, "BETA")
        cfg = SECTOR_CONFIG[sector]
        df["sma_fast"] = df["close"].rolling(window=cfg["fast"], min_periods=cfg["fast"]).mean()
        df["sma_slow"] = df["close"].rolling(window=cfg["slow"], min_periods=cfg["slow"]).mean()
        df["sma_macro"] = df["close"].rolling(window=100, min_periods=50).mean()
        df["rsi"] = calculate_rsi(df["close"]).fillna(50)
        df["market_bull"] = market_bull
        df = df.dropna(subset=["sma_fast", "sma_slow", "sma_macro"])
        prepared[ticker] = df
    return prepared


def calculate_rsi(close, period=14):
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = -delta.clip(upper=0).rolling(period).mean()
    rs = gain / loss.replace(0, 1e-9)
    return 100 - (100 / (1 + rs))


def latest_prices(prepared):
    prices = []
    for ticker, frame in prepared.items():
        if ticker == MARKET_TICKER:
            continue
        last = frame.iloc[-1]
        prices.append(
            {
                "ticker": ticker,
                "sector": STOCK_TO_SECTOR.get(ticker, "BETA"),
                "date": frame.index[-1].date().isoformat(),
                "close": round(float(last["close"]), 2),
                "rsi": round(float(last["rsi"]), 2),
                "market_bull": bool(last["market_bull"]),
            }
        )
    return prices


def build_strategy_notes(use_screener, top_n):
    return {
        "screener_title": "先选板块，再选股票",
        "screener_steps": [
            "第一步：用板块 ETF 判断大方向，比如科技看 XLK，金融看 XLF，消费看 XLY，医疗看 XLV。",
            "第二步：只把强势板块里的股票优先放进观察池。",
            "第三步：每只股票按趋势、动量、RSI、波动回撤、成交量、板块强度打分。",
            f"第四步：默认选评分靠前的 {top_n} 只股票进入回测。",
        ],
        "score_formula": [
            "趋势：价格在 200 日线上方、50 日线在 200 日线上方、价格在 50 日线上方会加分。",
            "动量：近 3 个月和近 6 个月涨幅越好，加分越多。",
            "RSI：45 到 70 分区间最好，太弱或太热都会扣分。",
            "风险：波动越大、距离 6 个月高点回撤越深，扣分越多。",
            "流动性：最近 20 天平均成交额越高，加分越多。",
            "板块：所属板块 ETF 越强，加分越多。",
        ],
        "trade_rules": [
            "买入：快均线上穿慢均线，价格站上 100 日均线，RSI 没有过热，并且 SPY 处于 200 日线上方。",
            "卖出：快均线下穿慢均线，或者从持仓后高点回撤达到该板块的止盈/止损阈值。",
            "大盘风控：SPY 跌破 200 日线时，策略倾向清仓或不新开仓。",
        ],
        "screening_enabled": use_screener,
    }


def screen_stocks(prepared, universe, top_n=8):
    sector_rank = rank_sectors(prepared, universe)
    sector_scores = {item["sector"]: item["score"] for item in sector_rank}
    candidates = []

    for ticker in universe:
        if ticker not in prepared or ticker in SECTOR_TO_ETF.values() or ticker in BENCHMARK_TICKERS:
            continue
        frame = prepared[ticker]
        if len(frame) < 130:
            continue

        close = frame["close"]
        volume = frame["volume"]
        last_close = float(close.iloc[-1])
        sma50 = float(close.rolling(50).mean().iloc[-1])
        sma200 = float(close.rolling(200, min_periods=100).mean().iloc[-1])
        rsi = float(frame["rsi"].iloc[-1])
        ret_63 = pct_change(close, 63)
        ret_126 = pct_change(close, 126)
        ret_252 = pct_change(close, min(252, len(close) - 1))
        vol_63 = float(close.pct_change().tail(63).std() * math.sqrt(252) * 100)
        drawdown = current_drawdown(close.tail(126))
        avg_dollar_volume = float((close * volume).tail(20).mean())
        sector = STOCK_TO_SECTOR.get(ticker, "BETA")

        trend_points = 0
        trend_points += 25 if last_close > sma200 else 0
        trend_points += 20 if sma50 > sma200 else 0
        trend_points += 15 if last_close > sma50 else 0
        momentum_points = clamp(ret_63 * 0.7 + ret_126 * 0.3, -20, 35)
        rsi_points = 12 if 45 <= rsi <= 70 else 5 if 35 <= rsi < 45 or 70 < rsi <= 78 else -8
        risk_points = clamp(18 - vol_63 * 0.35 - abs(drawdown) * 0.25, -10, 18)
        liquidity_points = 10 if avg_dollar_volume >= 2_000_000_000 else 7 if avg_dollar_volume >= 500_000_000 else 3
        sector_points = sector_scores.get(sector, 50) * 0.18
        score = trend_points + momentum_points + rsi_points + risk_points + liquidity_points + sector_points

        if last_close <= sma200:
            label = "WATCH"
            reason = "价格仍在200日线下方，先观察"
        elif rsi > 78:
            label = "EXTENDED"
            reason = "趋势强但RSI偏热，等待回踩"
        elif ret_63 > 0 and sma50 > sma200:
            label = "CANDIDATE"
            reason = "趋势与中期动量同步"
        else:
            label = "WATCH"
            reason = "条件接近，但动量确认不足"

        candidates.append(
            {
                "ticker": ticker,
                "sector": sector,
                "score": round(score, 2),
                "label": label,
                "reason": reason,
                "score_details": {
                    "trend": round(trend_points, 2),
                    "momentum": round(momentum_points, 2),
                    "rsi": round(rsi_points, 2),
                    "risk": round(risk_points, 2),
                    "liquidity": round(liquidity_points, 2),
                    "sector": round(sector_points, 2),
                },
                "close": round(last_close, 2),
                "rsi": round(rsi, 2),
                "return_3m_pct": round(ret_63, 2),
                "return_6m_pct": round(ret_126, 2),
                "return_1y_pct": round(ret_252, 2),
                "volatility_3m_pct": round(vol_63, 2),
                "drawdown_6m_pct": round(drawdown, 2),
                "avg_dollar_volume": round(avg_dollar_volume, 0),
            }
        )

    candidates.sort(key=lambda item: item["score"], reverse=True)
    selected = [item["ticker"] for item in candidates if item["label"] == "CANDIDATE"][:top_n]
    if len(selected) < top_n:
        selected += [item["ticker"] for item in candidates if item["ticker"] not in selected][: top_n - len(selected)]

    return {
        "method": "sector_relative_momentum_trend_quality",
        "top_n": top_n,
        "selected_tickers": selected,
        "sector_rank": sector_rank,
        "candidates": candidates,
    }


def rank_sectors(prepared, universe):
    sector_members = {}
    for ticker in universe:
        sector = STOCK_TO_SECTOR.get(ticker, "BETA")
        sector_members.setdefault(sector, []).append(ticker)

    ranks = []
    for sector, members in sorted(sector_members.items()):
        etf = SECTOR_TO_ETF.get(sector)
        frame = prepared.get(etf)
        source = etf if frame is not None else "members"

        if frame is not None and len(frame) >= 130:
            close = frame["close"]
            ret_63 = pct_change(close, 63)
            ret_126 = pct_change(close, 126)
            above_200 = float(close.iloc[-1]) > float(close.rolling(200, min_periods=100).mean().iloc[-1])
        else:
            member_returns = [pct_change(prepared[t]["close"], 63) for t in members if t in prepared and len(prepared[t]) >= 80]
            ret_63 = sum(member_returns) / len(member_returns) if member_returns else 0.0
            ret_126 = ret_63
            above_200 = ret_63 > 0

        score = 50 + ret_63 * 0.7 + ret_126 * 0.3 + (12 if above_200 else -12)
        ranks.append(
            {
                "sector": sector,
                "proxy": source,
                "score": round(score, 2),
                "return_3m_pct": round(ret_63, 2),
                "return_6m_pct": round(ret_126, 2),
                "trend": "BULL" if above_200 else "WEAK",
            }
        )

    ranks.sort(key=lambda item: item["score"], reverse=True)
    return ranks


def pct_change(close, periods):
    if len(close) <= periods:
        return 0.0
    base = float(close.iloc[-periods - 1])
    if base == 0:
        return 0.0
    return (float(close.iloc[-1]) / base - 1) * 100


def current_drawdown(close):
    if close.empty:
        return 0.0
    peak = float(close.max())
    last = float(close.iloc[-1])
    if peak == 0:
        return 0.0
    return (last / peak - 1) * 100


def clamp(value, low, high):
    return max(low, min(high, value))


def build_strategy_notes(use_screener, top_n):
    return {
        "screener_title": "固定11股极致进攻池",
        "screener_steps": [
            "本策略默认不做自动选股，不看SPY大盘熔断，只交易预设的11只股票。",
            "股票池分为TECH、FIN、RENEW三类，每类使用不同仓位、均线、RSI上限和移动止盈。",
            "TECH为主攻方向，单票目标资金30%；FIN为快进快出辅助仓位15%；RENEW为中等仓位20%。",
            "如果现金不足以买入该信号对应仓位，系统跳过该次信号，不使用杠杆。",
        ],
        "score_formula": [
            "TECH: AMZN, MSFT, NVDA, DRAM, AMD, MU，12/26均线，RSI<75，16%移动止盈，30%仓位。",
            "FIN: JPM, MS, ING，5/20均线，RSI<65，6%移动止盈，15%仓位。",
            "RENEW: TSLA, LNG，10/30均线，RSI<70，11%移动止盈，20%仓位。",
        ],
        "trade_rules": [
            "买入: 个股快线向上突破慢线，股价站上100日均线，14日RSI低于该板块上限。",
            "卖出1: 买入后从最高收盘价回落达到板块移动止盈阈值，立即平仓锁利或止损。",
            "卖出2: 个股快线向下跌破慢线，判定趋势破位，全额平仓。",
            "大盘风控: 已废除SPY 200日线熔断，个股满足条件就可以独立进攻。",
        ],
        "screening_enabled": use_screener,
    }


def attack_universe_manifest(prepared, universe):
    candidates = []
    for ticker in universe:
        if ticker not in prepared:
            continue
        frame = prepared[ticker]
        last = frame.iloc[-1]
        sector = STOCK_TO_SECTOR.get(ticker, "RENEW")
        cfg = SECTOR_CONFIG[sector]
        candidates.append(
            {
                "ticker": ticker,
                "sector": sector,
                "score": round(cfg["alloc"] * 100 + cfg["trail_stop"] * 100, 2),
                "label": "ATTACK_POOL",
                "reason": f"{sector}固定池: {cfg['fast']}/{cfg['slow']}均线, RSI<{cfg['rsi_limit']}, 仓位{cfg['alloc']:.0%}",
                "score_details": {
                    "trend": cfg["fast"],
                    "momentum": cfg["slow"],
                    "rsi": cfg["rsi_limit"],
                    "risk": round(cfg["trail_stop"] * 100, 2),
                    "liquidity": 0,
                    "sector": round(cfg["alloc"] * 100, 2),
                },
                "close": round(float(last["close"]), 2),
                "rsi": round(float(last["rsi"]), 2),
                "return_3m_pct": round(pct_change(frame["close"], 63), 2),
                "return_6m_pct": round(pct_change(frame["close"], 126), 2),
                "return_1y_pct": round(pct_change(frame["close"], min(252, len(frame) - 1)), 2),
                "volatility_3m_pct": round(float(frame["close"].pct_change().tail(63).std() * math.sqrt(252) * 100), 2),
                "drawdown_6m_pct": round(current_drawdown(frame["close"].tail(126)), 2),
                "avg_dollar_volume": round(float((frame["close"] * frame["volume"]).tail(20).mean()), 0),
            }
        )

    sector_rank = []
    for sector, cfg in SECTOR_CONFIG.items():
        members = [ticker for ticker in universe if STOCK_TO_SECTOR.get(ticker) == sector]
        if not members:
            continue
        sector_rank.append(
            {
                "sector": sector,
                "proxy": "fixed",
                "score": round(cfg["alloc"] * 100 + cfg["rsi_limit"] / 10, 2),
                "return_3m_pct": 0,
                "return_6m_pct": 0,
                "trend": "ATTACK",
            }
        )

    return {
        "method": "fixed_11_stock_extreme_attack_pool",
        "top_n": len(candidates),
        "selected_tickers": [item["ticker"] for item in candidates],
        "sector_rank": sector_rank,
        "candidates": candidates,
    }


def write_result(result, output_path):
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

    web_results = Path("web") / "results"
    web_results.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(output_path, web_results / "latest_result.json")


def _nested_get(data, keys, default):
    value = data
    for key in keys:
        try:
            value = value[key]
        except Exception:
            return default
    return value
