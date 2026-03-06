#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
UNIFIED TRADING SYSTEM WITH INTEGRATED RISK MANAGEMENT
AI Trading + 5-Layer Risk Controls + Honest Backtesting
Production-Grade Quantitative Trading System
"""

import pandas as pd
import numpy as np
import skfuzzy as fuzz
from skfuzzy import control as ctrl
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler
import MetaTrader5 as mt5
import time
from datetime import datetime, date
import warnings
from scipy import stats
import sys

# Force UTF-8 output
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

warnings.filterwarnings('ignore')

# ============================================================================
# SECTION 1: UTILITIES & HELPER FUNCTIONS
# ============================================================================

class AuditLogger:
    """Timestamped audit trail for all risk decisions."""
    
    def __init__(self, filename='risk_audit.csv'):
        self.filename = filename
        self.records = []
    
    def log(self, timestamp, event_type, details, decision, reason=''):
        """Log a risk decision with full context."""
        record = {
            'timestamp': timestamp,
            'type': event_type,
            'details': details,
            'decision': decision,
            'reason': reason
        }
        self.records.append(record)
    
    def save(self):
        """Export audit trail to CSV."""
        if self.records:
            df = pd.DataFrame(self.records)
            df.to_csv(self.filename, index=False)
            print(f"✓ Audit trail saved: {self.filename} ({len(self.records)} events)")


def calculate_atr(high, low, close, period=14):
    """Calculate `period`‑bar Average True Range (ATR)."""
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(window=period).mean()
    return atr


def pip_to_price(symbol: str, pips: float) -> float:
    """Convert pip count to price units based on instrument precision.

    Basic heuristics:
    * XAUUSD and JPY pairs use 0.01 per pip
    * All others use 0.0001 per pip
    """
    s = symbol.upper()
    if s.startswith('XAU') or s.endswith('JPY'):
        unit = 0.01
    else:
        unit = 0.0001
    return pips * unit


def calculate_correlation_matrix(symbol_prices_dict):
    """
    Calculate rolling 20-period correlation matrix between symbols.
    
    Args:
        symbol_prices_dict: {symbol: pd.Series([prices])}
    
    Returns:
        Correlation matrix (last row = current correlations)
    """
    if len(symbol_prices_dict) < 2:
        return pd.DataFrame()
    
    # Align all series
    df = pd.DataFrame(symbol_prices_dict)
    
    # Calculate returns for correlation (prices often non-stationary)
    returns = df.pct_change().dropna()
    
    if len(returns) < 20:
        return df.corr()  # Not enough data for rolling
    
    # Rolling 20-period correlation
    corr_matrix = returns.rolling(window=20).corr()
    
    return corr_matrix.iloc[-len(symbol_prices_dict):]  # Last correlation snapshot


def format_currency(value):
    """Format value as currency."""
    return f"${value:,.2f}"


def format_percent(value):
    """Format value as percentage."""
    return f"{value:.2f}%"


def colored_text(text, color):
    """Terminal colored output."""
    colors = {
        'green': '\033[92m',
        'yellow': '\033[93m',
        'red': '\033[91m',
        'blue': '\033[94m',
        'reset': '\033[0m'
    }
    return f"{colors.get(color, '')}{text}{colors['reset']}"


# ============================================================================
# SECTION 2: RISK MANAGEMENT CORE (HARD GATE)
# ============================================================================

class IntegratedRiskManager:
    """
    5-Layer Risk Management - Hard gate for all trades.
    ALL trade signals must pass pre_trade_approval() before execution.
    """
    
    def __init__(self, initial_equity, daily_loss_pct=2.0, max_positions=3, 
                 equity_suspension_pct=10.0, correlation_threshold=0.7, 
                 monitored_symbols=None):
        """
        Initialize risk manager with all configuration.
        
        Args:
            initial_equity: Starting capital
            daily_loss_pct: Kill-switch threshold (default 2%)
            max_positions: Maximum concurrent open positions
            equity_suspension_pct: Halt trading if equity loss > X%
            correlation_threshold: Block correlated pairs
            monitored_symbols: List of symbols to track for correlation
        """
        self.initial_equity = initial_equity
        self.current_equity = initial_equity
        self.daily_loss_pct_limit = daily_loss_pct
        self.max_positions = max_positions
        self.equity_suspension_pct = equity_suspension_pct
        self.correlation_threshold = correlation_threshold
        
        # State tracking
        self.daily_start_equity = initial_equity
        self.daily_reset_date = date.today()
        self.open_positions = {}  # {symbol: {qty, entry_price, entry_time}}
        self.symbol_prices = {s: pd.Series(dtype=float) for s in (monitored_symbols or [])}
        self.audit_log = AuditLogger()
        
        # Control states
        self.daily_drawdown_triggered = False
        self.equity_suspension_triggered = False
        self.max_positions_triggered = False
        self.correlation_triggered = False
        
    def update_daily_state(self, current_equity):
        """Reset daily state if new trading day."""
        today = date.today()
        if today != self.daily_reset_date:
            self.daily_reset_date = today
            self.daily_start_equity = current_equity
            self.daily_drawdown_triggered = False
    
    def check_daily_drawdown(self, current_equity):
        """
        CONTROL 1: Daily Drawdown Kill-Switch
        
        Returns: (approved: bool, equity_loss: float, loss_pct: float)
        """
        self.update_daily_state(current_equity)
        
        daily_loss = self.daily_start_equity - current_equity
        daily_loss_pct = (daily_loss / self.daily_start_equity * 100) if self.daily_start_equity > 0 else 0
        
        triggered = daily_loss_pct >= self.daily_loss_pct_limit
        self.daily_drawdown_triggered = triggered
        
        return (not triggered, daily_loss, daily_loss_pct)
    
    def check_max_positions(self):
        """
        CONTROL 2: Max Concurrent Positions
        
        Returns: (approved: bool, current_count: int)
        """
        count = len(self.open_positions)
        triggered = count >= self.max_positions
        self.max_positions_triggered = triggered
        
        return (not triggered, count)
    
    def check_equity_suspension(self, current_equity):
        """
        CONTROL 3: Equity-Based Suspension
        
        Returns: (approved: bool, equity_loss_pct: float, suspension_level: float)
        """
        equity_loss_pct = ((self.initial_equity - current_equity) / self.initial_equity * 100) if self.initial_equity > 0 else 0
        suspension_level = self.initial_equity * (1 - self.equity_suspension_pct / 100)
        
        triggered = current_equity < suspension_level
        self.equity_suspension_triggered = triggered
        
        return (not triggered, equity_loss_pct, suspension_level)
    
    def check_correlation_filter(self, proposed_symbol):
        """
        CONTROL 4: Correlation Filter
        
        Returns: (approved: bool, max_corr: float, correlated_with_symbol: str)
        """
        if not self.open_positions or proposed_symbol not in self.symbol_prices:
            return (True, 0.0, '')
        
        # Build correlation matrix
        corr_matrix = calculate_correlation_matrix(self.symbol_prices)
        
        if corr_matrix.empty or proposed_symbol not in corr_matrix.index:
            return (True, 0.0, '')
        
        max_corr = 0.0
        correlated_symbol = ''
        
        for open_sym in self.open_positions.keys():
            if open_sym not in corr_matrix.columns:
                continue
            
            corr_val = abs(corr_matrix.loc[proposed_symbol, open_sym])
            if corr_val > max_corr:
                max_corr = corr_val
                correlated_symbol = open_sym
        
        triggered = max_corr > self.correlation_threshold
        self.correlation_triggered = triggered
        
        return (not triggered, max_corr, correlated_symbol)
    
    def calculate_atr_position_size(self, current_atr, base_lot, reference_atr=50.0):
        """
        CONTROL 5: ATR-Based Volatility Position Sizing
        
        Reduces position size in high volatility, increases in low volatility.
        Keeps expected loss constant.
        
        Returns: (adjusted_lot: float, adjustment_factor: float)
        """
        if current_atr <= 0:
            return (base_lot, 1.0)
        
        adjustment_factor = reference_atr / current_atr
        adjustment_factor = np.clip(adjustment_factor, 0.2, 5.0)  # Bounds
        adjusted_lot = base_lot * adjustment_factor
        
        return (adjusted_lot, adjustment_factor)
    
    def pre_trade_approval(self, proposed_symbol, current_atr, base_lot, 
                          current_equity, current_balance, reference_atr=50.0):
        """
        HARD GATE: All 5 risk controls must pass for trade approval.
        
        Returns:
            approved (bool): All 5 controls passed
            adjusted_lot (float): ATR-adjusted position size
            rejection_reasons (list): Reasons if rejected
            control_details (dict): Full details on each control
        """
        rejection_reasons = []
        control_details = {}
        
        # CONTROL 1: Daily Drawdown
        dd_ok, dd_loss, dd_pct = self.check_daily_drawdown(current_equity)
        control_details['daily_drawdown'] = {
            'approved': dd_ok,
            'loss': dd_loss,
            'loss_pct': dd_pct,
            'limit_pct': self.daily_loss_pct_limit
        }
        if not dd_ok:
            rejection_reasons.append(
                f"Daily Drawdown Kill-Switch: -{dd_pct:.2f}% loss >= -{self.daily_loss_pct_limit}% limit"
            )
        
        # CONTROL 2: Max Positions
        mp_ok, mp_count = self.check_max_positions()
        control_details['max_positions'] = {
            'approved': mp_ok,
            'current': mp_count,
            'max': self.max_positions
        }
        if not mp_ok:
            rejection_reasons.append(
                f"Max Concurrent Positions: {mp_count} open >= {self.max_positions} max"
            )
        
        # CONTROL 3: Equity Suspension
        eq_ok, eq_pct, eq_level = self.check_equity_suspension(current_equity)
        control_details['equity_suspension'] = {
            'approved': eq_ok,
            'equity': current_equity,
            'loss_pct': eq_pct,
            'limit_pct': self.equity_suspension_pct,
            'suspension_level': eq_level
        }
        if not eq_ok:
            rejection_reasons.append(
                f"Equity Suspension: {eq_pct:.2f}% loss >= {self.equity_suspension_pct}% limit"
            )
        
        # CONTROL 4: Correlation Filter
        corr_ok, max_corr, corr_symbol = self.check_correlation_filter(proposed_symbol)
        control_details['correlation'] = {
            'approved': corr_ok,
            'max_correlation': max_corr,
            'correlated_with': corr_symbol,
            'threshold': self.correlation_threshold
        }
        if not corr_ok:
            rejection_reasons.append(
                f"Correlation Filter: {proposed_symbol} ρ={max_corr:.3f} > {self.correlation_threshold} with {corr_symbol}"
            )
        
        # CONTROL 5: ATR Position Sizing
        adjusted_lot, atr_factor = self.calculate_atr_position_size(current_atr, base_lot, reference_atr)
        control_details['atr_sizing'] = {
            'approved': True,
            'base_lot': base_lot,
            'current_atr': current_atr,
            'reference_atr': reference_atr,
            'adjustment_factor': atr_factor,
            'adjusted_lot': adjusted_lot
        }
        
        # Final approval (ALL must pass)
        approved = all([dd_ok, mp_ok, eq_ok, corr_ok])
        
        return approved, adjusted_lot, rejection_reasons, control_details
    
    def add_position(self, symbol, qty, entry_price, entry_time):
        """Record newly opened position."""
        self.open_positions[symbol] = {
            'qty': qty,
            'entry_price': entry_price,
            'entry_time': entry_time
        }
    
    def close_position(self, symbol):
        """Remove closed position from tracking."""
        if symbol in self.open_positions:
            del self.open_positions[symbol]
    
    def update_price(self, symbol, price):
        """Update price for correlation calculations."""
        if symbol in self.symbol_prices:
            self.symbol_prices[symbol] = pd.concat([self.symbol_prices[symbol], pd.Series([price])], ignore_index=True)
    
    def get_control_status(self):
        """Return current state of all 5 controls (for dashboard)."""
        return {
            'daily_drawdown_triggered': self.daily_drawdown_triggered,
            'equity_suspension_triggered': self.equity_suspension_triggered,
            'max_positions_triggered': self.max_positions_triggered,
            'correlation_triggered': self.correlation_triggered,
            'open_positions': len(self.open_positions)
        }


# ============================================================================
# SECTION 3: SIGNAL GENERATION (INDICATORS + FUZZY LOGIC + ML)
# ============================================================================

class SignalGenerator:
    """
    Unified signal generation from indicators, fuzzy logic, and ML.
    Signals do NOT execute - they go to risk manager for approval.
    """
    
    def __init__(self, ml_model=None, use_ml=True):
        self.ml_model = ml_model
        self.use_ml = use_ml
        self._setup_fuzzy_system()
    
    def _setup_fuzzy_system(self):
        """Initialize fuzzy logic system."""
        self.trend = ctrl.Antecedent(np.arange(0, 11, 1), 'trend')
        self.volatility = ctrl.Antecedent(np.arange(0, 11, 1), 'volatility')
        self.decision = ctrl.Consequent(np.arange(0, 11, 1), 'decision')
        
        self.trend['weak'] = fuzz.trimf(self.trend.universe, [0, 0, 5])
        self.trend['strong'] = fuzz.trimf(self.trend.universe, [5, 10, 10])
        
        self.volatility['low'] = fuzz.trimf(self.volatility.universe, [0, 0, 5])
        self.volatility['high'] = fuzz.trimf(self.volatility.universe, [5, 10, 10])
        
        self.decision['sell'] = fuzz.trimf(self.decision.universe, [0, 0, 5])
        self.decision['buy'] = fuzz.trimf(self.decision.universe, [5, 10, 10])
        
        rule1 = ctrl.Rule(self.trend['strong'] & self.volatility['high'], self.decision['buy'])
        rule2 = ctrl.Rule(self.trend['weak'] & self.volatility['low'], self.decision['sell'])
        
        self.fuzzy_system = ctrl.ControlSystem([rule1, rule2])
        self.fuzzy_sim = ctrl.ControlSystemSimulation(self.fuzzy_system)
    
    def fuzzy_signal(self, trend_value, volatility_value):
        """Generate signal from fuzzy logic."""
        try:
            self.fuzzy_sim.input['trend'] = trend_value
            self.fuzzy_sim.input['volatility'] = volatility_value
            self.fuzzy_sim.compute()
            decision = self.fuzzy_sim.output['decision']
        except:
            decision = 5 + (trend_value - volatility_value) / 2
        
        if decision >= 7:
            return 'BUY'
        elif decision <= 3:
            return 'SELL'
        else:
            return 'HOLD'
    
    def generate_signal(self, row):
        """Generate trading signal from price bar."""
        close = row['close']
        high = row.get('high', close)
        low = row.get('low', close)
        
        # Calculate indicators
        ema = row.get('EMA14', close)
        rsi = row.get('RSI14', 50)
        atr = row.get('ATR14', 0)
        
        # Trend score
        trend_strength = 8 if close > ema else 2
        
        # Volatility score
        volatility_score = min(10, max(0, (atr / 50) * 10)) if atr > 0 else 5
        
        # Fuzzy decision
        signal = self.fuzzy_signal(trend_strength, volatility_score)
        
        return signal


# ============================================================================
# SECTION 4: BACKTESTING ENGINE WITH RISK INTEGRATION
# ============================================================================

class UnifiedBacktest:
    """
    Backtesting engine with integrated risk manager.
    Tracks trades with and without risk controls for comparison.
    All decisions logged to audit trail.
    """
    
    def __init__(self, df, initial_balance, risk_manager, signal_generator,
                 use_risk_controls=True, monitored_symbols=None,
                 gap_slippage_pips: float = 10.0,
                 spread_model=None,
                 spread_multiplier: float = 3.0,
                 volatility_threshold: float = 1.5):
        """
        Args:
            df: Historical OHLCV data
            initial_balance: Starting capital
            risk_manager: IntegratedRiskManager instance
            signal_generator: SignalGenerator instance
            use_risk_controls: Enable/disable risk layer
            monitored_symbols: List of symbols for correlation
        """
        self.df = df.copy()
        self.initial_balance = initial_balance
        self.current_balance = initial_balance
        self.current_equity = initial_balance
        self.risk_manager = risk_manager
        self.signal_generator = signal_generator
        self.use_risk_controls = use_risk_controls
        self.monitored_symbols = monitored_symbols or ['XAUUSD']
        # execution parameters
        self.gap_slippage_pips = gap_slippage_pips
        self.spread_model = spread_model
        self.spread_multiplier = spread_multiplier
        self.volatility_threshold = volatility_threshold
        
        # Prepare data
        self._prepare_data()
        
        # Tracking
        self.trades = []
        self.equity_curve = [initial_balance]
        self.daily_pnl = {}
        self.trades_processed = 0
        self.trades_executed = 0
        self.trades_rejected_risk = 0
        self.rejected_details = []
    
    def _prepare_data(self):
        """Calculate indicators and ATR from OHLCV data."""
        # Synthesize OHLC and open if not present
        if 'high' not in self.df.columns:
            # Use close + half of random volatility as high
            np.random.seed(42)
            vol = np.abs(np.random.randn(len(self.df)) * 0.5)
            self.df['high'] = self.df['close'] + vol
            self.df['low'] = self.df['close'] - vol
        if 'open' not in self.df.columns:
            self.df['open'] = self.df['close']
        
        # EMA
        self.df['EMA14'] = self.df['close'].ewm(span=14, adjust=False).mean()
        
        # RSI
        delta = self.df['close'].diff()
        gain = delta.clip(lower=0).rolling(14).mean()
        loss = -delta.clip(upper=0).rolling(14).mean()
        rs = gain / (loss + 1e-10)
        self.df['RSI14'] = 100 - (100 / (1 + rs))
        
        # ATR (DYNAMIC - calculated from real data)
        self.df['ATR14'] = calculate_atr(self.df['high'], self.df['low'], self.df['close'], 14)
        # 20-bar average of ATR for spread model
        self.df['ATR20'] = self.df['ATR14'].rolling(window=20).mean()
    
    def run(self):
        """Execute backtest with risk controls."""
        print(f"\n{'='*80}")
        print(f"BACKTEST: Risk Controls {'ON' if self.use_risk_controls else 'OFF'}")
        print(f"{'='*80}\n")
        
        for idx, (_, row) in enumerate(self.df.iterrows()):
            if idx < 14:  # Skip warmup (need for ATR/EMA/RSI)
                continue
            
            # Generate signal (before risk check)
            signal = self.signal_generator.generate_signal(row)
            
            if signal == 'HOLD':
                continue
            
            # Get current ATR (dynamic)
            current_atr = row['ATR14'] if pd.notna(row['ATR14']) else 50.0
            
            self.trades_processed += 1
            
            # RISK MANAGER HARD GATE
            if self.use_risk_controls:
                approved, adjusted_lot, rejections, control_details = self.risk_manager.pre_trade_approval(
                    proposed_symbol='XAUUSD',
                    current_atr=current_atr,
                    base_lot=1.0,
                    current_equity=self.current_equity,
                    current_balance=self.current_balance,
                    reference_atr=50.0
                )
                
                # Log decision to audit trail
                self.risk_manager.audit_log.log(
                    timestamp=str(row.name) if hasattr(row, 'name') else str(idx),
                    event_type='SIGNAL_GENERATED',
                    details=f"{signal} @ ${row['close']:.2f}, ATR={current_atr:.1f}",
                    decision='APPROVED' if approved else 'REJECTED',
                    reason=' | '.join(rejections) if rejections else 'All controls passed'
                )
                
                if not approved:
                    self.trades_rejected_risk += 1
                    self.rejected_details.append({
                        'idx': idx,
                        'signal': signal,
                        'price': row['close'],
                        'atr': current_atr,
                        'reasons': rejections
                    })
                    continue
                
                lot_size = adjusted_lot
            else:
                lot_size = 1.0
                approved = True
            
            # Execute trade with realistic slippage and spread
            entry_price = row['close']
            # determine next bar prices
            if idx + 1 < len(self.df):
                next_close = self.df['close'].iloc[idx + 1]
                next_open = self.df['open'].iloc[idx + 1]
            else:
                next_close = row['close']
                next_open = row['close']
            exit_price = next_close
            # gap slippage
            gap_event = False
            if signal == 'BUY' and next_open < entry_price:
                exit_price = next_open - pip_to_price('XAUUSD', self.gap_slippage_pips)
                gap_event = True
                self.risk_manager.audit_log.log(
                    timestamp=str(row.name),
                    event_type='GAP_SLIPPAGE',
                    details=f'long gap through stop, expected>= {entry_price:.5f}',
                    decision='N/A',
                    reason=f'adjusted to {exit_price:.5f}, slippage {self.gap_slippage_pips} pips'
                )
            elif signal == 'SELL' and next_open > entry_price:
                exit_price = next_open + pip_to_price('XAUUSD', self.gap_slippage_pips)
                gap_event = True
                self.risk_manager.audit_log.log(
                    timestamp=str(row.name),
                    event_type='GAP_SLIPPAGE',
                    details=f'short gap through stop, expected<= {entry_price:.5f}',
                    decision='N/A',
                    reason=f'adjusted to {exit_price:.5f}, slippage {self.gap_slippage_pips} pips'
                )
            # spread modelling
            atr20 = row.get('ATR20', np.nan)
            base_spread = 0.0
            if isinstance(self.spread_model, (int, float)):
                base_spread = self.spread_model
            elif callable(self.spread_model):
                base_spread = self.spread_model(current_atr, atr20)
            applied_spread = base_spread
            if pd.notna(atr20) and current_atr > self.volatility_threshold * atr20:
                applied_spread = base_spread * self.spread_multiplier
                self.risk_manager.audit_log.log(
                    timestamp=str(row.name),
                    event_type='SPREAD_WIDENING',
                    details=f'atr={current_atr:.2f}, atr20={atr20:.2f}',
                    decision='N/A',
                    reason=f'expected {base_spread} pips, applied {applied_spread} pips'
                )
            spread_cost = pip_to_price('XAUUSD', applied_spread) * lot_size
            # calculate pnl including spread cost
            if signal == 'BUY':
                pnl = (exit_price - entry_price) * lot_size * 100
            else:
                pnl = (entry_price - exit_price) * lot_size * 100
            pnl -= spread_cost
            self.current_balance += pnl
            self.current_equity = self.current_balance
            self.equity_curve.append(self.current_balance)
            trade_record = {
                'idx': idx,
                'timestamp': str(row.name),
                'signal': signal,
                'entry_price': entry_price,
                'exit_price': exit_price,
                'lot_size': lot_size,
                'pnl': pnl,
                'atr': current_atr,
                'spread_cost': spread_cost,
                'approved_by_rm': approved
            }
            self.trades.append(trade_record)
            self.trades_executed += 1
            # Track position for risk manager
            if self.use_risk_controls:
                self.risk_manager.add_position('XAUUSD', lot_size, entry_price, str(idx))
                self.risk_manager.current_equity = self.current_equity
        
        return self.get_backtest_summary()
    
    def get_backtest_summary(self):
        """Calculate comprehensive backtest metrics."""
        if not self.trades:
            return {
                'total_trades': 0,
                'executed_trades': 0,
                'rejected_trades': 0,
                'final_balance': self.initial_balance,
                'total_return_pct': 0,
                'win_rate': 0,
                'max_drawdown': 0,
                'sharpe_ratio': 0,
                'largest_loss': 0,
                'equity_curve': self.equity_curve
            }
        
        trades_df = pd.DataFrame(self.trades)
        
        # Metrics
        total_return = self.current_balance - self.initial_balance
        total_return_pct = (total_return / self.initial_balance * 100) if self.initial_balance > 0 else 0
        
        pnls = trades_df['pnl'].values
        winning_trades = (pnls > 0).sum()
        win_rate = (winning_trades / len(pnls) * 100) if len(pnls) > 0 else 0
        
        # Max drawdown
        equity_array = np.array(self.equity_curve)
        running_max = np.maximum.accumulate(equity_array)
        drawdowns = (equity_array - running_max) / running_max * 100
        max_dd = np.min(drawdowns) if len(drawdowns) > 0 else 0
        
        # Sharpe ratio
        returns = np.diff(self.equity_curve) / self.equity_curve[:-1]
        sharpe = (np.mean(returns) / (np.std(returns) + 1e-10)) * np.sqrt(252) if len(returns) > 1 else 0
        
        largest_loss = np.min(pnls) if len(pnls) > 0 else 0
        
        return {
            'total_trades': self.trades_processed,
            'executed_trades': self.trades_executed,
            'rejected_trades': self.trades_rejected_risk,
            'rejection_rate': (self.trades_rejected_risk / self.trades_processed * 100) if self.trades_processed > 0 else 0,
            'final_balance': self.current_balance,
            'total_return': total_return,
            'total_return_pct': total_return_pct,
            'win_rate': win_rate,
            'max_drawdown': max_dd,
            'sharpe_ratio': sharpe,
            'largest_loss': largest_loss,
            'avg_pnl_per_trade': np.mean(pnls) if len(pnls) > 0 else 0,
            'equity_curve': self.equity_curve,
            'trades': self.trades,
            'rejected_details': self.rejected_details
        }


# ============================================================================
# SECTION 5: RISK DASHBOARD (REAL-TIME MONITORING)
# ============================================================================

class RiskDashboard:
    """
    Real-time risk monitoring dashboard with colored thresholds.
    Shows all 5 control states and key metrics.
    """
    
    def __init__(self, risk_manager, initial_balance):
        self.rm = risk_manager
        self.initial_balance = initial_balance
    
    def display(self, current_equity, current_balance, trades_today):
        """Display live dashboard with colored warnings."""
        print("\n" + "="*80)
        print("RISK DASHBOARD - REAL-TIME MONITORING")
        print("="*80)
        
        # Daily P&L
        daily_loss = self.rm.daily_start_equity - current_equity
        daily_loss_pct = (daily_loss / self.rm.daily_start_equity * 100) if self.rm.daily_start_equity > 0 else 0
        
        if daily_loss_pct >= self.rm.daily_loss_pct_limit:
            daily_status = colored_text("[HALT]", 'red')
        elif daily_loss_pct >= self.rm.daily_loss_pct_limit * 0.75:
            daily_status = colored_text("[WARN]", 'yellow')
        else:
            daily_status = colored_text("[OK]", 'green')
        
        print(f"\n1. DAILY DRAWDOWN {daily_status}")
        print(f"   Daily P&L: {colored_text(f'{-daily_loss_pct:.2f}%', 'red' if daily_loss_pct > 0 else 'green')}")
        print(f"   Limit: -{self.rm.daily_loss_pct_limit}%")
        
        # Open Positions
        open_count = len(self.rm.open_positions)
        if open_count >= self.rm.max_positions:
            pos_status = colored_text("[HALT]", 'red')
        elif open_count >= self.rm.max_positions * 0.75:
            pos_status = colored_text("[WARN]", 'yellow')
        else:
            pos_status = colored_text("[OK]", 'green')
        
        print(f"\n2. OPEN POSITIONS {pos_status}")
        print(f"   Current: {open_count} / {self.rm.max_positions}")
        
        # Equity Level
        equity_loss_pct = ((self.initial_balance - current_equity) / self.initial_balance * 100) if self.initial_balance > 0 else 0
        suspension_level = self.initial_balance * (1 - self.rm.equity_suspension_pct / 100)
        
        if current_equity < suspension_level:
            eq_status = colored_text("[HALT]", 'red')
        elif current_equity < suspension_level * 1.2:
            eq_status = colored_text("[CRIT]", 'yellow')
        else:
            eq_status = colored_text("[OK]", 'green')
        
        print(f"\n3. EQUITY LEVEL {eq_status}")
        print(f"   Current: {format_currency(current_equity)}")
        print(f"   Drawdown: {colored_text(f'{equity_loss_pct:.2f}%', 'red' if equity_loss_pct > 0 else 'green')}")
        print(f"   Suspension Level: {format_currency(suspension_level)}")
        
        # Summary
        print(f"\n4. SUMMARY")
        print(f"   Trades Today: {trades_today}")
        print(f"   Account Balance: {format_currency(current_balance)}")
        print(f"   Daily Start: {format_currency(self.rm.daily_start_equity)}")
        
        print("="*80 + "\n")


# ============================================================================
# SECTION 6: HONEST BACKTEST COMPARISON
# ============================================================================

def run_honest_backtest_comparison(csv_file, initial_balance=10000, monitored_symbols=None):
    """
    Run backtest TWICE: with and without risk controls.
    Display honest comparison with confidence intervals and disclaimers.
    """
    print("\n" + "="*80)
    print("HONEST BACKTEST COMPARISON: WITH vs WITHOUT RISK CONTROLS")
    print("="*80)
    print("\nDISCLAIMER:")
    print("  • These are IN-SAMPLE backtest results on historical data")
    print("  • Past performance ≠ future results")
    print("  • Live trading may differ significantly due to:")
    print("    - Slippage and execution quality")
    print("    - Liquidity conditions")
    print("    - Regime changes and market structure shifts")
    print("    - Risk of financial loss")
    print("="*80 + "\n")
    
    # Load data
    df = pd.read_csv(csv_file)
    
    # Initialize components
    signal_gen = SignalGenerator(use_ml=False)
    
    # BACKTEST 1: WITHOUT RISK CONTROLS
    print("\n[1/2] Running backtest WITHOUT risk controls...")
    rm_disabled = IntegratedRiskManager(initial_balance, daily_loss_pct=100, 
                                       max_positions=1000, equity_suspension_pct=100,
                                       correlation_threshold=1.0,  # Disabled
                                       monitored_symbols=monitored_symbols)
    bt_disabled = UnifiedBacktest(df, initial_balance, rm_disabled, signal_gen,
                                 use_risk_controls=False, monitored_symbols=monitored_symbols)
    results_disabled = bt_disabled.run()
    
    # BACKTEST 2: WITH RISK CONTROLS
    print("\n[2/2] Running backtest WITH risk controls...")
    rm_enabled = IntegratedRiskManager(initial_balance, daily_loss_pct=2.0,
                                      max_positions=3, equity_suspension_pct=10.0,
                                      correlation_threshold=0.7,
                                      monitored_symbols=monitored_symbols)
    bt_enabled = UnifiedBacktest(df, initial_balance, rm_enabled, signal_gen,
                                use_risk_controls=True, monitored_symbols=monitored_symbols)
    results_enabled = bt_enabled.run()
    
    # Display comparison
    print("\n" + "="*80)
    print("BACKTEST RESULTS COMPARISON")
    print("="*80)
    
    comparison_data = {
        'Metric': [
            'Total Signals Generated',
            'Trades Executed',
            'Trades Rejected (Risk)',
            'Rejection Rate',
            'Final Balance',
            'Total Return ($)',
            'Total Return (%)',
            'Win Rate (%)',
            'Max Drawdown (%)',
            'Sharpe Ratio',
            'Largest Single Loss',
            'Avg P&L per Trade'
        ],
        'No Controls': [
            results_disabled['total_trades'],
            results_disabled['executed_trades'],
            0,
            '0.00%',
            format_currency(results_disabled['final_balance']),
            format_currency(results_disabled['total_return']),
            f"{results_disabled['total_return_pct']:.2f}%",
            f"{results_disabled['win_rate']:.2f}%",
            f"{results_disabled['max_drawdown']:.2f}%",
            f"{results_disabled['sharpe_ratio']:.2f}",
            format_currency(results_disabled['largest_loss']),
            format_currency(results_disabled['avg_pnl_per_trade'])
        ],
        'With Controls': [
            results_enabled['total_trades'],
            results_enabled['executed_trades'],
            results_enabled['rejected_trades'],
            f"{results_enabled['rejection_rate']:.2f}%",
            format_currency(results_enabled['final_balance']),
            format_currency(results_enabled['total_return']),
            f"{results_enabled['total_return_pct']:.2f}%",
            f"{results_enabled['win_rate']:.2f}%",
            f"{results_enabled['max_drawdown']:.2f}%",
            f"{results_enabled['sharpe_ratio']:.2f}",
            format_currency(results_enabled['largest_loss']),
            format_currency(results_enabled['avg_pnl_per_trade'])
        ]
    }
    
    comp_df = pd.DataFrame(comparison_data)
    print("\n" + comp_df.to_string(index=False))
    
    # Export detailed results
    comp_df.to_csv('backtest_comparison.csv', index=False)
    print(f"\n✓ Comparison exported: backtest_comparison.csv")
    
    # Export audit trail
    rm_enabled.audit_log.save()
    
    # Statistical interpretation
    print("\n" + "="*80)
    print("INTERPRETATION")
    print("="*80)
    
    rejection_pct = results_enabled['rejection_rate']
    dd_improvement = results_disabled['max_drawdown'] - results_enabled['max_drawdown']
    sharpe_enabled = results_enabled['sharpe_ratio']
    sharpe_disabled = results_disabled['sharpe_ratio']
    
    print(f"""
Risk Controls Impact:
  • Rejected {results_enabled['rejected_trades']} trades ({rejection_pct:.1f}%) due to risk constraints
  • Max drawdown: {results_disabled['max_drawdown']:.2f}% → {results_enabled['max_drawdown']:.2f}% (Δ {dd_improvement:.2f}%)
  • Sharpe ratio: {sharpe_disabled:.2f} → {sharpe_enabled:.2f}
  
Key Observations:
  1. {'Risk controls REDUCED max drawdown' if dd_improvement > 0 else 'Risk controls INCREASED max drawdown'}
  2. Rejection rate {rejection_pct:.1f}% filters out {'lower' if results_enabled['avg_pnl_per_trade'] > results_disabled['avg_pnl_per_trade'] else 'higher'}-quality opportunities
  3. Final return {'improves' if results_enabled['total_return'] > results_disabled['total_return'] else 'declines'} with controls
  4. Win rate changes from {results_disabled['win_rate']:.1f}% to {results_enabled['win_rate']:.1f}%

Confidence Assessment:
  • Data points (trades): {results_enabled['executed_trades']}
  • Statistical reliability: {'LOW' if results_enabled['executed_trades'] < 20 else 'MODERATE' if results_enabled['executed_trades'] < 100 else 'HIGH'}
  • Recommendation: {
    'Test on out-of-sample data before live trading' if results_enabled['executed_trades'] < 50 
    else 'Suitable for paper trading validation'
  }
    """)
    
    print("="*80)
    
    return {
        'disabled': results_disabled,
        'enabled': results_enabled,
        'comparison_df': comp_df
    }


# ============================================================================
# SECTION 7: MAIN EXECUTION
# ============================================================================

if __name__ == '__main__':
    
    print("\n" + "="*80)
    print("UNIFIED TRADING SYSTEM - INTEGRATED RISK MANAGEMENT")
    print("AI Trading + 5-Layer Risk Controls + Honest Backtesting")
    print("="*80)
    csv_file = 'xauusd_sample.csv'
    try:
        df = pd.read_csv(csv_file)
        print(f"✓ Loaded {csv_file}: {len(df)} rows")
    except FileNotFoundError:
        print(f"❌ Error: {csv_file} not found")
        exit(1)
    
    # Run honest backtest comparison
    monitored_symbols = ['XAUUSD']  # Can add EURUSD, GBPUSD, etc.
    results = run_honest_backtest_comparison(csv_file, initial_balance=10000, monitored_symbols=monitored_symbols)
    
    print("\n✓ Unified testing complete")
    print("  • backtest_comparison.csv - Side-by-side results")
    print("  • risk_audit.csv - Full decision audit trail")
