# Evaluasi Model Prediksi Tanggal Habis ATM

## Model

- Nama model: LightGBM
- Tipe: Regression
- Target: `jumlah_hari`

## Dataset

- Total data: 107,453
- Training: 85,726
- Testing: 21,727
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
| MAE | 0.3290 hari |
| RMSE | 1.3108 hari |
| R² | 0.9656 |
| Median AE | 0.1998 hari |
| MAPE | 9.50% |
| Error <= 1 hari | 97.96% |
| Error <= 2 hari | 99.00% |
| Error <= 3 hari | 99.35% |

## Baseline Bisnis

| Metrik | Nilai |
| --- | ---: |
| MAE | 0.1615 hari |
| RMSE | 2.2899 hari |
| R² | 0.8950 |

## Perubahan MAE

- Baseline MAE: 0.1615
- Model MAE: 0.3290
- Perubahan: -103.78%

## Status Distribusi

```text
{
  "🔴 Kritis": 8795,
  "🟢 Aman": 6929,
  "🟠 Waspada": 6003
}
```
