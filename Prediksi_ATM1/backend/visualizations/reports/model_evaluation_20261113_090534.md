# Evaluasi Model Prediksi Tanggal Habis ATM

## Model

- Nama model: LightGBM
- Tipe: Regression
- Target: `jumlah_hari`

## Dataset

- Total data: 9,508
- Training: 7,432
- Testing: 2,076
- TID training: 303
- TID testing: 303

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
| MAE | 0.3845 hari |
| RMSE | 1.8622 hari |
| R² | 0.9031 |
| Median AE | 0.1323 hari |
| MAPE | 19.29% |
| Error <= 1 hari | 95.04% |
| Error <= 2 hari | 98.99% |
| Error <= 3 hari | 99.33% |

## Baseline Bisnis

| Metrik | Nilai |
| --- | ---: |
| MAE | 0.1830 hari |
| RMSE | 2.7310 hari |
| R² | 0.7916 |

## Perubahan MAE

- Baseline MAE: 0.1830
- Model MAE: 0.3845
- Perubahan: -110.08%

## Status Distribusi

```text
{
  "🔴 Kritis": 1562,
  "🟢 Aman": 271,
  "🟠 Waspada": 243
}
```
