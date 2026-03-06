import pandas as pd
from unified_trading_system import UnifiedBacktest, SignalGenerator, IntegratedRiskManager

if __name__ == '__main__':
    df = pd.read_csv('xauusd_sample.csv')
    ub = UnifiedBacktest(df, initial_balance=10000,
                         risk_manager=IntegratedRiskManager(initial_equity=10000),
                         signal_generator=SignalGenerator(),
                         use_risk_controls=False)
    summary = ub.run()
    pnls = [t['pnl'] for t in ub.trades]
    import numpy as np
    sims = 10000
    worst = 0
    for i in range(sims):
        arr = np.random.permutation(pnls)
        cum = np.cumsum(arr) + ub.initial_balance
        running_max = np.maximum.accumulate(cum)
        dd = (cum - running_max) / running_max * 100
        worst = min(worst, dd.min())
    print(f'Worst-case drawdown over {sims} shuffles: {worst:.2f}%')
