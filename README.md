# US Strategy Dashboard

Local and Render-ready dashboard for testing a US stock momentum strategy.

## Main Strategy

Current default strategy: `10,000 USD Extreme Attack Momentum Strategy`.

Default stock pool:

```text
AMZN, MSFT, NVDA, DRAM, AMD, MU, JPM, MS, ING, TSLA, LNG
```

Sector matrix:

- `TECH`: 30% target allocation, 12/26 moving averages, RSI < 75, 16% trailing stop
- `FIN`: 15% target allocation, 5/20 moving averages, RSI < 65, 6% trailing stop
- `RENEW`: 20% target allocation, 10/30 moving averages, RSI < 70, 11% trailing stop

Trading cost:

- Fixed commission: 2.50 USD per executed order
- Buy once: 2.50 USD
- Sell once: 2.50 USD

Risk note:

- The default strategy removes the SPY 200-day macro circuit breaker.
- This is an aggressive backtest strategy, not investment advice.

## Local Run

```powershell
cd "C:\Users\AI\Desktop\美股策略买卖"
$env:DASHBOARD_PASSWORD="your-password"
python local_dashboard.py
```

Open:

```text
http://127.0.0.1:8766/login
```

If no password is set, the local default password is:

```text
changeme
```

## Dashboard Buttons

- `Run local sample test`: run with generated local sample data.
- `Run real market test`: download Yahoo Finance data and run the backtest.
- `Run stock screener`: enable the backup screener before the backtest.

## Command Line Backtest

```powershell
python run_backtest.py
python run_backtest.py --source yfinance --start 2023-05-01 --end 2026-05-01
python run_backtest.py --cash 10000 --commission 2.5
```

## Render Deployment

Required environment variable:

```text
DASHBOARD_PASSWORD=your-login-password
```

Recommended environment variable:

```text
DASHBOARD_SECRET=a-long-random-secret
```

Render settings:

```text
Build Command: pip install -r requirements.txt
Start Command: python local_dashboard.py
Plan: Free
```

See `RENDER_DEPLOY.md` for more details.
