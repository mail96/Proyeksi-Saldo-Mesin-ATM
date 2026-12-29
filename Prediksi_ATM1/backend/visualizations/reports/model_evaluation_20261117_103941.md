# Evaluasi Model Prediksi Tanggal Habis ATM

## Model

- Nama model: LightGBM
- Tipe: Regression
- Target: `jumlah_hari`

## Dataset

- Total data: 86,910
- Training: 69,388
- Testing: 17,522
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
| MAE | 0.1812 hari |
| RMSE | 0.8947 hari |
| R² | 0.9281 |
| Median AE | 0.0266 hari |
| MAPE | 13.56% |
| Error <= 1 hari | 98.62% |
| Error <= 2 hari | 99.20% |
| Error <= 3 hari | 99.49% |

## Baseline Bisnis

| Metrik | Nilai |
| --- | ---: |
| MAE | 0.0806 hari |
| RMSE | 1.2862 hari |
| R² | 0.8515 |

## Perubahan MAE

- Baseline MAE: 0.0806
- Model MAE: 0.1812
- Perubahan: -124.70%

## Status Distribusi

```text
{
  "🔴 Kritis": 14396,
  "🟠 Waspada": 1616,
  "🟢 Aman": 1510
}
```
