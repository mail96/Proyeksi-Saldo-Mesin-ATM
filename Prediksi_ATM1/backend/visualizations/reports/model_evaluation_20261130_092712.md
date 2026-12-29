# Evaluasi Model Prediksi Tanggal Habis ATM

## Model

- Nama model: LightGBM
- Tipe: Regression
- Target: `jumlah_hari`

## Dataset

- Total data: 105,187
- Training: 83,985
- Testing: 21,202
- TID training: 430
- TID testing: 430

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
| MAE | 0.3264 hari |
| RMSE | 1.2830 hari |
| R² | 0.9661 |
| Median AE | 0.2062 hari |
| MAPE | 9.64% |
| Error <= 1 hari | 97.72% |
| Error <= 2 hari | 99.10% |
| Error <= 3 hari | 99.38% |

## Baseline Bisnis

| Metrik | Nilai |
| --- | ---: |
| MAE | 0.1530 hari |
| RMSE | 2.2458 hari |
| R² | 0.8961 |

## Perubahan MAE

- Baseline MAE: 0.1530
- Model MAE: 0.3264
- Perubahan: -113.42%

## Status Distribusi

```text
{
  "🔴 Kritis": 8505,
  "🟢 Aman": 6738,
  "🟠 Waspada": 5959
}
```
