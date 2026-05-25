import argparse
from pathlib import Path

from strategy_engine import DEFAULT_TICKERS, run_backtest


def parse_args():
    parser = argparse.ArgumentParser(description="Run local US stock strategy backtest.")
    parser.add_argument("--source", choices=["sample", "yfinance"], default="sample")
    parser.add_argument("--start", default="2023-05-01")
    parser.add_argument("--end", default="2026-05-01")
    parser.add_argument("--cash", type=float, default=10000.0)
    parser.add_argument("--commission", type=float, default=2.5, help="Fixed USD commission charged per executed order.")
    parser.add_argument("--tickers", nargs="+", default=DEFAULT_TICKERS)
    parser.add_argument("--top", type=int, default=8)
    parser.add_argument("--screen", action="store_true")
    parser.add_argument("--output", default="output/latest_result.json")
    return parser.parse_args()


def main():
    args = parse_args()
    result = run_backtest(
        tickers=args.tickers,
        start=args.start,
        end=args.end,
        cash=args.cash,
        commission=args.commission,
        source=args.source,
        output_path=Path(args.output),
        use_screener=args.screen,
        top_n=args.top,
    )

    print("Backtest complete")
    print(f"Initial cash: ${result['summary']['initial_cash']:,.2f}")
    print(f"Final value:  ${result['summary']['final_value']:,.2f}")
    print(f"Return:       {result['summary']['total_return_pct']:.2f}%")
    print(f"Max drawdown: {result['summary']['max_drawdown_pct']:.2f}%")
    print(f"Trades:       {result['summary']['closed_trades']}")
    print(f"Strategy:     {result['strategy_name']}")
    print(f"Tickers:      {', '.join(result['tickers'])}")
    print(f"Universe:     {len(DEFAULT_TICKERS)} attack stocks" if args.tickers == DEFAULT_TICKERS else f"Universe:     {len(args.tickers)} custom symbols")
    print(f"Dashboard data: {Path(args.output).resolve()}")
    print(f"Open dashboard: {(Path('web') / 'index.html').resolve()}")


if __name__ == "__main__":
    main()
