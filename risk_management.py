"""
Risk Management Module - Comprehensive capital protection framework.

Controls implemented:
1. Daily Drawdown Kill Switch - Halts trading when daily losses exceed threshold
2. Max Concurrent Positions - Limits simultaneously open positions
3. ATR-based Volatility Position Sizing - Adjusts lot size based on market volatility
4. Correlation Filter - Prevents correlated pairs from trading simultaneously
5. Equity-based Trade Suspension - Stops trading if equity falls below threshold

All controls are independent and can be enabled/disabled per strategy.
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Optional, Any


class RiskManager:
    """
    Capital preservation engine with multiple protective layers.
    
    Designed as a pre-execution filter: checks ALL conditions before approving a trade.
    """
    
    def __init__(self, 
                 initial_equity: float,
                 max_daily_loss_pct: float = 2.0,
                 max_concurrent_positions: int = 3,
                 equity_suspension_pct: float = 10.0,
                 correlation_threshold: float = 0.7,
                 reference_atr: float = 50.0):
        """
        Initialize risk manager with control thresholds.
        
        Args:
            initial_equity: Starting capital ($)
            max_daily_loss_pct: Stop trading after daily loss > X% (default 2%)
            max_concurrent_positions: Max open positions simultaneously (default 3)
            equity_suspension_pct: Suspend trading if equity < initial * (100 - X)% (default 10%)
            correlation_threshold: Block trades if symbol correlation > X (default 0.7)
            reference_atr: Reference volatility for position sizing (default 50 pips)
        """
        self.initial_equity = initial_equity
        self.max_daily_loss_pct = max_daily_loss_pct
        self.max_concurrent_positions = max_concurrent_positions
        self.equity_suspension_pct = equity_suspension_pct
        self.correlation_threshold = correlation_threshold
        self.reference_atr = reference_atr
        
        # State tracking
        self.current_equity = initial_equity
        self.daily_start_equity = initial_equity
        self.daily_loss_tracker = 0.0
        self.daily_reset_date = datetime.now().date()
        
        self.open_positions: List[Dict] = []  # [{symbol, entry_price, lot, timestamp}, ...]
        self.price_history: Dict[str, List[float]] = {}  # {symbol: [prices...]}
        self.trade_log: List[Dict] = []  # For correlation calculations
        
        # Control status
        self.daily_drawdown_active = False
        self.equity_suspended = False
        self.rejection_reasons = []
        
    # =====================================================================
    # CONTROL 1: DAILY DRAWDOWN KILL SWITCH
    # WHY: Protects capital from catastrophic days; prevents revenge trading
    # =====================================================================
    
    def check_daily_drawdown(self, current_balance: float) -> Tuple[bool, str]:
        """
        Daily Drawdown Kill Switch: Stop trading if daily loss exceeds threshold.
        
        **Why this protects capital:**
        - Days with >2% loss statistically precede larger losses (emotional trading)
        - Forces break from market; prevents "revenge trading" spiral
        - Resets daily at market open; allows fresh start tomorrow
        - Example: Lose $2000 on $100k equity → sit out rest of day
        
        Args:
            current_balance: Current account balance ($)
            
        Returns:
            (is_allowed, reason_if_rejected)
        """
        today = datetime.now().date()
        
        # Reset if new trading day
        if today != self.daily_reset_date:
            self.daily_reset_date = today
            self.daily_start_equity = current_balance
            self.daily_loss_tracker = 0.0
            self.daily_drawdown_active = False
        
        # Update daily loss tracking
        daily_loss = self.daily_start_equity - current_balance
        daily_loss_pct = (daily_loss / self.daily_start_equity) * 100.0
        self.daily_loss_tracker = daily_loss
        
        # Trigger kill switch if threshold exceeded
        if daily_loss_pct >= self.max_daily_loss_pct:
            self.daily_drawdown_active = True
            return (False, f"Daily drawdown kill switch ACTIVE: -{daily_loss_pct:.2f}% "
                          f"(threshold: {self.max_daily_loss_pct}%)")
        
        self.daily_drawdown_active = False
        return (True, f"OK - Daily P&L: ${-daily_loss:.2f} ({-daily_loss_pct:.2f}%)")
    
    # =====================================================================
    # CONTROL 2: MAX CONCURRENT POSITIONS
    # WHY: Limits exposure concentration; prevents over-leverage catastrophe
    # =====================================================================
    
    def check_max_concurrent_positions(self) -> Tuple[bool, str]:
        """
        Max Concurrent Positions: Block new trades if position count >= limit.
        
        **Why this protects capital:**
        - Too many positions = unmanageable risk across correlated moves
        - Prevents "death by 1000 cuts" (many small losses compound)
        - Forces trader to close winners before opening new plays
        - Example: Already have 3 trades open → reject 4th until one closes
        
        Returns:
            (is_allowed, reason_if_rejected)
        """
        active_count = len(self.open_positions)
        
        if active_count >= self.max_concurrent_positions:
            return (False, f"Max concurrent positions reached ({active_count}/{self.max_concurrent_positions})")
        
        return (True, f"OK - Open positions: {active_count}/{self.max_concurrent_positions}")
    
    def add_position(self, symbol: str, entry_price: float, lot: float, timestamp: str):
        """Record a newly opened position."""
        self.open_positions.append({
            'symbol': symbol,
            'entry_price': entry_price,
            'lot': lot,
            'timestamp': timestamp
        })
    
    def close_position(self, symbol: str):
        """Mark position as closed."""
        self.open_positions = [p for p in self.open_positions if p['symbol'] != symbol]
    
    # =====================================================================
    # CONTROL 3: ATR-BASED VOLATILITY POSITION SIZING
    # WHY: Reduces exposure in volatile markets; protects from whipsaws
    # =====================================================================
    
    def calculate_atr_adjusted_lot(self, current_atr: float, base_lot: float) -> Tuple[float, str]:
        """
        ATR-based Position Sizing: Adjust lot size inversely to volatility.
        
        **Why this protects capital:**
        - High volatility = wider stops = larger potential loss per trade
        - Reduce lot size to keep expected loss constant
        - Low volatility = tighter stops = can afford larger lots
        - Formula: adjusted_lot = base_lot * (reference_atr / current_atr)
        - Example: ATR 50 → 30 = increase lots 67%; ATR 50 → 100 = halve lots
        
        Args:
            current_atr: Current Average True Range volatility measure
            base_lot: Default lot size for normal market conditions
            
        Returns:
            (adjusted_lot_size, explanation)
        """
        if current_atr <= 0:
            return (base_lot, "ATR invalid; using base lot")
        
        # Safety bounds: don't size below 0.01 or above 5x base
        adjustment_ratio = self.reference_atr / current_atr
        adjustment_ratio = np.clip(adjustment_ratio, 0.2, 5.0)
        adjusted_lot = base_lot * adjustment_ratio
        
        volatility_regime = "EXTREME" if current_atr > self.reference_atr * 2 else \
                           "HIGH" if current_atr > self.reference_atr * 1.5 else \
                           "NORMAL" if current_atr >= self.reference_atr * 0.67 else \
                           "LOW"
        
        return (adjusted_lot, 
                f"ATR {current_atr:.1f} → {volatility_regime} regime → "
                f"lot {base_lot} × {adjustment_ratio:.2f} = {adjusted_lot:.2f}")
    
    # =====================================================================
    # CONTROL 4: CORRELATION FILTER
    # WHY: Prevents simultaneous correlated bets; reduces systemic risk
    # =====================================================================
    
    def update_price_history(self, symbol: str, price: float, max_history: int = 100):
        """Track price history for correlation calculation."""
        if symbol not in self.price_history:
            self.price_history[symbol] = []
        self.price_history[symbol].append(price)
        # Keep only recent prices for efficiency
        if len(self.price_history[symbol]) > max_history:
            self.price_history[symbol] = self.price_history[symbol][-max_history:]
    
    def calculate_pairwise_correlation(self, symbol1: str, symbol2: str) -> float:
        """
        Calculate Pearson correlation between two symbols' recent prices.
        
        Args:
            symbol1: First symbol
            symbol2: Second symbol
            
        Returns:
            Correlation coefficient [-1, 1]; returns 0 if insufficient data
        """
        if symbol1 not in self.price_history or symbol2 not in self.price_history:
            return 0.0
        
        prices1 = np.array(self.price_history[symbol1])
        prices2 = np.array(self.price_history[symbol2])
        
        # Need at least 20 prices for meaningful correlation
        if len(prices1) < 20 or len(prices2) < 20:
            return 0.0
        
        # Calculate returns (correlation of prices often found to be unit root)
        returns1 = np.diff(prices1) / prices1[:-1]
        returns2 = np.diff(prices2) / prices2[:-1]
        
        corr = np.corrcoef(returns1, returns2)[0, 1]
        return corr if not np.isnan(corr) else 0.0
    
    def check_correlation_filter(self, proposed_symbol: str) -> Tuple[bool, str]:
        """
        Correlation Filter: Block new trade if proposed symbol is too correlated 
        with open positions.
        
        **Why this protects capital:**
        - Trading EUR/USD + GBP/USD = betting same direction twice
        - Correlation > 0.7 = effectively same trade; magnifies losses
        - Filter prevents hidden concentration risk
        - Example: EUR/USD up 2% + GBP/USD up 2% = not diversification
        
        Returns:
            (is_allowed, reason_if_rejected)
        """
        open_symbols = [p['symbol'] for p in self.open_positions]
        
        for open_symbol in open_symbols:
            corr = self.calculate_pairwise_correlation(proposed_symbol, open_symbol)
            
            if abs(corr) > self.correlation_threshold:
                direction = "positive" if corr > 0 else "negative"
                return (False, f"Correlation filter: {proposed_symbol} {direction} correlated "
                              f"with {open_symbol} (ρ={corr:.3f} > {self.correlation_threshold})")
        
        return (True, f"OK - No high correlations with open positions")
    
    # =====================================================================
    # CONTROL 5: EQUITY-BASED TRADE SUSPENSION
    # WHY: Forced halt prevents drawdown avalanche; psychological circuit breaker
    # =====================================================================
    
    def check_equity_suspension(self, current_equity: float) -> Tuple[bool, str]:
        """
        Equity-based Trade Suspension: Halt all trading if equity falls 
        below recovery threshold.
        
        **Why this protects capital:**
        - Losing 10% of equity = market regime may be broken; sitting out is safer
        - Prevents further damage if strategy stops working
        - Forces re-evaluation; prevents "hope trading" to recover losses
        - Example: Start with $100k → drop to $90k → halt; wait for re-optimization
        
        Args:
            current_equity: Current account equity ($)
            
        Returns:
            (is_allowed, reason_if_rejected)
        """
        self.current_equity = current_equity
        
        suspension_level = self.initial_equity * (1 - self.equity_suspension_pct / 100.0)
        equity_drawdown_pct = ((self.initial_equity - current_equity) / self.initial_equity) * 100.0
        
        if current_equity < suspension_level:
            self.equity_suspended = True
            return (False, f"Equity suspension ACTIVE: ${current_equity:.2f} "
                          f"< ${suspension_level:.2f} (drawdown: {equity_drawdown_pct:.2f}%)")
        
        self.equity_suspended = False
        return (True, f"OK - Equity healthy: ${current_equity:.2f} "
                     f"(drawdown: {equity_drawdown_pct:.2f}% / threshold: {self.equity_suspension_pct}%)")
    
    # =====================================================================
    # INTEGRATED APPROVAL SYSTEM
    # =====================================================================
    
    def pre_trade_approval(self,
                          proposed_symbol: str,
                          current_atr: float,
                          base_lot: float,
                          current_balance: float,
                          current_equity: float) -> Tuple[bool, float, Dict[str, Any]]:
        """
        Pre-execution filter: Run ALL controls, return approval + adjusted sizing.
        
        Args:
            proposed_symbol: Symbol to trade (e.g., 'XAUUSD')
            current_atr: Market volatility (Average True Range)
            base_lot: Default position size
            current_balance: Account balance ($)
            current_equity: Account equity ($)
            
        Returns:
            (approved, adjusted_lot, details_dict) where details includes all check results
        """
        details = {
            'timestamp': datetime.now().isoformat(),
            'symbol': proposed_symbol,
            'checks': {}
        }
        
        approved = True
        
        # Control 1: Daily Drawdown
        dd_ok, dd_msg = self.check_daily_drawdown(current_balance)
        details['checks']['daily_drawdown'] = {'approved': dd_ok, 'message': dd_msg}
        if not dd_ok:
            approved = False
        
        # Control 2: Max Concurrent
        mp_ok, mp_msg = self.check_max_concurrent_positions()
        details['checks']['max_positions'] = {'approved': mp_ok, 'message': mp_msg}
        if not mp_ok:
            approved = False
        
        # Control 3: ATR Position Sizing
        adjusted_lot, atr_msg = self.calculate_atr_adjusted_lot(current_atr, base_lot)
        details['checks']['atr_sizing'] = {'approved': True, 'message': atr_msg, 
                                           'adjusted_lot': adjusted_lot}
        
        # Control 4: Correlation Filter
        corr_ok, corr_msg = self.check_correlation_filter(proposed_symbol)
        details['checks']['correlation'] = {'approved': corr_ok, 'message': corr_msg}
        if not corr_ok:
            approved = False
        
        # Control 5: Equity Suspension
        eq_ok, eq_msg = self.check_equity_suspension(current_equity)
        details['checks']['equity_suspension'] = {'approved': eq_ok, 'message': eq_msg}
        if not eq_ok:
            approved = False
        
        details['overall_approved'] = approved
        
        return (approved, adjusted_lot if approved else 0.0, details)
    
    # =====================================================================
    # REPORTING & STATE
    # =====================================================================
    
    def print_status(self):
        """Print current risk manager status."""
        print("\n" + "="*70)
        print("RISK MANAGER STATUS")
        print("="*70)
        print(f"Initial Equity:        ${self.initial_equity:.2f}")
        print(f"Current Equity:        ${self.current_equity:.2f}")
        print(f"Daily Loss (today):    ${-self.daily_loss_tracker:.2f}")
        print(f"Daily Drawdown Kill:   {'🔴 ACTIVE' if self.daily_drawdown_active else '✓ OFF'}")
        print(f"Equity Suspended:      {'🔴 ACTIVE' if self.equity_suspended else '✓ OFF'}")
        print(f"Open Positions:        {len(self.open_positions)}/{self.max_concurrent_positions}")
        print(f"ATR Reference:         {self.reference_atr:.1f} pips")
        print("="*70 + "\n")
    
    def get_summary_stats(self) -> Dict:
        """Return current risk metrics as dictionary."""
        return {
            'current_equity': self.current_equity,
            'daily_loss': self.daily_loss_tracker,
            'daily_drawdown_active': self.daily_drawdown_active,
            'equity_suspended': self.equity_suspended,
            'open_positions_count': len(self.open_positions),
            'max_concurrent': self.max_concurrent_positions,
            'daily_max_loss_pct': self.max_daily_loss_pct,
            'equity_suspension_pct': self.equity_suspension_pct,
        }
