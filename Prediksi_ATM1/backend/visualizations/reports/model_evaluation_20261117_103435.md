# Evaluasi Model Prediksi Tanggal Habis ATM

## Model

- Nama model: LightGBM
- Tipe: Regression
- Target: `jumlah_hari`

## Dataset

- Total data: 72,017
- Training: 57,473
- Testing: 14,544
- TID training: 429
- TID testing: 429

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
| MAE | 0.2122 hari |
| RMSE | 0.6930 hari |
| R² | 0.9708 |
| Median AE | 0.1236 hari |
| MAPE | 13.33% |
| Error <= 1 hari | 98.51% |
| Error <= 2 hari | 99.17% |
| Error <= 3 hari | 99.39% |

## Baseline Bisnis

| Metrik | Nilai |
| --- | ---: |
| MAE | 0.0857 hari |
| RMSE | 1.3503 hari |
| R² | 0.8893 |

## Perubahan MAE

- Baseline MAE: 0.0857
- Model MAE: 0.2122
- Perubahan: -147.74%

## Status Distribusi

```text
{
  "🔴 Kritis": 11745,
  "🟢 Aman": 1414,
  "🟠 Waspada": 1385
}
```
