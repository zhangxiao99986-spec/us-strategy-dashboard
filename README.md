# 美股本地量化买卖策略实操

这是一个本地运行的美股策略回测与买卖信号看板。当前主策略是 10,000 美元本金的极致进攻版多资产自适应动量趋势策略。

## 当前功能

- 自动生成一份可离线运行的美股样本数据
- 可选从 Yahoo Finance 下载真实历史数据
- 支持多股票组合回测
- 固定 11 只进攻股票池：AMZN, MSFT, NVDA, DRAM, AMD, MU, JPM, MS, ING, TSLA, LNG
- 三板块性格矩阵：TECH / FIN / RENEW
- TECH 使用 30% 单票仓位、12/26 均线、RSI<75、16%移动止盈
- FIN 使用 15% 单票仓位、5/20 均线、RSI<65、6%移动止盈
- RENEW 使用 20% 单票仓位、10/30 均线、RSI<70、11%移动止盈
- 默认废除 SPY 200 日线大盘熔断，个股满足条件即可独立进攻
- 交易佣金按每次成交固定 2.50 USD 计算，买入一次扣 2.50，卖出一次再扣 2.50
- 现金不足时跳过信号，不使用杠杆
- 按行业配置不同均线、RSI、止盈回撤和仓位
- 输出交易明细、资金曲线、收益、回撤、胜率
- 提供本地 HTML 看板查看结果

## 快速运行

```powershell
python local_dashboard.py
```

运行后打开：

```text
http://127.0.0.1:8766/web/index.html
```

页面上有三个按钮：

- `运行本地样本测试`：使用本地样本数据快速回测。
- `运行真实行情测试`：使用 Yahoo Finance 下载真实行情后回测。
- `运行选股扫描`：启用备用选股器，从默认股票宇宙里筛选候选股再回测。

也可以继续使用命令行：

```powershell
python run_backtest.py
```

## 使用真实行情

```powershell
python run_backtest.py --source yfinance --start 2023-05-01 --end 2026-05-01
```

如果网络不可用，脚本会自动退回到本地样本数据。

## 常用参数

```powershell
python run_backtest.py --cash 10000 --commission 2.5
python run_backtest.py --tickers AAPL MSFT NVDA TSLA SPY
python run_backtest.py --tickers AMZN MSFT NVDA AMD MU TSLA LNG
```

## 极致进攻策略逻辑

买入必须同时满足：

1. 个股快线向上突破慢线。
2. 股价站上 100 日均线。
3. 14 日 RSI 低于所属板块上限。

卖出满足任一条件即可：

1. 从买入后的最高收盘价回撤达到所属板块移动止盈阈值。
2. 个股快线向下跌破慢线。

策略不看 SPY 大盘风控，属于高进攻、高波动路线。回测收益不代表未来实盘收益。

## 文件说明

- `strategy_engine.py`：Backtrader 策略与数据处理核心
- `run_backtest.py`：命令行入口
- `data/sample_prices.csv`：首次运行自动生成的离线样本数据
- `output/latest_result.json`：最新回测结果
- `web/index.html`：本地结果看板
- `web/app.js`：看板逻辑
- `web/styles.css`：看板样式
