"""
QUICK REFERENCE - RISK MANAGEMENT CONTROLS
============================================

Copy & paste these snippets into your trading code.
"""

# ============================================================================
# SNIPPET 1: Initialize Risk Manager
# ============================================================================

from risk_management import RiskManager

# Create instance (do this once at start of trading day)
rm = RiskManager(
    initial_equity=100000.0,           # Starting capital
    max_daily_loss_pct=2.0,            # Kill switch at 2% daily loss
    max_concurrent_positions=3,        # Max 3 open positions
    equity_suspension_pct=10.0,        # Halt at 10% equity loss
    correlation_threshold=0.7,         # Block pairs with ρ > 0.7
    reference_atr=50.0                 # Baseline volatility (pips)
)

# ============================================================================
# SNIPPET 2: Check Single Control
# ============================================================================

# Daily Drawdown
ok, reason = rm.check_daily_drawdown(current_balance=99500)
if not ok:
    print(f"STOP: {reason}")

# Max Concurrent Positions
ok, reason = rm.check_max_concurrent_positions()
if not ok:
    print(f"STOP: {reason}")

# Correlation Filter
ok, reason = rm.check_correlation_filter('EURUSD')
if not ok:
    print(f"STOP: {reason}")

# Equity Suspension
ok, reason = rm.check_equity_suspension(current_equity=89000)
if not ok:
    print(f"STOP: {reason}")

# ATR Position Sizing
adjusted_lot, reason = rm.calculate_atr_adjusted_lot(current_atr=75.0, base_lot=1.0)
print(f"Use lot size: {adjusted_lot}")

# ============================================================================
# SNIPPET 3: Complete Pre-Trade Approval (RECOMMENDED)
# ============================================================================

# Before ANY trade execution, call this ONCE
approved, adjusted_lot, details = rm.pre_trade_approval(
    proposed_symbol='XAUUSD',
    current_atr=50.0,
    base_lot=1.0,
    current_balance=100000,
    current_equity=100000
)

if approved:
    # Execute trade with adjusted_lot (pseudocode - use your own execute_trade function)
    print(f"Trade APPROVED: execute with lot={adjusted_lot}")
else:
    # Examine rejection reasons
    for control, result in details['checks'].items():
        if not result.get('approved', True):
            print(f"Blocked by {control}: {result['message']}")

# ============================================================================
# SNIPPET 4: Track Positions
# ============================================================================

# Add position when trade opens
rm.add_position(
    symbol='XAUUSD',
    entry_price=2000.0,
    lot=1.0,
    timestamp='2026-03-04 09:30:00'
)

# Remove position when trade closes
rm.close_position('XAUUSD')

# ============================================================================
# SNIPPET 5: Update Price History (for correlation)
# ============================================================================

# Call this every time you get new price data
rm.update_price_history('XAUUSD', price=2000.5)
rm.update_price_history('EURUSD', price=1.1005)

# Calculate correlation between symbols
corr = rm.calculate_pairwise_correlation('XAUUSD', 'EURUSD')
print(f"Correlation: {corr:.3f}")

# ============================================================================
# SNIPPET 6: Print Status & Statistics
# ============================================================================

# Print formatted status
rm.print_status()

# Get stats as dictionary (for logging/alerts)
stats = rm.get_summary_stats()
print(f"Open positions: {stats['open_positions_count']}")
print(f"Daily loss: ${stats['daily_loss']:.2f}")
print(f"Equity suspended: {stats['equity_suspended']}")

# ============================================================================
# REAL-WORLD INTEGRATION PATTERN
# ============================================================================

def trading_loop():
    """
    Pattern showing how to use risk manager in live trading.
    
    PSEUDO-CODE TEMPLATE - Replace market_data, calculate_atr, generate_signal,
    get_balance, get_equity, execute_order with your actual implementations.
    
    Example flow:
        for each_bar in market_data:
            price = each_bar['close']
            atr = calculate_atr(each_bar)
            signal = generate_signal(each_bar)
            
            if signal == 'HOLD':
                continue
            
            approved, adjusted_lot, details = rm.pre_trade_approval(
                proposed_symbol='XAUUSD',
                current_atr=atr,
                base_lot=1.0,
                current_balance=get_balance(),
                current_equity=get_equity()
            )
            
            if approved:
                rm.update_price_history('XAUUSD', price)
                order = execute_order('XAUUSD', adjusted_lot, signal)
                rm.add_position('XAUUSD', price, adjusted_lot, each_bar['timestamp'])
            else:
                print(f"Trade rejected at {each_bar['time']}")
                for ctrl, result in details['checks'].items():
                    if not result.get('approved', True):
                        print(f"Control {ctrl}: {result['message']}")
    """
    pass

# ============================================================================
# CONFIGURATION PRESETS
# ============================================================================

# CONSERVATIVE (minimize risk)
CONSERVATIVE = {
    'initial_equity': 100000,
    'max_daily_loss_pct': 1.0,
    'max_concurrent_positions': 2,
    'equity_suspension_pct': 5.0,
    'correlation_threshold': 0.6,
    'reference_atr': 50.0
}

# MODERATE (balanced)
MODERATE = {
    'initial_equity': 100000,
    'max_daily_loss_pct': 2.0,
    'max_concurrent_positions': 3,
    'equity_suspension_pct': 10.0,
    'correlation_threshold': 0.7,
    'reference_atr': 50.0
}

# AGGRESSIVE (higher risk tolerance)
AGGRESSIVE = {
    'initial_equity': 100000,
    'max_daily_loss_pct': 5.0,
    'max_concurrent_positions': 5,
    'equity_suspension_pct': 15.0,
    'correlation_threshold': 0.8,
    'reference_atr': 50.0
}

# Usage:
# rm = RiskManager(**CONSERVATIVE)

# ============================================================================
# TROUBLESHOOTING
# ============================================================================

# Problem: Always getting rejected at same time
# Solution: Check daily_drawdown - reset via daily_reset_date

# Problem: datetime is from datetime module
from datetime import datetime
rm.daily_reset_date = datetime.now().date()  # Force reset

# Problem: Correlation filter too strict
# Solution: Increase threshold or reduce update frequency

rm.correlation_threshold = 0.8  # More lenient (was 0.7)

# Problem: Too few trades, volatility is high
# Solution: Increase reference ATR or reduce base lot

rm.reference_atr = 75.0  # Higher baseline = smaller position adjustments

# Problem: Need to emergency halt
# Solution: Temporarily disable by setting suspensions high

rm.max_daily_loss_pct = 100  # Effectively disabled
rm.equity_suspension_pct = 100  # Effectively disabled
# (Don't leave this way!)

# End of QUICK_REFERENCE
