#!/usr/bin/env python
"""
PRODUCTION INTEGRATION EXAMPLE
Shows how to wire risk manager into actual trading logic.
"""

from risk_management import RiskManager
from datetime import datetime
import pandas as pd

# ============================================================================
# EXAMPLE 1: Simple Paper Trading with Risk Manager
# ============================================================================

def paper_trading_with_safety_checks(csv_file, initial_balance=10000):
    """
    Paper trading example showing risk manager in action.
    Demonstrates how each control layer protects capital.
    """
    print("\n" + "="*80)
    print("EXAMPLE 1: Paper Trading with Risk Manager Safety Checks")
    print("="*80 + "\n")
    
    # Initialize risk manager
    rm = RiskManager(
        initial_equity=initial_balance,
        max_daily_loss_pct=2.0,
        max_concurrent_positions=3,
        equity_suspension_pct=10.0,
        correlation_threshold=0.7,
        reference_atr=50.0
    )
    
    # Simulate trading
    balance = initial_balance
    trades_executed = 0
    trades_rejected = 0
    
    print(f"Starting capital: ${initial_balance:,.2f}")
    print(f"Risk controls: Daily limit 2%, Max 3 positions, Equity suspension 10%\n")
    
    df = pd.read_csv(csv_file)
    
    for i, (idx, row) in enumerate(df.iterrows()):
        # Simulate market data
        current_price = row['close']
        atr = 45 + (i % 20)  # Varying volatility
        
        # Simulated signal (every 5th row)
        signal = "BUY" if i % 5 == 0 else "HOLD"
        
        if signal == "HOLD":
            continue
        
        # *** KEY STEP: Pre-trade approval with ALL 5 controls ***
        approved, adjusted_lot, details = rm.pre_trade_approval(
            proposed_symbol='XAUUSD',
            current_atr=atr,
            base_lot=1.0,
            current_balance=balance,
            current_equity=balance
        )
        
        if not approved:
            trades_rejected += 1
            print(f"[{idx:3d}] TRADE REJECTED at ${current_price:.2f}")
            blocked_by = [k for k, v in details['checks'].items() 
                         if not v.get('approved', True)]
            print(f"      Blocked by: {', '.join(blocked_by)}\n")
            continue
        
        # Trade approved; execute with adjusted position size
        pnl = (row['move'] * adjusted_lot * 100)  # Simplified P&L
        balance += pnl
        trades_executed += 1
        
        # Track position for correlation/concurrent checks
        rm.add_position('XAUUSD', current_price, adjusted_lot, str(idx))
        rm.update_price_history('XAUUSD', current_price)
        
        # Close position immediately for simplicity
        rm.close_position('XAUUSD')
        
        print(f"[{idx:3d}] TRADE APPROVED at ${current_price:.2f}")
        print(f"      Signal: {signal} | Adjusted Lot: {adjusted_lot:.2f} | P&L: ${pnl:.2f}")
        print(f"      Balance: ${balance:,.2f}\n")
    
    print(f"Results:")
    print(f"  Trades Executed: {trades_executed}")
    print(f"  Trades Rejected: {trades_rejected}")
    print(f"  Final Balance: ${balance:,.2f}")
    print(f"  Net P&L: ${balance - initial_balance:,.2f}\n")
    
    rm.print_status()

# ============================================================================
# EXAMPLE 2: Multi-Symbol Trading with Correlation Management
# ============================================================================

def multi_symbol_trading_with_correlation(initial_balance=10000):
    """
    Example showing how correlation filter prevents duplicate bets.
    """
    print("\n" + "="*80)
    print("EXAMPLE 2: Multi-Symbol Trading (EUR, GBP, JPY)")
    print("="*80 + "\n")
    
    rm = RiskManager(
        initial_equity=initial_balance,
        max_concurrent_positions=3,
        correlation_threshold=0.7,
        reference_atr=50.0
    )
    
    # Simulate price data for 3 currency pairs
    print("Building price history (50 bars each):\n")
    
    # EUR prices (baseline)
    eurusd_prices = [1.1000 + i*0.0002 for i in range(50)]
    for p in eurusd_prices:
        rm.update_price_history('EURUSD', p)
    
    # GBP prices (highly correlated with EUR, ~0.8 correlation)
    gbpusd_prices = [1.2700 + i*0.00025 for i in range(50)]
    for p in gbpusd_prices:
        rm.update_price_history('GBPUSD', p)
    
    # JPY prices (low correlation with EUR, ~0.2 correlation)
    usdjpy_prices = [110.00 - i*0.05 for i in range(50)]
    for p in usdjpy_prices:
        rm.update_price_history('USDJPY', p)
    
    print("✓ EUR/USD ready: 50 prices")
    print("✓ GBP/USD ready: 50 prices (highly correlated with EUR)")
    print("✓ USD/JPY ready: 50 prices (low correlation with EUR)\n")
    
    # Test correlation values
    corr_eur_gbp = rm.calculate_pairwise_correlation('EURUSD', 'GBPUSD')
    corr_eur_jpy = rm.calculate_pairwise_correlation('EURUSD', 'USDJPY')
    corr_gbp_jpy = rm.calculate_pairwise_correlation('GBPUSD', 'USDJPY')
    
    print(f"Pairwise Correlations:")
    print(f"  EUR/USD vs GBP/USD: ρ = {corr_eur_gbp:.3f} {'(HIGH - CORRELATED)' if abs(corr_eur_gbp) > 0.7 else '(OK)'}")
    print(f"  EUR/USD vs USD/JPY: ρ = {corr_eur_jpy:.3f} {'(HIGH - CORRELATED)' if abs(corr_eur_jpy) > 0.7 else '(OK)'}")
    print(f"  GBP/USD vs USD/JPY: ρ = {corr_gbp_jpy:.3f} {'(HIGH - CORRELATED)' if abs(corr_gbp_jpy) > 0.7 else '(OK)'}\n")
    
    # Trading scenario
    print("Trading Simulation:\n")
    
    # Trade 1: EUR/USD
    print("Step 1: Open EUR/USD")
    rm.add_position('EURUSD', 1.1000, 5.0, '09:00')
    ok, msg = rm.check_correlation_filter('EURUSD')
    print(f"  ✓ Position 1 opened: EUR/USD at 1.1000\n")
    
    # Trade 2: Try GBP/USD (should be blocked due to high correlation)
    print("Step 2: Try to open GBP/USD")
    ok, msg = rm.check_correlation_filter('GBPUSD')
    if not ok:
        print(f"  ✗ BLOCKED: {msg}")
        print(f"  Reason: GBP is too correlated with already-open EUR\n")
    else:
        rm.add_position('GBPUSD', 1.2700, 3.0, '09:30')
        print(f"  ✓ Position 2 opened: GBP/USD\n")
    
    # Trade 3: Try USD/JPY (should be OK - low correlation)
    print("Step 3: Try to open USD/JPY")
    ok, msg = rm.check_correlation_filter('USDJPY')
    if not ok:
        print(f"  ✗ BLOCKED: {msg}\n")
    else:
        rm.add_position('USDJPY', 110.00, 2.0, '10:00')
        print(f"  ✓ Position 2 opened: USD/JPY at 110.00")
        print(f"  Reason: JPY is uncorrelated with EUR; safe to trade\n")
    
    print(f"Final Portfolio: {len(rm.open_positions)} positions")
    for pos in rm.open_positions:
        print(f"  • {pos['symbol']}: {pos['lot']} lots @ ${pos['entry_price']:.4f}")

# ============================================================================
# EXAMPLE 3: Volatility Regime Changes
# ============================================================================

def volatility_regime_changes(initial_balance=10000):
    """
    Example showing how ATR-based sizing protects in different volatility regimes.
    """
    print("\n" + "="*80)
    print("EXAMPLE 3: ATR Position Sizing During Volatility Regime Changes")
    print("="*80 + "\n")
    
    rm = RiskManager(
        initial_equity=initial_balance,
        reference_atr=50.0  # Normal volatility baseline
    )
    
    print(f"Reference ATR (normal conditions): 50 pips")
    print(f"Base position size: 1.0 lot\n")
    
    scenarios = [
        ('CALM', 25.0, 'Early morning, low volatility'),
        ('NORMAL', 50.0, 'Regular trading, volatility at baseline'),
        ('HIGH', 100.0, 'Fed announcement, volatility doubled'),
        ('EXTREME', 200.0, 'Black swan event, volatility extreme'),
        ('BACK_TO_NORMAL', 50.0, 'Market stabilizes'),
    ]
    
    for scenario_name, atr, description in scenarios:
        adjusted_lot, reason = rm.calculate_atr_adjusted_lot(atr, base_lot=1.0)
        
        print(f"{scenario_name:18} | ATR={atr:5.0f} pips | Adjusted Lot={adjusted_lot:5.2f}")
        print(f"{'':18} │ {reason}")
        
        # Calculate expected risk in dollars
        stop_distance_pips = atr * 1.5  # Stop ~1.5× ATR away
        one_lot_risk = stop_distance_pips * adjusted_lot * 10  # 1 pip = $10 for gold
        print(f"{'':18} │ Expected loss per trade: ${one_lot_risk:.2f}\n")

# ============================================================================
# EXAMPLE 4: Daily Limit in Action
# ============================================================================

def daily_limit_protection(initial_balance=10000):
    """
    Example showing how daily kill switch prevents revenge trading spiral.
    """
    print("\n" + "="*80)
    print("EXAMPLE 4: Daily Drawdown Kill Switch - Preventing Revenge Trading")
    print("="*80 + "\n")
    
    rm = RiskManager(
        initial_equity=initial_balance,
        max_daily_loss_pct=2.0
    )
    
    print(f"Initial balance: ${initial_balance:,.2f}")
    print(f"Daily loss limit: 2.0% = ${initial_balance * 0.02:,.2f}\n")
    
    # Simulate trades during the day
    balance = initial_balance
    trades = [
        ('09:30', 'XAUUSD', 200, 'BUY - won'),
        ('09:45', 'EURUSD', -150, 'SELL - lost'),
        ('10:00', 'GBPUSD', -300, 'BUY - lost hard'),
        ('10:15', 'XAUUSD', -180, 'Can we keep trading?'),
    ]
    
    for time, symbol, pnl, desc in trades:
        balance += pnl
        daily_loss_pct = ((initial_balance - balance) / initial_balance) * 100
        
        ok, msg = rm.check_daily_drawdown(balance)
        
        status = "✓ APPROVED" if ok else "✗ BLOCKED"
        print(f"[{time}] {desc}")
        print(f"       P&L: ${pnl:+.0f} | Balance: ${balance:,.0f} | Daily Loss: {daily_loss_pct:.1f}%")
        print(f"       {status}: {msg}\n")

# ============================================================================
# MAIN
# ============================================================================

if __name__ == '__main__':
    print("\n" + "="*80)
    print("RISK MANAGEMENT - PRODUCTION INTEGRATION EXAMPLES")
    print("="*80)
    
    # Run examples
    paper_trading_with_safety_checks('xauusd_sample.csv', initial_balance=10000)
    multi_symbol_trading_with_correlation(initial_balance=10000)
    volatility_regime_changes(initial_balance=10000)
    daily_limit_protection(initial_balance=10000)
    
    print("\n" + "="*80)
    print("✅ All examples completed successfully!")
    print("="*80 + "\n")
