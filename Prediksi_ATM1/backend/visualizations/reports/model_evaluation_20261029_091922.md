# Evaluasi Model Prediksi Tanggal Habis ATM

## Model

- Nama model: LightGBM
- Tipe: Regression
- Target: `jumlah_hari`

## Dataset

- Total data: 5,567
- Training: 4,451
- Testing: 1,116
- TID training: 124
- TID testing: 124

## Metode Split

Time-Series Split per TID.

- Training: 80%
- Testing: 20%

Data testing merupakan periode waktu setelah data training pada masing-masing TID.

## Parameter Model

```text
{
  "objective": "regression",
  "n_estimators": 500,
  "learning_rate": 0.05,
  "max_depth": 8,
  "num_leaves": 31,
  "min_child_samples": 20,
  "subsample": 0.8,
  "colsample_bytree": 0.8,
  "random_state": 42,
  "n_jobs": -1,
  "verbosity": -1
}
```

## Hasil Evaluasi

| Metrik | Nilai |
| --- | ---: |
| MAE | 0.0997 hari |
| RMSE | 0.2470 hari |
| R² | 0.9848 |
| Median AE | 0.0093 hari |
| MAPE | 14.63% |
| Error <= 1 hari | 99.01% |
| Error <= 2 hari | 99.91% |
| Error <= 3 hari | 100.00% |

## Baseline Bisnis

| Metrik | Nilai |
| --- | ---: |
| MAE | 0.0081 hari |
| RMSE | 0.0898 hari |
| R² | 0.9980 |

## Perubahan MAE

- Baseline MAE: 0.0081
- Model MAE: 0.0997
- Perubahan: -1136.63%

## Status Distribusi

```text
{
  "🔴 Kritis": 994,
  "🟠 Waspada": 76,
  "🟢 Aman": 46
}
```
