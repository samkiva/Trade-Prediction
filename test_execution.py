"""
Unit tests for execution layer (gaps & spread modeling).
Prints expected and actual values for easy verification.
"""
import pandas as pd
import numpy as np
from unified_trading_system import UnifiedBacktest, IntegratedRiskManager

class DummyGen:
    def __init__(self, signal, trigger_idx=None):
        # if trigger_idx is None, always return signal
        self.signal = signal
        self.trigger_idx = trigger_idx
    def generate_signal(self, row):
        if self.trigger_idx is None or row.name == self.trigger_idx:
            return self.signal
        return 'HOLD'


def run_trade(df, signal, trigger_idx=None, **kwargs):
    ub = UnifiedBacktest(df,
                         initial_balance=10000,
                         risk_manager=IntegratedRiskManager(initial_equity=10000),
                         signal_generator=DummyGen(signal, trigger_idx),
                         use_risk_controls=False,
                         **kwargs)
    summary = ub.run()
    return ub.trades[0]


def test_long_gap():
    # entry 100 next_open 98 => gap
    # create 20‑bar series, last two bars contain the gap
    base = pd.DataFrame({'open': np.full(20, 100.0),
                         'high': np.full(20, 100.0),
                         'low': np.full(20, 100.0),
                         'close': np.full(20, 100.0)})
    base.loc[18, ['open','high','low','close']] = 100
    base.loc[19, ['open','high','low','close']] = 98
    df = base.copy()
    trade = run_trade(df, 'BUY', trigger_idx=18, gap_slippage_pips=10, spread_model=0)
    expected_exit = 98 - 0.01 * 10  # XAU uses 0.01 pip
    print("LONG GAP")
    print("expected_exit", expected_exit)
    print("actual_exit", trade['exit_price'])
    print("spread_cost", trade['spread_cost'])
    print("final_pnl", trade['pnl'])


def test_short_gap():
    # build 20 bar series
    base = pd.DataFrame({'open': np.full(20, 100.0),
                         'high': np.full(20, 100.0),
                         'low': np.full(20, 100.0),
                         'close': np.full(20, 100.0)})
    base.loc[18, ['open','high','low','close']] = 100
    base.loc[19, ['open','high','low','close']] = 102
    df = base.copy()
    trade = run_trade(df, 'SELL', trigger_idx=18, gap_slippage_pips=5, spread_model=0)
    expected_exit = 102 + 0.01 * 5
    print("SHORT GAP")
    print("expected_exit", expected_exit)
    print("actual_exit", trade['exit_price'])
    print("spread_cost", trade['spread_cost'])
    print("final_pnl", trade['pnl'])


def test_normal_stop():
    base = pd.DataFrame({'open': np.full(20, 100.0),
                         'high': np.full(20, 100.0),
                         'low': np.full(20, 100.0),
                         'close': np.full(20, 100.0)})
    base.loc[18, ['open','high','low','close']] = 100
    base.loc[19, ['open','high','low','close']] = 101
    df = base.copy()
    trade = run_trade(df, 'BUY', trigger_idx=18, gap_slippage_pips=10, spread_model=0)
    expected_exit = 101  # no gap
    print("NORMAL STOP")
    print("expected_exit", expected_exit)
    print("actual_exit", trade['exit_price'])
    print("spread_cost", trade['spread_cost'])
    print("final_pnl", trade['pnl'])


def test_volatility_spread():
    # create artificially high ATR20
    base = pd.DataFrame({'open': np.full(20, 100.0),
                         'high': np.full(20, 100.0),
                         'low': np.full(20, 100.0),
                         'close': np.full(20, 100.0)})
    base.loc[18, ['open','high','low','close']] = 100
    base.loc[19, ['open','high','low','close']] = 102
    df = base.copy()
    # patch ATR values directly after backtest initialization
    ub = UnifiedBacktest(df,
                         initial_balance=10000,
                         risk_manager=IntegratedRiskManager(initial_equity=10000),
                         signal_generator=DummyGen('BUY'),
                         use_risk_controls=False,
                         spread_model=1.0,
                         spread_multiplier=2.0,
                         volatility_threshold=1.0)
    # override ATRs
    ub.df['ATR14'] = 100.0
    ub.df['ATR20'] = 40.0
    ub.run()
    tr = ub.trades[0]
    expected_spread = 1.0 * 2.0
    print("VOLATILITY SPREAD")
    print("expected_spread_pips", expected_spread)
    print("applied_spread_cost", tr['spread_cost'])
    print("final_pnl", tr['pnl'])


def test_normal_spread():
    base = pd.DataFrame({'open': np.full(20, 100.0),
                         'high': np.full(20, 100.0),
                         'low': np.full(20, 100.0),
                         'close': np.full(20, 100.0)})
    base.loc[18, ['open','high','low','close']] = 100
    base.loc[19, ['open','high','low','close']] = 101
    df = base.copy()
    ub = UnifiedBacktest(df,
                         initial_balance=10000,
                         risk_manager=IntegratedRiskManager(initial_equity=10000),
                         signal_generator=DummyGen('BUY'),
                         use_risk_controls=False,
                         spread_model=0.5,
                         spread_multiplier=3.0,
                         volatility_threshold=2.0)
    # ATR small to avoid widening
    ub.df['ATR14'] = 10.0
    ub.df['ATR20'] = 10.0
    ub.run()
    tr = ub.trades[0]
    print("NORMAL SPREAD")
    print("spread_cost", tr['spread_cost'])
    print("final_pnl", tr['pnl'])


if __name__ == '__main__':
    test_long_gap()
    test_short_gap()
    test_normal_stop()
    test_volatility_spread()
    test_normal_spread()
