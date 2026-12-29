# Evaluasi Model Prediksi Tanggal Habis ATM

## Model

- Nama model: LightGBM
- Tipe: Regression
- Target: `jumlah_hari`

## Dataset

- Total data: 92,997
- Training: 74,176
- Testing: 18,821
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
| MAE | 0.3171 hari |
| RMSE | 1.0664 hari |
| R² | 0.9728 |
| Median AE | 0.1984 hari |
| MAPE | 9.43% |
| Error <= 1 hari | 97.84% |
| Error <= 2 hari | 99.03% |
| Error <= 3 hari | 99.22% |

## Baseline Bisnis

| Metrik | Nilai |
| --- | ---: |
| MAE | 0.1278 hari |
| RMSE | 1.8925 hari |
| R² | 0.9143 |

## Perubahan MAE

- Baseline MAE: 0.1278
- Model MAE: 0.3171
- Perubahan: -148.09%

## Status Distribusi

```text
{
  "🔴 Kritis": 7436,
  "🟢 Aman": 5925,
  "🟠 Waspada": 5460
}
```
