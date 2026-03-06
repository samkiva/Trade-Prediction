from fastapi import FastAPI, UploadFile, File, Form
from pydantic import BaseModel
import pandas as pd

from unified_trading_system import UnifiedBacktest, IntegratedRiskManager

app = FastAPI(title="Unified Trading System API")


def build_backtest(df: pd.DataFrame, initial_balance: float, use_risk_controls: bool,
                   gap_slippage_pips: float, spread_model: float,
                   spread_multiplier: float, volatility_threshold: float):
    """Construct and run a UnifiedBacktest instance using provided parameters."""
    ub = UnifiedBacktest(df,
                         initial_balance=initial_balance,
                         risk_manager=IntegratedRiskManager(initial_equity=initial_balance),
                         use_risk_controls=use_risk_controls,
                         gap_slippage_pips=gap_slippage_pips,
                         spread_model=spread_model,
                         spread_multiplier=spread_multiplier,
                         volatility_threshold=volatility_threshold)
    summary = ub.run()
    return ub, summary


@app.post("/run_backtest")
async def run_backtest(
    file: UploadFile = File(...),
    initial_balance: float = Form(10000.0),
    use_risk_controls: bool = Form(True),
    gap_slippage_pips: float = Form(0.0),
    spread_model: float = Form(0.0),
    spread_multiplier: float = Form(1.0),
    volatility_threshold: float = Form(1e9),
):
    """Receive an OHLC CSV and backtest parameters, return results.

    - `file`: CSV with columns ['open','high','low','close']
    - other form fields are optional parameters.
    """
    df = pd.read_csv(file.file)
    ub, summary = build_backtest(df, initial_balance, use_risk_controls,
                                  gap_slippage_pips, spread_model,
                                  spread_multiplier, volatility_threshold)
    # convert DataFrame to json-friendly structure
    return {
        "summary": summary.to_dict("list"),
        "trades": ub.trades,
    }


@app.get("/sample")
def sample_backtest():
    """Run backtest on the built-in xauusd_sample.csv for quick check."""
    path = "xauusd_sample.csv"
    df = pd.read_csv(path)
    ub, summary = build_backtest(df, 10000, True, 0, 0, 1, 1e9)
    return {"summary": summary.to_dict("list"), "trades": ub.trades}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
