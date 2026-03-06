# ===============================
# AI TRADING MASTER SYSTEM
# ===============================

import pandas as pd
import numpy as np
import skfuzzy as fuzz
from skfuzzy import control as ctrl
from sklearn.ensemble import RandomForestClassifier
import MetaTrader5 as mt5
import time
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

# machine learning helpers
from ml_module import safe_train_and_evaluate
from trade_logger import TradeLogger, PerformanceMetrics
from backtest_engine import BacktestEngine
from risk_management import RiskManager


def run_training_check(csv_file: str, log_csv: str = "ml_metrics.csv") -> dict:
    """Run the ML training/eval pipeline and optionally log per-fold metrics.
    Returns the results dict from safe_train_and_evaluate.
    """
    df = pd.read_csv(csv_file)
    results = safe_train_and_evaluate(df, move_col='move',
                                      min_val_sharpe=0.5,
                                      train_size=50, val_size=20, test_size=20, step=10)
    # persist metrics
    rows = []
    for i, vm in enumerate(results.get('per_fold_val_metrics', []), start=1):
        row = {**{f"val_{k}": v for k, v in vm.items()}, 'fold': i}
        rows.append(row)
    for i, tm in enumerate(results.get('per_fold_test_metrics', []), start=1):
        if i <= len(rows):
            rows[i-1].update({f"test_{k}": v for k, v in tm.items()})
        else:
            row = {**{f"test_{k}": v for k, v in tm.items()}, 'fold': i}
            rows.append(row)
    if rows:
        pd.DataFrame(rows).to_csv(log_csv, index=False)
    return results

# ===============================
# 1️⃣ INDICATORS
# ===============================

def calculate_ema(series, period=14):
    return series.ewm(span=period, adjust=False).mean()

def calculate_rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = -delta.clip(upper=0).rolling(period).mean()
    # Handle zero loss case to avoid division by zero
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    return rsi.fillna(50)  # Return neutral RSI when loss is 0

def enrich_indicators(df):
    df['EMA14'] = calculate_ema(df['close'], 14)
    df['RSI14'] = calculate_rsi(df['close'], 14)

    df['trend_strength'] = np.where(df['close'] > df['EMA14'], 8, 2)
    df['volatility_score'] = (df['RSI14'] / 10).clip(0, 10)
    return df

# ===============================
# 2️⃣ FUZZY ENGINE
# ===============================

trend = ctrl.Antecedent(np.arange(0, 11, 1), 'trend')
volatility = ctrl.Antecedent(np.arange(0, 11, 1), 'volatility')
decision = ctrl.Consequent(np.arange(0, 11, 1), 'decision')

trend['weak'] = fuzz.trimf(trend.universe, [0, 0, 5])
trend['strong'] = fuzz.trimf(trend.universe, [5, 10, 10])

volatility['low'] = fuzz.trimf(volatility.universe, [0, 0, 5])
volatility['high'] = fuzz.trimf(volatility.universe, [5, 10, 10])

decision['sell'] = fuzz.trimf(decision.universe, [0, 0, 5])
decision['buy'] = fuzz.trimf(decision.universe, [5, 10, 10])

rule1 = ctrl.Rule(trend['strong'] & volatility['high'], decision['buy'])
rule2 = ctrl.Rule(trend['weak'] & volatility['low'], decision['sell'])

fuzzy_system = ctrl.ControlSystem([rule1, rule2])
fuzzy_sim = ctrl.ControlSystemSimulation(fuzzy_system)

def fuzzy_decision(trend_value, vol_value):
    try:
        fuzzy_sim.input['trend'] = trend_value
        fuzzy_sim.input['volatility'] = vol_value
        fuzzy_sim.compute()
        decision_value = fuzzy_sim.output['decision']
    except Exception as e:
        # Fallback if fuzzy system fails
        decision_value = 5 + (trend_value - vol_value) / 2
    
    return max(0, min(10, decision_value))

# ===============================
# 3️⃣ MACHINE LEARNING MODEL
# ===============================

ml_model = RandomForestClassifier(n_estimators=50, random_state=42)

def train_ml(df):
    df = df.dropna()
    X = df[['trend_strength', 'volatility_score']]
    y = (df['move'] > 0).astype(int)
    ml_model.fit(X, y)

def ml_predict(trend_strength, volatility_score):
    return ml_model.predict([[trend_strength, volatility_score]])[0]

# ===============================
# 4️⃣ NEWS FILTER
# ===============================

HIGH_IMPACT_NEWS = ["NFP", "CPI", "PPI", "FOMC"]

def news_allowed(news):
    return news.upper() not in HIGH_IMPACT_NEWS

# ===============================
# 5️⃣ RISK MANAGEMENT
# ===============================

def position_size(balance, risk_percent, sl_pips, pip_value=1):
    risk_amount = balance * (risk_percent / 100)
    return round(risk_amount / (sl_pips * pip_value), 2)

def dynamic_risk(balance):
    if balance < 100:
        return 0.5
    elif balance < 500:
        return 1
    return 2

# ===============================
# 6️⃣ TRADE MANAGEMENT
# ===============================

def interpret_signal(score):
    if score >= 7:
        return "BUY"
    elif score <= 3:
        return "SELL"
    return "HOLD"

def calculate_sl_tp(price, trade_type, sl_pips=50, tp_pips=100, pip_size=0.1):
    if trade_type == "BUY":
        return price - sl_pips * pip_size, price + tp_pips * pip_size
    elif trade_type == "SELL":
        return price + sl_pips * pip_size, price - tp_pips * pip_size
    return None, None

# ===============================
# 7️⃣ MT5 EXECUTION (OPTIONAL LIVE)
# ===============================

def connect_mt5():
    """Connect to MetaTrader 5 terminal."""
    try:
        result = mt5.initialize()
        return result if result is not None else False
    except Exception:
        return False

def get_simulated_price(base_price=2000, volatility=10):
    """Generate realistic simulated price data"""
    return base_price + np.random.uniform(-volatility, volatility)

def send_order(symbol, lot, trade_type, sl, tp):
    """Send order to MetaTrader 5."""
    try:
        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            return None
        price = tick.ask if trade_type == "BUY" else tick.bid
        order_type = mt5.ORDER_TYPE_BUY if trade_type == "BUY" else mt5.ORDER_TYPE_SELL

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": lot,
            "type": order_type,
            "price": price,
            "sl": sl if sl is not None else 0.0,
            "tp": tp if tp is not None else 0.0,
            "deviation": 20,
            "magic": 999999,
            "comment": "AI_MASTER_SYSTEM",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }

        return mt5.order_send(request)
    except Exception:
        return None

# ===============================
# 8️⃣ DASHBOARD
# ===============================

def dashboard(balance, trades, signal):
    print("\n====== AI MASTER DASHBOARD ======")
    print("Balance:", round(balance, 2))
    print("Trades:", trades)
    print("Last Signal:", signal)
    print("=================================\n")

# ===============================
# 9️⃣ BACKTEST ENGINE (ADVANCED)
# ===============================

def run_backtest(csv_file, initial_balance=1000, spread_pips=3.0, commission_pct=0.01):
    """
    Advanced backtest with realistic costs, metrics, and Monte Carlo.
    spread_pips: typical spread (default 3 pips for XAUUSD)
    commission_pct: percentage commission (default 0.01%)
    """
    # Load data
    df = pd.read_csv(csv_file)
    df = enrich_indicators(df)
    train_ml(df)
    
    # Initialize backtest engine
    engine = BacktestEngine(initial_balance=initial_balance,
                           spread_pips=spread_pips,
                           commission_pct=commission_pct,
                           pip_size=0.01)
    
    initial_price = df['close'].iloc[0]
    
    for idx, (_, row) in enumerate(df.iterrows()):
        if not news_allowed(row['news']):
            continue
        
        fuzzy_score = fuzzy_decision(row['trend_strength'], row['volatility_score'])
        signal = interpret_signal(fuzzy_score)
        
        ml_bias = ml_predict(row['trend_strength'], row['volatility_score'])
        
        if (signal == "BUY" and ml_bias == 0) or (signal == "SELL" and ml_bias == 1):
            continue
        
        if signal == "HOLD":
            continue
        
        risk_percent = dynamic_risk(engine.balance)
        lot = position_size(engine.balance, risk_percent, 50)
        sl, tp = calculate_sl_tp(row['close'], signal)
        
        # Get next bar price for exit (or use current if last bar)
        if idx + 1 < len(df):
            next_price = df['close'].iloc[idx + 1]
        else:
            next_price = row['close']
        
        timestamp = str(row.name) if hasattr(row, 'name') else datetime.now().isoformat()
        sl_val = sl if sl is not None else 0.0
        tp_val = tp if tp is not None else 0.0
        engine.execute_trade(timestamp, signal, row['close'], next_price, lot, sl_val, tp_val)
        
        dashboard(engine.balance, len(engine.trades), signal)
    
    # Compute benchmark
    final_price = df['close'].iloc[-1]
    engine.print_summary(initial_price, final_price)
    
    # Monte Carlo analysis
    mc_results = engine.monte_carlo_reshuffle(n_simulations=1000)
    print("\n" + "="*70)
    print("MONTE CARLO ANALYSIS (1000 simulations with reshuffled trade order)")
    print("="*70)
    print(f"Sharpe Ratio - Mean: {mc_results.get('sharpe_mean', 0):.2f}, "
          f"Std: {mc_results.get('sharpe_std', 0):.2f}, "
          f"Range: [{mc_results.get('sharpe_min', 0):.2f}, {mc_results.get('sharpe_max', 0):.2f}]")
    print(f"Return %   - Mean: {mc_results.get('return_mean', 0):.2f}, "
          f"Std: {mc_results.get('return_std', 0):.2f}, "
          f"Range: [{mc_results.get('return_min', 0):.2f}, {mc_results.get('return_max', 0):.2f}]")
    print(f"Max DD %   - Mean: {mc_results.get('max_dd_mean', 0):.2f}, "
          f"Range: [{mc_results.get('max_dd_min', 0):.2f}, {mc_results.get('max_dd_max', 0):.2f}]")
    print("="*70 + "\n")
    
    # Export trades
    trades_df = engine.get_trades_df()
    if not trades_df.empty:
        trades_df.to_csv('backtest_trades.csv', index=False)
        print(f"✓ Trade log exported to: backtest_trades.csv ({len(trades_df)} trades)")
    
    return engine.balance, len(engine.trades)

# ===============================
# 🔟 PAPER TRADING (LIVE DATA SIMULATION)
# ===============================

def run_paper_trading(symbol="XAUUSD", initial_balance=1000, update_interval=2, csv_file: str = None, log_file: str = "trades.csv"):
    """
    Paper trading mode - simulates live trading without risking real money
    If csv_file is provided, uses actual historical price data for forward returns.
    Otherwise, randomly simulates prices.
    Logs all trades to log_file.
    """
    # initialize logger
    logger = TradeLogger(log_file)
    
    # training gate
    if csv_file:
        results = run_training_check(csv_file)
        if not results.get('trade_allowed', False):
            print("\nTraining validation Sharpe below threshold; paper trading disabled.")
            print(f"Sharpe: {results.get('val_sharpe')}")
            return
    # initialize state
    balance = initial_balance
    trades = 0
    active_positions = []
    current_price = None
    data_iter = None
    if csv_file:
        df = pd.read_csv(csv_file)
        data_iter = df['close'].iteritems()
        # prime current_price from first value
        try:
            _, current_price = next(data_iter)
        except StopIteration:
            print("CSV file empty; cannot paper trade.")
            return
    else:
        current_price = 2000.0
    
    print("\n" + "="*50)
    print("PAPER TRADING MODE - LIVE SIMULATION")
    print(f"Symbol: {symbol}")
    print(f"Initial Balance: ${balance:.2f}")
    print(f"Update Interval: {update_interval}s")
    if csv_file:
        print(f"Using price data from: {csv_file}")
    print("="*50 + "\n")
    print("Press Ctrl+C to stop\n")
    
    try:
        while True:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            prev_price = current_price
            if csv_file:
                try:
                    _, current_price = next(data_iter)
                except StopIteration:
                    print("Reached end of CSV data.")
                    break
            else:
                current_price = get_simulated_price(prev_price, volatility=5)
            # compute trend/volatility (random placeholders)
            trend_strength = np.random.randint(2, 9)
            volatility_score = np.random.uniform(0, 10)
            fuzzy_score = fuzzy_decision(trend_strength, volatility_score)
            signal = interpret_signal(fuzzy_score)
            print(f"[{timestamp}] Price: ${current_price:.2f} | Signal: {signal} | Score: {fuzzy_score:.2f}")
            if signal != "HOLD":
                risk_percent = dynamic_risk(balance)
                lot = position_size(balance, risk_percent, 50)
                sl, tp = calculate_sl_tp(current_price, signal)
                # real forward return based on prev/current price
                profit = (current_price - prev_price) * lot if signal == "BUY" else (prev_price - current_price) * lot
                balance += profit
                trades += 1
                print(f"  → Paper Trade: {signal} | Lot: {lot:.2f} | P&L: ${profit:.2f}")
                # log the trade
                logger.log_trade(entry_price=prev_price, exit_price=current_price, signal=signal,
                                lot_size=lot, profit_loss=profit, timestamp=timestamp, sl=sl, tp=tp)
                active_positions.append({
                    'signal': signal,
                    'entry': prev_price,
                    'exit': current_price,
                    'sl': sl,
                    'tp': tp,
                    'profit': profit
                })
            dashboard(balance, trades, signal)
            time.sleep(update_interval)
    except KeyboardInterrupt:
        print("\n\n" + "="*50)
        print("Paper trading stopped")
        print("="*50)
    print(f"\nFinal Balance: ${balance:.2f}")
    print(f"Total Trades: {trades}")
    print(f"Profit/Loss: ${balance - initial_balance:.2f}")
    print(f"Return: {((balance - initial_balance) / initial_balance * 100):.2f}%")
    # compute and display performance metrics
    trades_df = logger.get_trades()
    if not trades_df.empty:
        metrics = PerformanceMetrics(trades_df, initial_capital=initial_balance)
        metrics.print_summary()

# ===============================
# 🔟🅰️ LIVE TRADING (REAL EXECUTION)
# ===============================

def run_live_trading(symbol="XAUUSD", initial_balance=1000, update_interval=5, csv_file: str = None):
    """
    Live trading mode - executes REAL trades on MT5
    ⚠️ WARNING: This requires MetaTrader5 to be installed and running!
    csv_file is used only for gating; model is trained on historical data from the file.
    """
    # gate training first
    if csv_file:
        results = run_training_check(csv_file)
        if not results.get('trade_allowed', False):
            print("\nTraining validation Sharpe below threshold; live trading disabled.")
            print(f"Sharpe: {results.get('val_sharpe')}")
            return
    
    if not connect_mt5():
        print("\n" + "="*50)
        print("❌ ERROR: MetaTrader5 Connection Failed")
        print("="*50)
        print("\nTo use LIVE TRADING, you need:")
        print("1. MetaTrader5 installed on your system")
        print("2. MT5 running and logged in")
        print("3. An active broker account")
        print("\nFor now, use PAPER TRADING (Mode 2) to test the system")
        return
    
    print("\n" + "="*50)
    print("⚠️  LIVE TRADING MODE - REAL MONEY")
    print(f"Symbol: {symbol}")
    print(f"Initial Balance: ${initial_balance}")
    print("="*50)
    print("\n⚠️  THIS WILL EXECUTE REAL TRADES WITH ACTUAL CAPITAL!")
    
    confirm = input("\nType 'YES I UNDERSTAND' to proceed: ").strip()
    if confirm != "YES I UNDERSTAND":
        print("Live trading cancelled")
        return
    
    balance = initial_balance
    trades = 0
    
    print("\nLive trading started...\n")
    
    try:
        while True:
            tick = mt5.symbol_info_tick(symbol)
            if tick is None:
                print(f"Error: Cannot get price for {symbol}")
                break
            
            price = tick.ask
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            trend_strength = np.random.randint(2, 9)
            volatility_score = np.random.uniform(0, 10)
            
            fuzzy_score = fuzzy_decision(trend_strength, volatility_score)
            signal = interpret_signal(fuzzy_score)
            
            print(f"[{timestamp}] Price: ${price:.2f} | Signal: {signal}")
            
            if signal != "HOLD":
                risk_percent = dynamic_risk(balance)
                lot = position_size(balance, risk_percent, 50)
                sl, tp = calculate_sl_tp(price, signal)
                
                print(f"[EXECUTING LIVE ORDER] {signal} | Lot: {lot}")
                result = send_order(symbol, lot, signal, sl, tp)
                
                if result:
                    print(f"Order result: {result}")
                    trades += 1
                else:
                    print("Order failed")
            
            time.sleep(update_interval)
            
    except KeyboardInterrupt:
        print("\n\nLive trading stopped")
    finally:
        try:
            mt5.shutdown()
        except:
            pass
        print(f"Total Trades Executed: {trades}")

# ===============================
# ☂️ RISK MANAGEMENT HELPERS
# ===============================

def demo_risk_manager():
    """Show risk management controls in action."""
    print("\n" + "="*70)
    print("RISK MANAGER DEMO - 5-Layer Capital Protection Framework")
    print("="*70)
    
    rm = RiskManager(
        initial_equity=100000.0,
        max_daily_loss_pct=2.0,
        max_concurrent_positions=3,
        equity_suspension_pct=10.0,
        correlation_threshold=0.7,
        reference_atr=50.0
    )
    
    print("\n📊 Control 1: Daily Drawdown Kill Switch")
    print("   └─ Halts trading after daily losses exceed 2%")
    print("   └─ Reason: Prevents revenge trading spiral after bad days")
    ok, msg = rm.check_daily_drawdown(97500)  # -2.5%
    print(f"   └─ Status: {msg}\n")
    
    print("📊 Control 2: Max Concurrent Positions")
    print("   └─ Limits open positions to 3 simultaneously")
    print("   └─ Reason: Prevents concentration risk & unmanageable complexity")
    rm.add_position('XAUUSD', 2000.0, 1.0, '2026-03-04')
    rm.add_position('EURUSD', 1.1000, 5.0, '2026-03-04')
    rm.add_position('GBPUSD', 1.2700, 3.0, '2026-03-04')
    ok, msg = rm.check_max_concurrent_positions()
    print(f"   └─ Status: {msg}\n")
    
    print("📊 Control 3: ATR-based Volatility Position Sizing")
    print("   └─ Reduces lot size in high volatility, increases in low volatility")
    print("   └─ Reason: Keeps expected loss constant regardless of market regime")
    lot, msg = rm.calculate_atr_adjusted_lot(120.0, base_lot=1.0)
    print(f"   └─ High volatility (ATR=120): {msg}")
    lot, msg = rm.calculate_atr_adjusted_lot(25.0, base_lot=1.0)
    print(f"   └─ Low volatility (ATR=25): {msg}\n")
    
    print("📊 Control 4: Correlation Filter")
    print("   └─ Blocks correlated pairs from trading simultaneously")
    print("   └─ Reason: Prevents hidden concentration (EUR+GBP = same bet twice)")
    # Simulate price history
    for i in range(50):
        rm.update_price_history('XAUUSD', 2000.0 + i*0.1)
    corr = rm.calculate_pairwise_correlation('XAUUSD', 'EURUSD')
    print(f"   └─ XAUUSD vs EURUSD correlation: {corr:.3f} (threshold: 0.7)\n")
    
    print("📊 Control 5: Equity-based Trade Suspension")
    print("   └─ Stops all trading if equity falls > 10% below initial")
    print("   └─ Reason: Forces re-evaluation; prevents death-spiral trading")
    ok, msg = rm.check_equity_suspension(89000)  # -11%
    print(f"   └─ Status: {msg}\n")
    
    print("="*70)
    rm.print_status()

# ===============================
# 🔟🅱️ MAIN MENU
# ===============================

if __name__ == "__main__":
    
    print("\n" + "="*50)
    print("AI TRADING MASTER SYSTEM")
    print("="*50)
    print("\n1. BACKTEST (Historical Data)")
    print("2. PAPER TRADING (Simulated Live)")
    print("3. LIVE TRADING (Real Money)")
    print("4. RISK MANAGER DEMO")
    print("5. EXIT")
    
    choice = input("\nSelect mode (1-5): ").strip()
    
    if choice == "1":
        print("\n[BACKTEST MODE]")
        final_balance, total_trades = run_backtest(
            "xauusd_sample.csv",
            initial_balance=100
        )
        print(f"\nFinal Balance: ${final_balance:.2f}")
        print(f"Total Trades: {total_trades}")
        
    elif choice == "2":
        print("\n[PAPER TRADING MODE]")
        # prompt for optional CSV to use real data
        csv_file = input("Enter historical CSV file for paper trading (or leave blank for simulation): ").strip()
        if csv_file == "":
            csv_file = None
        log_file = input("Enter log file name (default: trades.csv): ").strip()
        if log_file == "":
            log_file = "trades.csv"
        run_paper_trading(symbol="XAUUSD", initial_balance=1000, update_interval=5, csv_file=csv_file, log_file=log_file)
        
    elif choice == "3":
        print("\n[LIVE TRADING MODE]")
        csv_file = input("Enter historical CSV file for training gate (or leave blank to skip): ").strip()
        if csv_file == "":
            csv_file = None
        run_live_trading(symbol="XAUUSD", initial_balance=1000, update_interval=5, csv_file=csv_file)
        
    elif choice == "4":
        demo_risk_manager()
        
    else:
        print("Exiting...")