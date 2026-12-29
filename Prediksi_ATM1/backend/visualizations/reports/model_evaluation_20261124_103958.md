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
| MAE | 0.1891 hari |
| RMSE | 1.0059 hari |
| R² | 0.9248 |
| Median AE | 0.0238 hari |
| MAPE | 13.90% |
| Error <= 1 hari | 98.65% |
| Error <= 2 hari | 99.31% |
| Error <= 3 hari | 99.45% |

## Baseline Bisnis

| Metrik | Nilai |
| --- | ---: |
| MAE | 0.0960 hari |
| RMSE | 1.4799 hari |
| R² | 0.8373 |

## Perubahan MAE

- Baseline MAE: 0.0960
- Model MAE: 0.1891
- Perubahan: -97.03%

## Status Distribusi

```text
{
  "🔴 Kritis": 15613,
  "🟢 Aman": 1663,
  "🟠 Waspada": 1545
}
```
