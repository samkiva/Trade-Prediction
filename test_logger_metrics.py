#!/usr/bin/env python
"""Quick test of paper trading with logger + metrics."""

import sys
import time
from unittest.mock import patch
from trade_prediction import run_paper_trading
from trade_logger import TradeLogger, PerformanceMetrics
import pandas as pd

def test_logger_and_metrics():
    """Test that trades are logged and metrics computed."""
    print("Testing TradeLogger and PerformanceMetrics...")
    
    # Create a simple trade log for testing
    logger = TradeLogger("test_trades.csv")
    logger.log_trade(entry_price=2000.0, exit_price=2005.0, signal="BUY", lot_size=1.0, profit_loss=5.0, sl=1995.0, tp=2010.0)
    logger.log_trade(entry_price=2005.0, exit_price=2003.0, signal="SELL", lot_size=1.0, profit_loss=2.0, sl=2010.0, tp=1995.0)
    logger.log_trade(entry_price=2003.0, exit_price=1998.0, signal="SELL", lot_size=1.0, profit_loss=5.0, sl=2008.0, tp=1993.0)
    logger.log_trade(entry_price=1998.0, exit_price=1990.0, signal="BUY", lot_size=1.0, profit_loss=-8.0, sl=1993.0, tp=2003.0)
    
    print("\n✓ Trades logged to test_trades.csv")
    
    # Load and compute metrics
    trades_df = logger.get_trades()
    print(f"✓ Loaded {len(trades_df)} trades")
    
    metrics = PerformanceMetrics(trades_df, initial_capital=1000.0)
    s = metrics.summary()
    
    print("\nMetrics Summary:")
    print(f"  Total Return: {s['total_return_pct']:.2f}%")
    print(f"  Win Rate: {s['win_rate_pct']:.2f}%")
    print(f"  Profit Factor: {s['profit_factor']:.2f}")
    print(f"  Max Drawdown: {s['max_drawdown_pct']:.2f}%")
    print(f"  Sharpe Ratio: {s['sharpe_ratio']:.2f}")
    
    # Pretty print
    metrics.print_summary()
    
    print("✓ Test completed successfully!")

if __name__ == '__main__':
    test_logger_and_metrics()
