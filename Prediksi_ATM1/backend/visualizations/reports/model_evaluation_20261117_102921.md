# Evaluasi Model Prediksi Tanggal Habis ATM

## Model

- Nama model: LightGBM
- Tipe: Regression
- Target: `jumlah_hari`

## Dataset

- Total data: 53,989
- Training: 43,047
- Testing: 10,942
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
| MAE | 0.1378 hari |
| RMSE | 0.3506 hari |
| R² | 0.9912 |
| Median AE | 0.0152 hari |
| MAPE | 12.92% |
| Error <= 1 hari | 98.68% |
| Error <= 2 hari | 99.38% |
| Error <= 3 hari | 99.73% |

## Baseline Bisnis

| Metrik | Nilai |
| --- | ---: |
| MAE | 0.0601 hari |
| RMSE | 1.0029 hari |
| R² | 0.9282 |

## Perubahan MAE

- Baseline MAE: 0.0601
- Model MAE: 0.1378
- Perubahan: -129.09%

## Status Distribusi

```text
{
  "🔴 Kritis": 9016,
  "🟢 Aman": 1039,
  "🟠 Waspada": 887
}
```
