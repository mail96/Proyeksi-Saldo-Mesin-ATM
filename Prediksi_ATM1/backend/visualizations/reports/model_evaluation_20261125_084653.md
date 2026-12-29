# Evaluasi Model Prediksi Tanggal Habis ATM

## Model

- Nama model: LightGBM
- Tipe: Regression
- Target: `jumlah_hari`

## Dataset

- Total data: 101,358
- Training: 80,852
- Testing: 20,506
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
| MAE | 0.3272 hari |
| RMSE | 1.2449 hari |
| R² | 0.9670 |
| Median AE | 0.2049 hari |
| MAPE | 9.60% |
| Error <= 1 hari | 97.85% |
| Error <= 2 hari | 99.00% |
| Error <= 3 hari | 99.36% |

## Baseline Bisnis

| Metrik | Nilai |
| --- | ---: |
| MAE | 0.1526 hari |
| RMSE | 2.2414 hari |
| R² | 0.8929 |

## Perubahan MAE

- Baseline MAE: 0.1526
- Model MAE: 0.3272
- Perubahan: -114.41%

## Status Distribusi

```text
{
  "🔴 Kritis": 8201,
  "🟢 Aman": 6395,
  "🟠 Waspada": 5910
}
```
