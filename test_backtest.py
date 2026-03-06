#!/usr/bin/env python
"""Quick test of the refactored backtest engine."""

from backtest_engine import BacktestEngine
import numpy as np

def test_backtest_engine():
    print("Testing BacktestEngine with realism features...\n")
    
    # Create engine
    engine = BacktestEngine(initial_balance=1000.0, spread_pips=3.0, 
                           commission_pct=0.01, slippage_range=(-0.5, 0.5))
    
    print("✓ Engine initialized")
    print(f"  Initial: ${engine.initial_balance}")
    print(f"  Spread: {engine.spread_pips} pips | Commission: {engine.commission_pct}%")
    print(f"  Slippage range: {engine.slippage_range}\n")
    
    # Simulate some trades
    trades_to_log = [
        ("2026-03-04", "BUY", 2000.0, 2010.0, 1.0, 1990.0, 2020.0),
        ("2026-03-05", "SELL", 2010.0, 2005.0, 1.0, 2020.0, 1990.0),
        ("2026-03-06", "BUY", 2005.0, 1995.0, 1.0, 1990.0, 2020.0),
        ("2026-03-07", "SELL", 1995.0, 2002.0, 1.0, 2020.0, 1990.0),
        ("2026-03-08", "BUY", 2002.0, 2015.0, 1.0, 1990.0, 2020.0),
    ]
    
    print("Executing trades with spread + slippage + commission:")
    for ts, sig, ep, xp, lot, sl, tp in trades_to_log:
        pnl, bal = engine.execute_trade(ts, sig, ep, xp, lot, sl, tp)
        print(f"  {ts} | {sig} | Entry: ${ep:.2f} -> Exit: ${xp:.2f} | "
              f"P&L: ${pnl:.2f} | Balance: ${bal:.2f}")
    
    # Metrics
    print("\n✓ Performance Metrics:")
    print(f"  Total Return: {engine.total_return_pct():.2f}%")
    print(f"  Win Rate: {engine.win_rate():.2f}%")
    print(f"  Profit Factor: {engine.profit_factor():.2f}")
    print(f"  Max Drawdown: {engine.max_drawdown():.2f}%")
    print(f"  Sharpe Ratio: {engine.sharpe_ratio():.2f}")
    print(f"  Sortino Ratio: {engine.sortino_ratio():.2f}")
    
    # Benchmark
    print("\n✓ Benchmark Comparison (Buy-Hold 2000 → 2015):")
    strat, bench, outperf = engine.benchmark_buy_and_hold(2000.0, 2015.0)
    print(f"  Strategy: {strat:.2f}%")
    print(f"  Buy-Hold: {bench:.2f}%")
    print(f"  Outperformance: {outperf:.2f}%")
    
    # Trade log
    print("\n✓ Trade Log DataFrame:")
    print(engine.get_trades_df().to_string())
    
    # Monte Carlo
    print("\n✓ Monte Carlo Reshuffle (100 sims):")
    mc = engine.monte_carlo_reshuffle(n_simulations=100)
    print(f"  Sharpe: {mc['sharpe_mean']:.2f} ± {mc['sharpe_std']:.2f} "
          f"[{mc['sharpe_min']:.2f}, {mc['sharpe_max']:.2f}]")
    print(f"  Return: {mc['return_mean']:.2f}% ± {mc['return_std']:.2f}% "
          f"[{mc['return_min']:.2f}%, {mc['return_max']:.2f}%]")
    
    print("\n✅ All tests passed!")

if __name__ == '__main__':
    test_backtest_engine()
