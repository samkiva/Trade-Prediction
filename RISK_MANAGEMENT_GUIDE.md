"""
RISK MANAGEMENT MODULE - CAPITAL PROTECTION GUIDE
===================================================

This document explains the 5-layer risk management framework and how each 
control protects your capital.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

CONTROL #1: DAILY DRAWDOWN KILL SWITCH
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

WHAT IT DOES:
  • Tracks cumulative P&L during the trading day
  • Halts ALL new trades once daily losses exceed max_daily_loss_pct (default: 2%)
  • Resets automatically at market open (midnight or 5pm ET)

WHY IT PROTECTS CAPITAL:
  ✓ Psychological Circuit Breaker
    → Days with large losses precede emotional "revenge trading"
    → Forced break prevents compounding losses
    → Statistics: 70% of traders increase risk after a loss

  ✓ Regime Change Detection
    → If losing 2% while using normal strategy = market may be broken
    → Examples: "Black Swan" events, fed announcements, currency crises
    → Sitting out > losing more in broken conditions

  ✓ Prevents Catastrophic Blowups
    → Without kill switch: trader tries to "earn back" losses
    → With kill switch: limits daily loss to 2% regardless of trades
    → Example: 10 losing trades = 0.2% each, max 2% total (vs 20% in uncontrolled)

USAGE IN CODE:
  rm = RiskManager(initial_equity=100000, max_daily_loss_pct=2.0)
  
  balance = 98000  # Down 2% from start
  is_ok, reason = rm.check_daily_drawdown(balance)
  # Returns: (False, "Daily drawdown kill switch ACTIVE: -2.00%")
  
  if not is_ok:
      print("HALT: No new trades today")
      exit()

TYPICAL THRESHOLDS:
  Conservative (Risk-Averse):        1.0%  (daily max loss)
  Moderate (Typical):                2.0%
  Aggressive (High Risk Tolerance):  5.0%

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

CONTROL #2: MAX CONCURRENT POSITIONS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

WHAT IT DOES:
  • Counts total number of currently open positions
  • Rejects new trade requests if count >= max_concurrent_positions (default: 3)
  • Tracks entry price, lot size, timestamp for each position

WHY IT PROTECTS CAPITAL:
  ✓ Prevents Concentration Risk
    → Too many open bets = losses in one sector affect all simultaneously
    → 10 open positions ≠ 10× diversification; often they're all correlated
    → Example: 5 FX pairs during central bank meeting = all move same direction

  ✓ Reduces Cognitive Overload
    → Managing 10+ positions overwhelming; errors increase exponentially
    → Research shows optimal trader attention = 3-4 positions max
    → Less positions = better risk management = better entries/exits

  ✓ Enforces Discipline
    → Forces close winning positions before opening new ones
    → Prevents "trader's ADHD" (always chasing new opportunities)
    → Improves trade quality; more selective entries

  ✓ Bounds Maximum Loss
    → Max 3 trades * max_loss_per_trade = bounded risk exposure
    → Without limit: catastrophic days possible (e.g., -50% in single day)

USAGE IN CODE:
  rm = RiskManager(max_concurrent_positions=3)
  
  # After opening 3 trades:
  is_allowed, reason = rm.check_max_concurrent_positions()
  # Returns: (False, "Max concurrent positions reached (3/3)")
  
  # For tracking:
  rm.add_position(symbol='XAUUSD', entry_price=2000.0, lot=1.0, timestamp='2026-03-04')
  rm.close_position('XAUUSD')

TYPICAL THRESHOLDS:
  Conservative:  1-2 positions (tight control)
  Moderate:      3-4 positions (balanced)
  Aggressive:    5-10 positions (high risk)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

CONTROL #3: ATR-BASED VOLATILITY POSITION SIZING
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

WHAT IT DOES:
  • Measures market volatility using Average True Range (ATR)
  • Adjusts position size inversely to volatility
  • Formula: adjusted_lot = base_lot × (reference_atr / current_atr)
  • High volatility → smaller lots; Low volatility → larger lots

WHY IT PROTECTS CAPITAL:
  ✓ Constant Risk Dollar Amount
    → Stop loss distance ~ ATR value
    → High volatility = wider stops = larger potential loss
    → Fix: Reduce lot size proportionally
    → Expected loss stays constant: 1% of equity regardless of market regime

  ✓ Prevents Whipsaws in Choppy Markets
    → High volatility often = messy choppy price action
    → Reducing lot size prevents being stopped out by noise
    → Example: ATR 50 → 100 pips = cut lot in half

  ✓ Maximizes Efficiency in Calm Markets
    → Low volatility = tight stops viable = can safely use larger lots
    → Captures full trend without wider stops eating profits
    → Example: ATR 50 → 25 pips = increase lot size 2×

  ✓ Volatility Regime Awareness
    → Automatically adapts to market behavior
    → No manual adjustment needed; purely data-driven

USAGE IN CODE:
  rm = RiskManager(reference_atr=50.0)
  
  current_atr = 120.0  # Double volatility
  adjusted_lot, reason = rm.calculate_atr_adjusted_lot(current_atr, base_lot=1.0)
  # Returns: (0.5, "ATR 120.0 → HIGH regime → lot 1.0 × 0.50 = 0.50")
  
  current_atr = 25.0   # Half volatility
  adjusted_lot, reason = rm.calculate_atr_adjusted_lot(current_atr, base_lot=1.0)
  # Returns: (2.0, "ATR 25.0 → LOW regime → lot 1.0 × 2.00 = 2.00")

CALCULATION EXAMPLE:
  reference_atr = 50 pips (normal conditions)
  base_lot = 1.0
  
  Scenario A: Calm Market (ATR = 25 pips)
    → adjustment = 50 / 25 = 2.00
    → adjusted_lot = 1.0 × 2.00 = 2.0
    → Can safely trade 2× normal size
  
  Scenario B: Normal Market (ATR = 50 pips)
    → adjustment = 50 / 50 = 1.00
    → adjusted_lot = 1.0 × 1.00 = 1.0
    → Trade normal size
  
  Scenario C: Volatile Market (ATR = 100 pips)
    → adjustment = 50 / 100 = 0.50
    → adjusted_lot = 1.0 × 0.50 = 0.5
    → Cut position size 50%
  
  Scenario D: Extreme Volatility (ATR = 200 pips)
    → adjustment = 50 / 200 = 0.25 (clamped to min 0.2)
    → adjusted_lot = 1.0 × 0.20 = 0.2
    → Minimal position to preserve capital

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

CONTROL #4: CORRELATION FILTER
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

WHAT IT DOES:
  • Calculates Pearson correlation between symbol pairs
  • Blocks new trades if correlation with open positions > threshold (default: 0.7)
  • Prevents correlated bets from trading simultaneously

WHY IT PROTECTS CAPITAL:
  ✓ Prevents Hidden Leverage
    → EUR/USD and GBP/USD are highly correlated (~0.75)
    → Trading both = betting same direction twice, not diversifying!
    → Losses compound: EUR down 2% + GBP down 2% = -4% combined
    → Market sees this as 2× exposure, not 2 independent bets

  ✓ Breaks Illusion of Diversification
    → Trader thinks: "I trade 5 pairs = diversified"
    → Reality: All 5 pairs move together in risk-off events
    → Filter forces actual independent positions

  ✓ Limits Systemic Risk
    → When Fed announces surprise: all USD pairs move same direction
    → Correlation spikes to near 1.0 at crisis moments
    → Filter reduces exposure precisely when risk is highest

  ✓ Risk-Adjusted Portfolio
    → True diversification = uncorrelated assets
    → Correlation filter ensures portfolio is genuinely uncorrelated

USAGE IN CODE:
  rm = RiskManager(correlation_threshold=0.7)
  
  # Add price history (simulating real-time market data)
  for price in eurusd_prices:
      rm.update_price_history('EURUSD', price)
  for price in gbpusd_prices:
      rm.update_price_history('GBPUSD', price)
  
  # Open EUR position
  rm.add_position('EURUSD', entry_price=1.1000, lot=5.0, timestamp='2026-03-04')
  
  # Try to open GBP position
  is_allowed, reason = rm.check_correlation_filter('GBPUSD')
  # Calculates: correlation = 0.75 > threshold 0.7
  # Returns: (False, "Correlation filter: GBPUSD positive correlated with EURUSD")

CORRELATION LEVELS:
  ρ < 0.3:        Uncorrelated (good diversification)
  0.3 ≤ ρ < 0.7:  Moderate correlation (acceptable)
  ρ ≥ 0.7:        High correlation (BLOCK - same bet twice)
  ρ < -0.5:       Negative correlation (hedge-like, often OK)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

CONTROL #5: EQUITY-BASED TRADE SUSPENSION
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

WHAT IT DOES:
  • Monitors total account equity against initial capital
  • Halts trading if equity falls below threshold (default: 90% of initial)
  • Prevents over-leveraging into margin calls

WHY IT PROTECTS CAPITAL:
  ✓ Margin Call Prevention
    → Equity drops 50% = forced liquidation at worst prices
    → Suspension at 10% drawdown ensures margin cushion
    → Example: $100k account, suspension at $90k, margin call at $50k

  ✓ Regime Failure Detection
    → If strategy loses 10% of equity = something is very wrong
    → Market regime changed, model broke, or trader made mistakes
    → Sitting out forces re-evaluation; prevents death spiral

  ✓ Psychological Halt
    → Watching equity crater = emotional trading becomes inevitable
    → Forced stop removes human element during worst times
    → "Sit and wait" is often the best trade

  ✓ Bounded Loss Profile
    → Max loss = 10% (configurable) regardless of market chaos
    → Black swan events contained; portfolio survives

USAGE IN CODE:
  rm = RiskManager(initial_equity=100000, equity_suspension_pct=10.0)
  
  # Check current equity
  current_equity = 89000  # Down 11%
  is_allowed, reason = rm.check_equity_suspension(current_equity)
  # Returns: (False, "Equity suspension ACTIVE: $89000 < $90000")
  
  if not is_allowed:
      print("HALT: Equity fallen too far; suspend all trading")
      exit()

THRESHOLD CALCULATION:
  suspension_level = initial_equity × (1 - equity_suspension_pct / 100)
  
  Example 1: $100k account, 10% threshold
    → suspension_level = $100,000 × (1 - 0.10) = $90,000
    → Suspend when equity < $90,000
  
  Example 2: $50k account, 5% threshold (tighter)
    → suspension_level = $50,000 × (1 - 0.05) = $47,500
    → Suspend when equity < $47,500

EQUITY SUSPENSION LEVELS:
  5%:   Ultra-tight (aggressive stop)
  10%:  Moderate (standard)
  15%:  Loose (more room for drawdown)
  25%:  Very loose (last resort)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

INTEGRATED APPROVAL SYSTEM
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

The pre_trade_approval() method runs ALL 5 controls simultaneously:

USAGE:
  rm = RiskManager(
      initial_equity=100000,
      max_daily_loss_pct=2.0,
      max_concurrent_positions=3,
      equity_suspension_pct=10.0,
      correlation_threshold=0.7,
      reference_atr=50.0
  )
  
  # Check if trade is allowed
  approved, adjusted_lot, details = rm.pre_trade_approval(
      proposed_symbol='XAUUSD',
      current_atr=75.0,
      base_lot=1.0,
      current_balance=99500,
      current_equity=99500
  )
  
  if approved:
      print(f"✓ TRADE APPROVED | Use lot: {adjusted_lot}")
      execute_trade('XAUUSD', adjusted_lot, signal)
  else:
      print("✗ TRADE REJECTED")
      for control, result in details['checks'].items():
          if not result.get('approved', True):
              print(f"  Blocked by: {control}")

RETURN VALUES:
  - approved (bool): True if ALL 5 controls pass
  - adjusted_lot (float): ATR-adjusted position size (if approved)
  - details (dict): Detailed results from each control

BEHAVIOR:
  ✓ ALL-OR-NOTHING: If ANY control fails, trade is rejected
  ✓ Independent Checks: Each control can reject independently
  ✓ Detailed Reporting: Each check explains why it approved/rejected

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

INTEGRATION INTO TRADING STRATEGIES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

PATTERN 1: Paper Trading with Risk Manager

  def run_paper_trading_safe(symbol, csv_file, initial_balance=1000):
      rm = RiskManager(
          initial_equity=initial_balance,
          max_daily_loss_pct=2.0,
          max_concurrent_positions=3,
          equity_suspension_pct=10.0
      )
      
      balance = initial_balance
      df = pd.read_csv(csv_file)
      
      for idx, row in df.iterrows():
          price = row['close']
          signal = generate_signal(row)  # Your signal logic
          atr = calculate_atr(df, idx, period=14)
          
          # PRE-APPROVAL: Check all 5 controls
          approved, adjusted_lot, details = rm.pre_trade_approval(
              proposed_symbol=symbol,
              current_atr=atr,
              base_lot=1.0,
              current_balance=balance,
              current_equity=balance
          )
          
          if approved and signal != 'HOLD':
              # Can trade with confidence
              entry_price = price + (0.03 if signal == 'BUY' else -0.03)  # Spread
              exit_price = row['next_close']
              pnl = calculate_pnl(entry_price, exit_price, signal, adjusted_lot)
              balance += pnl
              
              rm.add_position(symbol, entry_price, adjusted_lot, row['timestamp'])
          elif signal != 'HOLD':
              print(f"Trade rejected: {details['checks']}")

PATTERN 2: Live Trading Gateway

  def send_order_gated(symbol, base_lot, signal, current_atr, current_balance, current_equity):
      rm = get_risk_manager()  # Singleton instance
      
      approved, adjusted_lot, details = rm.pre_trade_approval(
          proposed_symbol=symbol,
          current_atr=current_atr,
          base_lot=base_lot,
          current_balance=current_balance,
          current_equity=current_equity
      )
      
      if not approved:
          logging.warning(f"Order blocked by risk controls: {details}")
          return None
      
      # All checks passed; safe to send order
      order_result = mt5.order_send(...)
      if order_result.retcode == mt5.TRADE_RETCODE_DONE:
          rm.add_position(symbol, order_result.price, adjusted_lot, datetime.now().isoformat())
      
      return order_result

PATTERN 3: Daily Reset + Monitoring

  def daily_trading_loop(symbol, csv_file):
      rm = RiskManager(initial_equity=100000)
      
      for day in trading_days:
          # Reset daily stats at market open
          rm.daily_reset_date = day
          rm.daily_start_equity = get_account_equity()
          
          for each_trade in day_trades:
              # Check controls before every trade
              ok, adjusted_lot, details = rm.pre_trade_approval(...)
              
              if not ok:
                  print(f"[{day}] Trading halted: {details}")
                  break_for_day()
              
              execute_trade(adjusted_lot)
          
          # Print end-of-day report
          rm.print_status()

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

TYPICAL PRODUCTION SETTING
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Conservative Account ($100k, Risk-Averse Trader):
  max_daily_loss_pct = 1.0        # Very tight daily limit
  max_concurrent_positions = 2    # Few positions
  equity_suspension_pct = 5.0     # Early stop
  correlation_threshold = 0.6     # Strict correlation limit
  reference_atr = 50.0

Moderate Account ($100k, Balanced Trader):
  max_daily_loss_pct = 2.0
  max_concurrent_positions = 3
  equity_suspension_pct = 10.0
  correlation_threshold = 0.7
  reference_atr = 50.0

Aggressive Account ($50k, High Risk Tolerance):
  max_daily_loss_pct = 5.0        # Larger daily swings OK
  max_concurrent_positions = 5    # More positions
  equity_suspension_pct = 15.0    # Late stop
  correlation_threshold = 0.8     # Relax correlation
  reference_atr = 50.0

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

SUMMARY: WHY EACH CONTROL PROTECTS CAPITAL
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

1. Daily Drawdown Kill Switch
   └─ Prevents revenge trading spiral; forces daily breaks
   └─ Typical blowup case: Trader loses 2%, adds risk, loses 8% more
   └─ Control impact: Limits daily loss to predictable amount

2. Max Concurrent Positions
   └─ Prevents concentration disasters; limits exposure count
   └─ Typical blowup case: 10 correlated positions all move against trader
   └─ Control impact: Bounded loss; manageable risk profile

3. ATR Volatility Sizing
   └─ Keeps expected loss constant; adapts to market regime
   └─ Typical blowup case: Trade normal sized in extreme volatility
   └─ Control impact: Smaller positions exactly when market is dangerous

4. Correlation Filter
   └─ Breaks illusion of diversification; prevents duplicate bets
   └─ Typical blowup case: Trade 5 pairs, all move together on crisis
   └─ Control impact: True portfolio diversification, less systemic risk

5. Equity Suspension
   └─ Forced halt prevents death spiral; preserves capital for recovery
   └─ Typical blowup case: -10% drawdown → emotional trading → -50% blowup
   └─ Control impact: Taps brakes before psychological doom spiral

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""
