import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
from typing import Tuple, Dict, List

# -----------------------------
# Feature engineering (no lookahead)
# -----------------------------
def prepare_features(df: pd.DataFrame, n_lags: int = 5) -> pd.DataFrame:
    """
    Create time-series features using only past data up to time t.
    Produces lag returns, rolling stats, EMAs, RSI, and momentum.
    The function shifts rolling statistics so only past information is used.
    """
    df = df.copy()
    # ensure numeric
    df['close'] = pd.to_numeric(df['close'], errors='coerce')
    # log returns (lagged)
    df['ret'] = df['close'].pct_change()
    for lag in range(1, n_lags + 1):
        df[f'ret_lag_{lag}'] = df['ret'].shift(lag)
    # rolling features (uses only past window)
    df['roll_mean_5'] = df['ret'].rolling(window=5, min_periods=1).mean().shift(1)
    df['roll_std_5'] = df['ret'].rolling(window=5, min_periods=1).std().shift(1).fillna(0)
    df['roll_mean_10'] = df['ret'].rolling(window=10, min_periods=1).mean().shift(1)
    df['roll_std_10'] = df['ret'].rolling(window=10, min_periods=1).std().shift(1).fillna(0)
    # EMA (on close) - shifted so only past info used
    df['ema_8'] = df['close'].ewm(span=8, adjust=False).mean().shift(1)
    df['ema_21'] = df['close'].ewm(span=21, adjust=False).mean().shift(1)
    df['ema_diff'] = df['ema_8'] - df['ema_21']
    # RSI (standard) computed on past window and shifted
    delta = df['close'].diff()
    up = delta.clip(lower=0)
    down = -delta.clip(upper=0)
    roll_up = up.rolling(14, min_periods=1).mean().shift(1)
    roll_down = down.rolling(14, min_periods=1).mean().shift(1)
    rs = roll_up / (roll_down.replace(0, np.nan))
    df['rsi_14'] = 100.0 - (100.0 / (1.0 + rs))
    df['rsi_14'] = df['rsi_14'].ffill().fillna(50)
    # momentum: difference over windows (shifted)
    df['mom_5'] = (df['close'] - df['close'].shift(5)).shift(1)
    df['mom_10'] = (df['close'] - df['close'].shift(10)).shift(1)
    # keep only rows where features are available (drop rows with NaNs in feature columns)
    feature_cols = [c for c in df.columns if c.startswith('ret_lag_') or
                    c.startswith('roll_') or c.startswith('ema_') or
                    c.startswith('rsi_') or c.startswith('mom_')]
    df_features = df[feature_cols].copy()
    return df_features

def build_target(df: pd.DataFrame, move_col: str = 'move') -> pd.Series:
    """
    Build binary target using only past->future mapping.
    Target = 1 if next period's move > 0, else 0.
    Shifts the move column so features at time t predict target at t.
    """
    # shift -1 so feature row t predicts move at t+1
    target = (df[move_col].shift(-1) > 0).astype(int)
    return target

# -----------------------------
# Time-series split helpers
# -----------------------------
def time_based_split_indices(n_samples: int,
                             train_size: int,
                             val_size: int,
                             test_size: int,
                             step: int | None = None) -> List[Tuple[int,int,int,int,int,int]]:
    """
    Return a list of (train_start, train_end, val_start, val_end, test_start, test_end) index ranges for walk-forward.
    Indices are python-style [start, end) ranges.
    step: how much to move forward each fold; if None, step = val_size.
    """
    if step is None:
        step = val_size
    splits = []
    start = 0
    while True:
        train_end = start + train_size
        val_start = train_end
        val_end = val_start + val_size
        test_start = val_end
        test_end = test_start + test_size
        # require indices within sample range
        if test_end > n_samples:
            break
        splits.append((0, train_end, val_start, val_end, test_start, test_end))
        start += step
    return splits

# -----------------------------
# Metrics & Sharpe
# -----------------------------
def compute_classification_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    return {
        'accuracy': float(accuracy_score(y_true, y_pred)),
        'precision': float(precision_score(y_true, y_pred, zero_division=0)),
        'recall': float(recall_score(y_true, y_pred, zero_division=0)),
        'f1': float(f1_score(y_true, y_pred, zero_division=0))
    }


def compute_sharpe_from_predictions(y_true: np.ndarray, y_pred: np.ndarray, returns: np.ndarray, periods_per_year: int = 252) -> float:
    """
    Compute strategy Sharpe ratio where the model goes LONG when predict==1, else flat.
    returns: actual future returns aligned with y_true (i.e., returns at t for prediction at t)
    """
    # strategy returns: take return only when prediction==1
    strat_ret = returns * y_pred
    # remove NaNs
    strat_ret = strat_ret[~np.isnan(strat_ret)]
    if strat_ret.size == 0:
        return 0.0
    mean = np.mean(strat_ret)
    std = np.std(strat_ret, ddof=1)
    if std == 0:
        return 0.0
    sharpe = (mean / std) * np.sqrt(periods_per_year)
    return float(sharpe)

# -----------------------------
# Walk-forward training & evaluation
# -----------------------------
def walk_forward_evaluate(df: pd.DataFrame,
                          move_col: str = 'move',
                          model=None,
                          train_size: int = 200,
                          val_size: int = 50,
                          test_size: int = 50,
                          step: int | None = None,
                          periods_per_year: int = 252,
                          random_state: int = 42) -> Dict:
    """
    Perform walk-forward training:
      - for each fold: train on [0:train_end), validate on [val_start:val_end), test on [test_start:test_end)
      - compute metrics on validation and test, aggregate results.
    Returns aggregated metrics, per-fold details, and averaged feature importances.
    """
    if model is None:
        model = RandomForestClassifier(n_estimators=100, random_state=random_state, n_jobs=-1)
    n = len(df)
    splits = time_based_split_indices(n, train_size, val_size, test_size, step)
    if len(splits) == 0:
        raise ValueError("Not enough data for requested split sizes.")
    features_all = []
    val_metrics_list = []
    test_metrics_list = []
    val_sharpes = []
    feature_importances = []
    for fold_idx, (ts_train_start, ts_train_end, ts_val_start, ts_val_end, ts_test_start, ts_test_end) in enumerate(splits):
        # Build datasets for this fold
        X_train = df.iloc[ts_train_start:ts_train_end].dropna()
        X_val = df.iloc[ts_val_start:ts_val_end].dropna()
        X_test = df.iloc[ts_test_start:ts_test_end].dropna()
        if X_train.empty or X_val.empty or X_test.empty:
            continue
        y_train = X_train['target'].values
        y_val = X_val['target'].values
        y_test = X_test['target'].values
        # Extract returns aligned to predictions: use forward move column named 'ret_forward' if present
        returns_val = X_val['ret_forward'].values
        returns_test = X_test['ret_forward'].values
        # Drop non-feature columns
        drop_cols = ['target', 'ret_forward']
        feature_cols = [c for c in X_train.columns if c not in drop_cols]
        Xtr = X_train[feature_cols].values
        Xvl = X_val[feature_cols].values
        Xte = X_test[feature_cols].values
        # Fit scaler on train only (prevents leakage)
        scaler_fold = StandardScaler()
        Xtr_s = scaler_fold.fit_transform(Xtr)
        Xvl_s = scaler_fold.transform(Xvl)
        Xte_s = scaler_fold.transform(Xte)
        # Fit model on training set only
        mdl = RandomForestClassifier(n_estimators=getattr(model, 'n_estimators', 100),
                                     random_state=random_state, n_jobs=-1)
        mdl.fit(Xtr_s, np.asarray(y_train))
        # Predict
        y_val_pred = mdl.predict(Xvl_s)
        y_test_pred = mdl.predict(Xte_s)
        # Metrics
        val_metrics = compute_classification_metrics(np.asarray(y_val), y_val_pred)
        test_metrics = compute_classification_metrics(np.asarray(y_test), y_test_pred)
        val_sharpe = compute_sharpe_from_predictions(np.asarray(y_val), y_val_pred, np.asarray(returns_val), periods_per_year)
        test_sharpe = compute_sharpe_from_predictions(np.asarray(y_test), y_test_pred, np.asarray(returns_test), periods_per_year)
        # Accumulate
        val_metrics['sharpe'] = val_sharpe
        test_metrics['sharpe'] = test_sharpe
        val_metrics_list.append(val_metrics)
        test_metrics_list.append(test_metrics)
        val_sharpes.append(val_sharpe)
        # feature importance mapping
        fi = dict(zip(feature_cols, mdl.feature_importances_))
        feature_importances.append(fi)
        features_all = feature_cols  # same for all folds
    # Aggregate metrics (mean)
    def mean_metric(list_of_dicts, key):
        vals = [d.get(key, 0.0) for d in list_of_dicts]
        return float(np.mean(vals)) if vals else 0.0
    aggregated = {
        'val_accuracy': mean_metric(val_metrics_list, 'accuracy'),
        'val_precision': mean_metric(val_metrics_list, 'precision'),
        'val_recall': mean_metric(val_metrics_list, 'recall'),
        'val_f1': mean_metric(val_metrics_list, 'f1'),
        'val_sharpe': float(np.mean(val_sharpes)) if val_sharpes else 0.0,
        'test_accuracy': mean_metric(test_metrics_list, 'accuracy'),
        'test_precision': mean_metric(test_metrics_list, 'precision'),
        'test_recall': mean_metric(test_metrics_list, 'recall'),
        'test_f1': mean_metric(test_metrics_list, 'f1'),
        'test_sharpe': mean_metric(test_metrics_list, 'sharpe'),
        'folds': len(val_metrics_list)
    }
    # Aggregate feature importances (mean across folds)
    if feature_importances:
        all_keys = list(feature_importances[0].keys())
        mean_importances = {k: float(np.mean([fi.get(k, 0.0) for fi in feature_importances])) for k in all_keys}
        # sort descending
        mean_importances = dict(sorted(mean_importances.items(), key=lambda x: x[1], reverse=True))
    else:
        mean_importances = {}
    aggregated['feature_importances'] = mean_importances
    aggregated['per_fold_val_metrics'] = val_metrics_list
    aggregated['per_fold_test_metrics'] = test_metrics_list
    return aggregated

# -----------------------------
# High-level entry: safe_train_and_evaluate
# -----------------------------
def safe_train_and_evaluate(df_raw: pd.DataFrame,
                            move_col: str = 'move',
                            min_val_sharpe: float = 0.5,
                            train_size: int = 200,
                            val_size: int = 50,
                            test_size: int = 50,
                            step: int | None = None,
                            periods_per_year: int = 252,
                            random_state: int = 42) -> Dict:
    """
    Prepares data, runs walk-forward evaluation, and enforces a validation Sharpe gate.
    Returns a dictionary with aggregated metrics and feature importances.
    If aggregated validation Sharpe < min_val_sharpe, include 'trade_allowed': False.
    """
    df = df_raw.copy().reset_index(drop=True)
    # Feature engineering (no lookahead)
    feats = prepare_features(df)
    # Build forward returns and target aligned: features at t predict move at t+1
    df['ret_forward'] = df[move_col].shift(-1)
    df['target'] = (df[move_col].shift(-1) > 0).astype(int)
    # Combine features with forward returns and target
    df_with_feats = pd.concat([feats, df[['ret_forward', 'target']]], axis=1)
    # Drop rows with NaNs introduced by shifts
    df_model = df_with_feats.dropna().reset_index(drop=True)
    if len(df_model) < (train_size + val_size + test_size):
        raise ValueError("Not enough data after feature construction for the requested splits.")
    # Run walk-forward evaluation
    results = walk_forward_evaluate(df_model,
                                    move_col=move_col,
                                    model=RandomForestClassifier(n_estimators=100, random_state=random_state),
                                    train_size=train_size,
                                    val_size=val_size,
                                    test_size=test_size,
                                    step=step,
                                    periods_per_year=periods_per_year,
                                    random_state=random_state)
    # Apply threshold gate
    results['trade_allowed'] = results['val_sharpe'] >= min_val_sharpe
    return results
