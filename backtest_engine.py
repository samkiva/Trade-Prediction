import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
from datetime import datetime

class BacktestEngine:
    """
    Advanced backtesting engine with spreads, slippage, commissions, 
    equity tracking, and performance metrics.
    """
    
    def __init__(self,
                 initial_balance: float = 1000.0,
                 spread_pips: float = 3.0,  # XAUUSD typical spread
                 slippage_range: Tuple[float, float] = (-0.5, 0.5),  # pips
                 commission_pct: float = 0.01,  # % of trade value
                 pip_size: float = 0.01):
        self.initial_balance = initial_balance
        self.balance = initial_balance
        self.spread_pips = spread_pips
        self.slippage_range = slippage_range
        self.commission_pct = commission_pct
        self.pip_size = pip_size
        
        # tracking
        self.trades: List[Dict] = []
        self.equity_curve: List[float] = [initial_balance]
        self.timestamps: List[str] = [datetime.now().isoformat()]
        
    def calculate_entry_price_with_costs(self, price: float, signal: str) -> float:
        """
        Calculate actual entry price after spread and slippage.
        For BUY: price + spread + slippage (adverse)
        For SELL: price - spread - slippage (adverse)
        """
        spread_cost = self.spread_pips * self.pip_size
        slippage = np.random.uniform(self.slippage_range[0], self.slippage_range[1]) * self.pip_size
        
        if signal == "BUY":
            return price + spread_cost + slippage
        else:  # SELL
            return price - spread_cost - slippage
    
    def calculate_exit_price_with_costs(self, price: float, signal: str) -> float:
        """
        Calculate actual exit price after spread and slippage.
        For BUY exit: price - spread + slippage (can be favorable/unfavorable)
        For SELL exit: price + spread - slippage
        """
        spread_cost = self.spread_pips * self.pip_size
        slippage = np.random.uniform(self.slippage_range[0], self.slippage_range[1]) * self.pip_size
        
        if signal == "BUY":
            return price - spread_cost + slippage
        else:  # SELL
            return price + spread_cost - slippage
    
    def calculate_commission(self, entry_price: float, lot_size: float) -> float:
        """
        Calculate commission (round-trip: entry + exit).
        Simplified as % of notional value.
        """
        notional = entry_price * lot_size
        return (notional * self.commission_pct / 100) * 2  # 2 for round-trip
    
    def log_trade(self,
                  timestamp: str,
                  signal: str,
                  entry_price: float,
                  exit_price: float,
                  lot_size: float,
                  sl: float,
                  tp: float,
                  profit_loss: float) -> None:
        """Log a single trade with all metadata."""
        trade = {
            'timestamp': timestamp,
            'signal': signal,
            'entry_price': entry_price,
            'exit_price': exit_price,
            'lot_size': lot_size,
            'sl': sl,
            'tp': tp,
            'profit_loss': profit_loss,
            'return_pct': (profit_loss / (entry_price * lot_size) * 100) if entry_price > 0 else 0
        }
        self.trades.append(trade)
    
    def execute_trade(self,
                      timestamp: str,
                      signal: str,
                      current_price: float,
                      next_price: float,
                      lot_size: float,
                      sl: float,
                      tp: float) -> Tuple[float, float]:
        """
        Execute a trade with realistic costs.
        Returns: (profit_loss, balance_after)
        """
        # entry with costs
        entry_price_actual = self.calculate_entry_price_with_costs(current_price, signal)
        # exit with costs
        exit_price_actual = self.calculate_exit_price_with_costs(next_price, signal)
        # commission
        commission = self.calculate_commission(entry_price_actual, lot_size)
        
        # P&L calculation
        if signal == "BUY":
            pnl_before_commission = (exit_price_actual - entry_price_actual) * lot_size
        else:  # SELL
            pnl_before_commission = (entry_price_actual - exit_price_actual) * lot_size
        
        pnl_after_commission = pnl_before_commission - commission
        self.balance += pnl_after_commission
        
        # Log the trade
        self.log_trade(timestamp, signal, entry_price_actual, exit_price_actual, 
                      lot_size, sl, tp, pnl_after_commission)
        
        # Update equity curve
        self.equity_curve.append(self.balance)
        self.timestamps.append(timestamp)
        
        return pnl_after_commission, self.balance
    
    def get_trades_df(self) -> pd.DataFrame:
        """Return all trades as DataFrame."""
        return pd.DataFrame(self.trades) if self.trades else pd.DataFrame()
    
    def get_equity_curve(self) -> pd.Series:
        """Return equity curve as Series."""
        return pd.Series(self.equity_curve, index=self.timestamps)
    
    # ========== PERFORMANCE METRICS ==========
    
    def sharpe_ratio(self, periods_per_year: int = 252, risk_free_rate: float = 0.02) -> float:
        """
        Sharpe ratio: (return - risk_free_rate) / volatility
        """
        if len(self.trades) < 2:
            return 0.0
        returns = np.array([t['return_pct'] for t in self.trades])
        mean_ret = np.mean(returns)
        std_ret = np.std(returns, ddof=1)
        if std_ret == 0:
            return 0.0
        return ((mean_ret - risk_free_rate) / std_ret) * np.sqrt(periods_per_year)
    
    def sortino_ratio(self, periods_per_year: int = 252, risk_free_rate: float = 0.02) -> float:
        """
        Sortino ratio: (return - risk_free_rate) / downside_volatility
        Only considers downside deviation.
        """
        if len(self.trades) < 2:
            return 0.0
        returns = np.array([t['return_pct'] for t in self.trades])
        mean_ret = np.mean(returns)
        downside_devs = returns[returns < 0]
        if len(downside_devs) == 0:
            return float('inf') if mean_ret > risk_free_rate else 0.0
        downside_vol = np.std(downside_devs, ddof=1)
        if downside_vol == 0:
            return 0.0
        return ((mean_ret - risk_free_rate) / downside_vol) * np.sqrt(periods_per_year)
    
    def max_drawdown(self) -> float:
        """
        Maximum drawdown: largest peak-to-trough loss.
        Returns as percentage.
        """
        if len(self.equity_curve) < 2:
            return 0.0
        equity = np.array(self.equity_curve)
        running_max = np.maximum.accumulate(equity)
        drawdown = (equity - running_max) / running_max
        return np.min(drawdown) * 100
    
    def total_return_pct(self) -> float:
        """Total return as percentage."""
        if self.initial_balance == 0:
            return 0.0
        return ((self.balance - self.initial_balance) / self.initial_balance) * 100
    
    def win_rate(self) -> float:
        """Percentage of profitable trades."""
        if len(self.trades) == 0:
            return 0.0
        wins = sum(1 for t in self.trades if t['profit_loss'] > 0)
        return (wins / len(self.trades)) * 100
    
    def profit_factor(self) -> float:
        """Gross profit / Gross loss."""
        if len(self.trades) == 0:
            return 0.0
        gains = sum(t['profit_loss'] for t in self.trades if t['profit_loss'] > 0)
        losses = abs(sum(t['profit_loss'] for t in self.trades if t['profit_loss'] < 0))
        if losses == 0:
            return gains if gains > 0 else 0.0
        return gains / losses
    
    def benchmark_buy_and_hold(self, initial_price: float, final_price: float) -> tuple[float, float, float]:
        """
        Compare strategy return vs. buy-and-hold.
        Returns strategy return %, benchmark return %, outperformance %.
        """
        benchmark_ret = ((final_price - initial_price) / initial_price) * 100
        strategy_ret = self.total_return_pct()
        outperformance = strategy_ret - benchmark_ret
        return strategy_ret, benchmark_ret, outperformance
    
    def monte_carlo_reshuffle(self, n_simulations: int = 100) -> Dict:
        """
        Monte Carlo: reshuffle trade returns and recompute metrics.
        Returns distribution of outcomes (mean, std, min, max Sharpe, returns).
        """
        if len(self.trades) < 2:
            return {'error': 'Not enough trades for Monte Carlo'}
        
        trade_pnls = np.array([t['profit_loss'] for t in self.trades])
        sharpes = []
        returns = []
        max_dds = []
        
        for _ in range(n_simulations):
            reshuffled_pnls = np.random.permutation(trade_pnls)
            cumulative = np.cumsum(reshuffled_pnls)
            equity = self.initial_balance + cumulative
            
            # Sharpe
            pct_rets = (np.diff(equity) / equity[:-1]) * 100
            if len(pct_rets) > 0 and np.std(pct_rets) > 0:
                sharpe = np.mean(pct_rets) / np.std(pct_rets) * np.sqrt(252)
                sharpes.append(sharpe)
            
            # Total return
            if equity[-1] > self.initial_balance or equity[-1] < self.initial_balance:
                ret = ((equity[-1] - self.initial_balance) / self.initial_balance) * 100
                returns.append(ret)
            
            # Max DD
            running_max = np.maximum.accumulate(equity)
            dd = (equity - running_max) / running_max
            max_dds.append(np.min(dd) * 100)
        
        return {
            'sharpe_mean': np.mean(sharpes),
            'sharpe_std': np.std(sharpes),
            'sharpe_min': np.min(sharpes),
            'sharpe_max': np.max(sharpes),
            'return_mean': np.mean(returns),
            'return_std': np.std(returns),
            'return_min': np.min(returns),
            'return_max': np.max(returns),
            'max_dd_mean': np.mean(max_dds),
            'max_dd_min': np.min(max_dds),
            'max_dd_max': np.max(max_dds)
        }
    
    def summary(self, initial_price: float | None = None, final_price: float | None = None) -> Dict:
        """Return comprehensive summary of backtest results."""
        summary = {
            'initial_balance': self.initial_balance,
            'final_balance': self.balance,
            'total_return_pct': self.total_return_pct(),
            'num_trades': len(self.trades),
            'win_rate_pct': self.win_rate(),
            'profit_factor': self.profit_factor(),
            'sharpe_ratio': self.sharpe_ratio(),
            'sortino_ratio': self.sortino_ratio(),
            'max_drawdown_pct': self.max_drawdown()
        }
        
        if initial_price and final_price:
            strat_ret, bench_ret, outperfm = self.benchmark_buy_and_hold(initial_price, final_price)
            summary['benchmark_return_pct'] = bench_ret
            summary['outperformance_pct'] = outperfm
        
        return summary
    
    def print_summary(self, initial_price: float | None = None, final_price: float | None = None):
        """Pretty-print backtest summary."""
        s = self.summary(initial_price, final_price)
        print("\n" + "="*70)
        print("BACKTEST SUMMARY (WITH REALISM MODELING)")
        print("="*70)
        print(f"Initial Balance:       ${s['initial_balance']:.2f}")
        print(f"Final Balance:         ${s['final_balance']:.2f}")
        print(f"Total Return:          {s['total_return_pct']:.2f}%")
        print(f"Total Trades:          {s['num_trades']}")
        print(f"Win Rate:              {s['win_rate_pct']:.2f}%")
        print(f"Profit Factor:         {s['profit_factor']:.2f}")
        print(f"Sharpe Ratio:          {s['sharpe_ratio']:.2f}")
        print(f"Sortino Ratio:         {s['sortino_ratio']:.2f}")
        print(f"Max Drawdown:          {s['max_drawdown_pct']:.2f}%")
        
        if 'benchmark_return_pct' in s:
            print(f"\nBenchmark (Buy-Hold):  {s['benchmark_return_pct']:.2f}%")
            print(f"Outperformance:        {s['outperformance_pct']:.2f}%")
        
        print("="*70 + "\n")
