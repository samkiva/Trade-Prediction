from trade_prediction import run_training_check

if __name__ == '__main__':
    res = run_training_check('xauusd_sample.csv', log_csv='test_metrics.csv')
    print(res['val_sharpe'], res['trade_allowed'])
    print('CSV written to test_metrics.csv')
