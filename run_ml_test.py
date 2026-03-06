import pandas as pd
from ml_module import safe_train_and_evaluate

if __name__ == '__main__':
    df = pd.read_csv('xauusd_sample.csv')
    # small split sizes because sample is small
    try:
        results = safe_train_and_evaluate(df,
                                          move_col='move',
                                          min_val_sharpe=0.5,
                                          train_size=10,
                                          val_size=5,
                                          test_size=5,
                                          step=3)
    except Exception as e:
        print('Error during ML evaluation:', e)
    else:
        print('\n=== Aggregated Results ===')
        for k,v in results.items():
            if k == 'feature_importances':
                print('\nFeature importances:')
                for f,imp in v.items():
                    print(f'  {f}: {imp:.6f}')
            elif k in ['per_fold_val_metrics','per_fold_test_metrics']:
                print(f'\n{k}:')
                for i,fold in enumerate(v):
                    print(f'  Fold {i+1}: {fold}')
            else:
                print(f'{k}: {v}')
