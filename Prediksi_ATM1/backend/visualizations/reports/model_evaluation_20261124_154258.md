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
| MAE | 0.0275 hari |
| RMSE | 0.2379 hari |
| R² | 0.8189 |
| Median AE | 0.0000 hari |
| MAPE | 10.36% |
| Error <= 1 hari | 99.93% |
| Error <= 2 hari | 99.95% |
| Error <= 3 hari | 99.95% |

## Baseline Bisnis

| Metrik | Nilai |
| --- | ---: |
| MAE | 0.0014 hari |
| RMSE | 0.0455 hari |
| R² | 0.9934 |

## Perubahan MAE

- Baseline MAE: 0.0014
- Model MAE: 0.0275
- Perubahan: -1813.69%

## Status Distribusi

```text
{
  "🔴 Kritis": 18802,
  "🟢 Aman": 16,
  "🟠 Waspada": 3
}
```
