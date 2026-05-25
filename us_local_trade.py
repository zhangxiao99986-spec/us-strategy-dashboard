print("🚀 【调试提示】大盘宏观熔断量化系统已启动...")

import os
import datetime
import pandas as pd
import yfinance as yf
import backtrader as bt

# ==========================================
# 顶层配置：行业自适应矩阵参数
# ==========================================
SECTOR_CONFIG = {
    'TECH':   {'pfast': 12, 'pslow': 26, 'rsi_limit': 75, 'stop_pct': 0.16, 'alloc': 0.30}, # 30% 资金
    'FIN':    {'pfast': 5,  'pslow': 20, 'rsi_limit': 65, 'stop_pct': 0.06, 'alloc': 0.15}, # 15% 资金
    'RENEW':  {'pfast': 10, 'pslow': 30, 'rsi_limit': 70, 'stop_pct': 0.11, 'alloc': 0.20}  # 20% 资金
}

STOCK_TO_SECTOR = {
    'AMZN': 'TECH', 'MSFT': 'TECH', 'NVDA': 'TECH', 'DRAM': 'TECH', 'AMD': 'TECH', 'MU': 'TECH',
    'JPM': 'FIN', 'MS': 'FIN', 'ING': 'FIN',
    'TSLA': 'RENEW', 'LNG': 'RENEW'
}

# 自定义超级数据流
class CustomPandasData(bt.feeds.PandasData):
    lines = ('sma_fast', 'sma_slow', 'sma_macro', 'rsi', 'market_bull',)
    params = (
        ('sma_fast', -1), ('sma_slow', -1), ('sma_macro', -1), ('rsi', -1), ('market_bull', -1),
    )

# ==========================================
# 核心策略：包含全局宏观熔断的自适应系统
# ==========================================
class MacroShieldSectorStrategy(bt.Strategy):
    def __init__(self):
        self.max_prices = {}

    def next(self):
        for d in self.datas:
            pos = self.getposition(d) 
            ticker_name = d._name     
            sector = STOCK_TO_SECTOR.get(ticker_name, 'RENEW')
            cfg = SECTOR_CONFIG[sector]

            try:
                sma_fast_curr = d.sma_fast[0]
                sma_fast_prev = d.sma_fast[-1]
                sma_slow_curr = d.sma_slow[0]
                sma_slow_prev = d.sma_slow[-1]
                macro_line = d.sma_macro[0]
                rsi_value = d.rsi[0]
                current_price = d.close[0]
                market_bull = d.market_bull[0]
            except IndexError:
                continue

            # 全局宏观熔断
            if market_bull == 0:
                if pos:
                    self.close(data=d)
                    print(f"{self.datetime.date(0)} | {ticker_name:<5}({sector:<5}) | 🚨 宏观熔断：大盘跌破200日线！触发强平空仓防御！价格: {current_price:.2f}")
                    if ticker_name in self.max_prices: del self.max_prices[ticker_name]
                continue

            is_gold_cross = (sma_fast_prev <= sma_slow_prev) and (sma_fast_curr > sma_slow_curr)
            is_death_cross = (sma_fast_prev >= sma_slow_prev) and (sma_fast_curr < sma_slow_curr)

            # 专属止盈与死叉平仓
            if pos:
                self.max_prices[ticker_name] = max(self.max_prices.get(ticker_name, current_price), current_price)
                peak_price = self.max_prices[ticker_name]
                drop_from_peak = (peak_price - current_price) / peak_price
                
                if drop_from_peak >= cfg['stop_pct']:
                    self.close(data=d)
                    print(f"{self.datetime.date(0)} | {ticker_name:<5}({sector:<5}) | 💰 专属止盈：高位回落 {drop_from_peak*100:.1f}% 锁定！价格: {current_price:.2f}")
                    if ticker_name in self.max_prices: del self.max_prices[ticker_name]
                    continue
                elif is_death_cross:
                    self.close(data=d)
                    print(f"{self.datetime.date(0)} | {ticker_name:<5}({sector:<5}) | 🔴 板块破位：均线死叉平仓, 价格: {current_price:.2f}")
                    if ticker_name in self.max_prices: del self.max_prices[ticker_name]
                    continue

            # 多因子买入
            else:
                if is_gold_cross and current_price > macro_line:
                    if rsi_value < cfg['rsi_limit']:
                        total_value = self.broker.getvalue()
                        target_value = total_value * cfg['alloc']
                        dynamic_size = int(target_value / current_price)
                        
                        if dynamic_size > 0:
                            available_cash = self.broker.getcash()
                            if available_cash >= (dynamic_size * current_price):
                                self.buy(data=d, size=dynamic_size)
                                self.max_prices[ticker_name] = current_price
                                print(f"{self.datetime.date(0)} | {ticker_name:<5}({sector:<5}) | 🟢 适时买入：{dynamic_size:<4} 股, 价格: {current_price:.2f}, 仓位分配: {target_value:.1f}刀")
                            else:
                                pass 

# ==========================================
# 本地执行主程序
# ==========================================
if __name__ == '__main__':
    cerebro = bt.Cerebro()
    cerebro.broker.setcash(10000.0)      
    cerebro.broker.setcommission(commission=0.001) # 修正为真实的 0.1%

    print('--- 本地多股量化系统 (大盘熔断安全防线版) ---')
    print('期初总资金: %.2f 美元\n' % cerebro.broker.getvalue())

    tickers = ['AMZN', 'JPM', 'MSFT', 'NVDA', 'MS', 'LNG', 'DRAM', 'AMD', 'ING', 'MU', 'TSLA']
    start_date = '2023-05-01'
    end_date = '2026-05-01'

    raw_data = {}
    print(f"正在并行下载 11 只美股与大盘母体 SPY 的历史数据...")
    
    try:
        spy_raw = yf.download('SPY', start=start_date, end=end_date, progress=False)
        spy_raw.index = spy_raw.index.tz_localize(None)
        if isinstance(spy_raw.columns, pd.MultiIndex): spy_raw.columns = spy_raw.columns.droplevel(1)
        spy_raw.columns = spy_raw.columns.str.lower()
        print("成功加载全局宏观大盘: SPY")
    except Exception as e:
        print(f"❌ 下载大盘 SPY 出错: {e}")
        exit()

    for ticker in tickers:
        try:
            df = yf.download(ticker, start=start_date, end=end_date, progress=False)
            if df.empty: continue
            df.index = df.index.tz_localize(None)
            if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.droplevel(1)
            df.columns = df.columns.str.lower()
            raw_data[ticker] = df
            print(f"成功下载: {ticker}")
        except Exception as e:
            print(f"❌ 下载 {ticker} 出错: {e}")

    # 构建统一的时间母盘
    all_indices = [df.index for df in raw_data.values()] + [spy_raw.index]
    master_index = all_indices[0]
    for idx in all_indices[1:]: master_index = master_index.union(idx)
    master_index = sorted(list(set(master_index)))

    # 计算大盘 200日线 状态
    spy_df = spy_raw.reindex(master_index).ffill().bfill()
    spy_df['sma200'] = spy_df['close'].rolling(window=200).mean().fillna(999999)
    spy_df['market_bull'] = (spy_df['close'] >= spy_df['sma200']).astype(int)

    print("\n正在结合“个股行业性格”与“大盘宏观防线”预处理因子...")
    for ticker, df in raw_data.items():
        df = df.reindex(master_index).ffill().bfill()
        sector = STOCK_TO_SECTOR.get(ticker, 'RENEW')
        cfg = SECTOR_CONFIG[sector]
        
        df['sma_fast'] = df['close'].rolling(window=cfg['pfast']).mean().fillna(0)
        df['sma_slow'] = df['close'].rolling(window=cfg['pslow']).mean().fillna(0)
        df['sma_macro'] = df['close'].rolling(window=100).mean().fillna(999999)
        
        delta = df['close'].diff()
        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)
        rs = gain.rolling(window=14).mean() / loss.rolling(window=14).mean().replace(0, 1e-9)
        df['rsi'] = 100 - (100 / (1 + rs))
        df['rsi'] = df['rsi'].fillna(50)
        
        df['market_bull'] = spy_df['market_bull']
        
        data = CustomPandasData(
            dataname=df, datetime=None, open='open', high='high', low='low', close='close', volume='volume', openinterest=-1,
            sma_fast='sma_fast', sma_slow='sma_slow', sma_macro='sma_macro', rsi='rsi', market_bull='market_bull'
        )
        cerebro.adddata(data, name=ticker)

    cerebro.addstrategy(MacroShieldSectorStrategy)

    print("\n--- 开始执行 36 个月行业自适应 + 大盘熔断回测 ---")
    cerebro.run(runonce=False)
    print("--- 回测执行完毕 ---\n")

    print('期末总资产 (含未平仓股票市值): %.2f 美元' % cerebro.broker.getvalue())
    profit = cerebro.broker.getvalue() - 10000.0
    print('净利润: %.2f 美元 (收益率: %.2f%%)' % (profit, (profit / 10000.0) * 100))