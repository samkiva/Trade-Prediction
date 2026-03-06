#!/usr/bin/env python
"""Test risk management module with all 5 controls."""

from risk_management import RiskManager
import numpy as np

def test_risk_management():
    print("Testing Risk Management Module - 5-Layer Capital Protection\n")
    
    # Initialize with realistic trading conditions
    rm = RiskManager(
        initial_equity=100000.0,
        max_daily_loss_pct=2.0,
        max_concurrent_positions=3,
        equity_suspension_pct=10.0,
        correlation_threshold=0.7,
        reference_atr=50.0
    )
    
    print("="*80)
    print("TEST 1: Daily Drawdown Kill Switch")
    print("="*80)
    # Scenario: Day starts at $100k, losses mount to $98k (2% loss)
    print("Starting equity: $100,000")
    print("Current balance: $98,000 (-2% = threshold)")
    approved, adjusted_lot, details = rm.pre_trade_approval(
        'XAUUSD', current_atr=50.0, base_lot=1.0, 
        current_balance=98000, current_equity=98000
    )
    print(f"Trade approved: {approved}")
    print(f"Reason: {details['checks']['daily_drawdown']['message']}\n")
    
    # Try to trade deeper into a loss
    print("Current balance: $97,500 (-2.5% = beyond threshold)")
    approved, adjusted_lot, details = rm.pre_trade_approval(
        'XAUUSD', current_atr=50.0, base_lot=1.0, 
        current_balance=97500, current_equity=97500
    )
    print(f"Trade approved: {approved}")
    print(f"Reason: {details['checks']['daily_drawdown']['message']}\n")
    
    print("="*80)
    print("TEST 2: ATR-based Volatility Position Sizing")
    print("="*80)
    # Scenario: Normal volatility (ATR=50)
    print("Normal volatility: ATR = 50 (reference)")
    lot_normal, msg_normal = rm.calculate_atr_adjusted_lot(50.0, base_lot=1.0)
    print(f"Adjusted lot: {lot_normal:.3f} | {msg_normal}")
    
    # High volatility (double)
    print("\nHigh volatility: ATR = 100 (double reference)")
    lot_high, msg_high = rm.calculate_atr_adjusted_lot(100.0, base_lot=1.0)
    print(f"Adjusted lot: {lot_high:.3f} | {msg_high}")
    
    # Low volatility
    print("\nLow volatility: ATR = 25 (half reference)")
    lot_low, msg_low = rm.calculate_atr_adjusted_lot(25.0, base_lot=1.0)
    print(f"Adjusted lot: {lot_low:.3f} | {msg_low}\n")
    
    print("="*80)
    print("TEST 3: Max Concurrent Positions")
    print("="*80)
    rm2 = RiskManager(initial_equity=100000, max_concurrent_positions=3)
    
    # Add positions
    rm2.add_position('XAUUSD', 2000.0, 1.0, '2026-03-04')
    rm2.add_position('EURUSD', 1.1000, 5.0, '2026-03-04')
    rm2.add_position('GBPUSD', 1.2700, 3.0, '2026-03-04')
    
    ok, msg = rm2.check_max_concurrent_positions()
    print(f"After adding 3 positions: {msg}\n")
    
    # Try to add 4th
    ok, msg = rm2.check_max_concurrent_positions()
    print(f"Attempting 4th position: Approved={ok}, {msg}\n")
    
    print("="*80)
    print("TEST 4: Correlation Filter")
    print("="*80)
    rm3 = RiskManager(initial_equity=100000, correlation_threshold=0.7)
    
    # Simulate highly correlated EUR/GBP prices (both follow similar trends)
    eurusd_prices = [1.1000 + i*0.0001 + np.random.normal(0, 0.00005) for i in range(50)]
    gbpusd_prices = [1.2700 + i*0.00012 + np.random.normal(0, 0.00005) for i in range(50)]
    
    for p in eurusd_prices:
        rm3.update_price_history('EURUSD', p)
    for p in gbpusd_prices:
        rm3.update_price_history('GBPUSD', p)
    
    # Add EUR position
    rm3.add_position('EURUSD', 1.1000, 5.0, '2026-03-04')
    
    # Calculate correlation
    corr = rm3.calculate_pairwise_correlation('EURUSD', 'GBPUSD')
    print(f"EURUSD vs GBPUSD correlation: {corr:.3f}")
    
    # Try to trade GBP (should be blocked if corr > 0.7)
    ok, msg = rm3.check_correlation_filter('GBPUSD')
    print(f"Trading GBPUSD with EUR open: Approved={ok}")
    print(f"Reason: {msg}\n")
    
    print("="*80)
    print("TEST 5: Equity-based Trade Suspension")
    print("="*80)
    rm4 = RiskManager(initial_equity=100000, equity_suspension_pct=10.0)
    
    print("Initial equity: $100,000")
    ok, msg = rm4.check_equity_suspension(100000)
    print(f"Current: ${100000:.0f} | {msg}\n")
    
    print("After losses: $91,000 (9% drawdown)")
    ok, msg = rm4.check_equity_suspension(91000)
    print(f"Approved: {ok}")
    print(f"Reason: {msg}\n")
    
    print("Severe drawdown: $89,000 (11% drawdown)")
    ok, msg = rm4.check_equity_suspension(89000)
    print(f"Approved: {ok}")
    print(f"Reason: {msg}\n")
    
    print("="*80)
    print("TEST 6: Integrated Pre-Trade Approval")
    print("="*80)
    rm5 = RiskManager(
        initial_equity=100000,
        max_daily_loss_pct=2.0,
        max_concurrent_positions=2,
        equity_suspension_pct=10.0,
        correlation_threshold=0.7,
        reference_atr=50.0
    )
    
    # Good conditions: normal volatility, no losses, space for position
    print("Scenario A: Normal market conditions")
    approved, adjusted_lot, details = rm5.pre_trade_approval(
        proposed_symbol='XAUUSD',
        current_atr=50.0,
        base_lot=1.0,
        current_balance=100000,
        current_equity=100000
    )
    print(f"  Symbol: XAUUSD")
    print(f"  ATR: 50.0 (normal)")
    print(f"  Balance: $100,000")
    print(f"  ✓ Approved: {approved}")
    print(f"  ✓ Adjusted lot: {adjusted_lot:.3f}\n")
    
    # Bad conditions: high volatility, near daily loss limit, near equity suspension
    print("Scenario B: Stressed market conditions")
    approved, adjusted_lot, details = rm5.pre_trade_approval(
        proposed_symbol='XAUUSD',
        current_atr=120.0,  # 2.4x reference (extreme volatility)
        base_lot=1.0,
        current_balance=98000,  # -2% (triggered kill switch)
        current_equity=89500    # -10.5% (triggered suspension)
    )
    print(f"  Symbol: XAUUSD")
    print(f"  ATR: 120.0 (extreme volatility)")
    print(f"  Balance: $98,000 (-2%)")
    print(f"  Equity: $89,500 (-10.5%)")
    print(f"  ✗ Approved: {approved}")
    if not approved:
        print(f"  Rejection reasons:")
        for control, result in details['checks'].items():
            if not result.get('approved', True):
                print(f"    - {control}: {result['message']}\n")
    
    print("="*80)
    print("✅ All tests completed!")
    print("="*80)

if __name__ == '__main__':
    test_risk_management()
