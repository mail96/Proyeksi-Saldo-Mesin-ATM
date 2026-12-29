# Evaluasi Model Prediksi Tanggal Habis ATM

## Model

- Nama model: LightGBM
- Tipe: Regression
- Target: `jumlah_hari`

## Dataset

- Total data: 45,801
- Training: 36,500
- Testing: 9,301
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
| MAE | 0.1611 hari |
| RMSE | 0.5089 hari |
| R² | 0.9794 |
| Median AE | 0.0382 hari |
| MAPE | 12.93% |
| Error <= 1 hari | 98.70% |
| Error <= 2 hari | 99.18% |
| Error <= 3 hari | 99.35% |

## Baseline Bisnis

| Metrik | Nilai |
| --- | ---: |
| MAE | 0.0744 hari |
| RMSE | 1.0135 hari |
| R² | 0.9183 |

## Perubahan MAE

- Baseline MAE: 0.0744
- Model MAE: 0.1611
- Perubahan: -116.55%

## Status Distribusi

```text
{
  "🔴 Kritis": 7713,
  "🟢 Aman": 826,
  "🟠 Waspada": 762
}
```
