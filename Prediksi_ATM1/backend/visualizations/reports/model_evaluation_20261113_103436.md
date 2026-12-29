# Evaluasi Model Prediksi Tanggal Habis ATM

## Model

- Nama model: LightGBM
- Tipe: Regression
- Target: `jumlah_hari`

## Dataset

- Total data: 19,145
- Training: 15,091
- Testing: 4,054
- TID training: 427
- TID testing: 427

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
| MAE | 0.2267 hari |
| RMSE | 1.1825 hari |
| R² | 0.9313 |
| Median AE | 0.0385 hari |
| MAPE | 16.78% |
| Error <= 1 hari | 97.95% |
| Error <= 2 hari | 99.06% |
| Error <= 3 hari | 99.41% |

## Baseline Bisnis

| Metrik | Nilai |
| --- | ---: |
| MAE | 0.1078 hari |
| RMSE | 2.0624 hari |
| R² | 0.7910 |

## Perubahan MAE

- Baseline MAE: 0.1078
- Model MAE: 0.2267
- Perubahan: -110.35%

## Status Distribusi

```text
{
  "🔴 Kritis": 3260,
  "🟢 Aman": 412,
  "🟠 Waspada": 382
}
```
