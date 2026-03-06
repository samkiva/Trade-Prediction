import pandas as pd
import numpy as np
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional

class TradeLogger:
    """Log every trade to CSV for audit and analysis."""
    
    def __init__(self, log_file: str = "trades.csv"):
        self.log_file = log_file
        self.trades: List[Dict] = []
        # if csv exists, load it
        if Path(log_file).exists():
            self.trades = pd.read_csv(log_file).to_dict('records')
    
    def log_trade(self, 
                  entry_price: float, 
                  exit_price: float,
                  signal: str,
                  lot_size: float,
                  profit_loss: float,
                  timestamp: str | None = None,
                  sl: float | None = None,
                  tp: float | None = None):
        """Log a single trade."""
        if timestamp is None:
            timestamp = datetime.now().isoformat()
        
        trade = {
            'timestamp': timestamp,
            'signal': signal,
            'entry_price': entry_price,
            'exit_price': exit_price,
            'lot_size': lot_size,
            'profit_loss': profit_loss,
            'sl': sl,
            'tp': tp,
            'return_pct': (profit_loss / (entry_price * lot_size)) * 100 if entry_price > 0 else 0
        }
        self.trades.append(trade)
        self._persist()
    
    def _persist(self):
        """Write trades to CSV."""
        if self.trades:
            df = pd.DataFrame(self.trades)
            df.to_csv(self.log_file, index=False)
    
    def get_trades(self) -> pd.DataFrame:
        """Return all trades as DataFrame."""
        return pd.DataFrame(self.trades) if self.trades else pd.DataFrame()


class PerformanceMetrics:
    """Compute trading performance metrics."""
    
    def __init__(self, trades_df: pd.DataFrame, initial_capital: float = 1000.0):
        self.trades = trades_df
        self.initial_capital = initial_capital
    
    def total_return(self) -> float:
        """Total P&L as percentage."""
        if self.trades.empty:
            return 0.0
        total_pnl = self.trades['profit_loss'].sum()
        return (total_pnl / self.initial_capital) * 100
    
    def win_rate(self) -> float:
        """Percentage of profitable trades."""
        if self.trades.empty:
            return 0.0
        winning = (self.trades['profit_loss'] > 0).sum()
        return (winning / len(self.trades)) * 100 if len(self.trades) > 0 else 0.0
    
    def profit_factor(self) -> float:
        """Ratio of gross profit to gross loss."""
        if self.trades.empty:
            return 0.0
        gains = self.trades[self.trades['profit_loss'] > 0]['profit_loss'].sum()
        losses = abs(self.trades[self.trades['profit_loss'] < 0]['profit_loss'].sum())
        return gains / losses if losses > 0 else (gains if gains > 0 else 0.0)
    
    def max_drawdown(self) -> float:
        """Maximum cumulative loss from peak."""
        if self.trades.empty:
            return 0.0
        cumsum = self.trades['profit_loss'].cumsum()
        running_max = cumsum.expanding().max()
        drawdown = cumsum - running_max
        return (drawdown.min() / self.initial_capital) * 100
    
    def avg_win(self) -> float:
        """Average profit per winning trade."""
        wins = self.trades[self.trades['profit_loss'] > 0]
        return wins['profit_loss'].mean() if len(wins) > 0 else 0.0
    
    def avg_loss(self) -> float:
        """Average loss per losing trade."""
        losses = self.trades[self.trades['profit_loss'] < 0]
        return losses['profit_loss'].mean() if len(losses) > 0 else 0.0
    
    def sharpe_ratio(self, periods_per_year: int = 252) -> float:
        """Sharpe ratio from trade returns."""
        if self.trades.empty or len(self.trades) < 2:
            return 0.0
        returns = np.asarray(self.trades['return_pct'].values)
        mean_ret = np.mean(returns)
        std_ret = np.std(returns, ddof=1)
        if std_ret == 0:
            return 0.0
        return (mean_ret / std_ret) * np.sqrt(periods_per_year)
    
    def consecutive_wins(self) -> int:
        """Max consecutive winning trades."""
        if self.trades.empty:
            return 0
        is_win = (self.trades['profit_loss'] > 0).astype(int)
        # count consecutive 1s
        streaks = is_win.groupby((is_win != is_win.shift()).cumsum()).sum()
        return streaks.max() if len(streaks) > 0 else 0
    
    def consecutive_losses(self) -> int:
        """Max consecutive losing trades."""
        if self.trades.empty:
            return 0
        is_loss = (self.trades['profit_loss'] < 0).astype(int)
        streaks = is_loss.groupby((is_loss != is_loss.shift()).cumsum()).sum()
        return streaks.max() if len(streaks) > 0 else 0
    
    def summary(self) -> Dict:
        """Return all metrics as a dict."""
        return {
            'total_trades': len(self.trades),
            'total_return_pct': self.total_return(),
            'win_rate_pct': self.win_rate(),
            'profit_factor': self.profit_factor(),
            'max_drawdown_pct': self.max_drawdown(),
            'avg_win': self.avg_win(),
            'avg_loss': self.avg_loss(),
            'sharpe_ratio': self.sharpe_ratio(),
            'consecutive_wins': self.consecutive_wins(),
            'consecutive_losses': self.consecutive_losses()
        }
    
    def print_summary(self):
        """Pretty-print summary metrics."""
        s = self.summary()
        print("\n" + "="*60)
        print("PERFORMANCE SUMMARY")
        print("="*60)
        print(f"Total Trades:          {s['total_trades']}")
        print(f"Total Return:          {s['total_return_pct']:.2f}%")
        print(f"Win Rate:              {s['win_rate_pct']:.2f}%")
        print(f"Profit Factor:         {s['profit_factor']:.2f}")
        print(f"Max Drawdown:          {s['max_drawdown_pct']:.2f}%")
        print(f"Avg Win:               ${s['avg_win']:.2f}")
        print(f"Avg Loss:              ${s['avg_loss']:.2f}")
        print(f"Sharpe Ratio:          {s['sharpe_ratio']:.2f}")
        print(f"Consecutive Wins:      {s['consecutive_wins']}")
        print(f"Consecutive Losses:    {s['consecutive_losses']}")
        print("="*60 + "\n")
