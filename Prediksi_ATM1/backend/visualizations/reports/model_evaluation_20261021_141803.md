
# Evaluasi Model Prediksi Tanggal Habis ATM

## Model

- Nama model: RandomForest
- Tipe: Regression
- Target: `jumlah_hari`

## Dataset

- Total data: 11,493
- Training: 9,144
- Testing: 2,349
- TID training: 124
- TID testing: 124

## Metode Split

Time-Series Split per TID.

- Training: 80%
- Testing: 20%

Data testing merupakan periode waktu setelah data training pada masing-masing TID.

## Parameter Model

```text
{
  "n_estimators": 300,
  "max_depth": 10,
  "min_samples_split": 10,
  "min_samples_leaf": 5,
  "max_features": "sqrt",
  "random_state": 42,
  "n_jobs": -1
}
```

## Hasil Evaluasi

| Metrik | Nilai |
| --- | ---: |
| MAE | 0.2811 hari |
| RMSE | 0.6079 hari |
| R² | 0.8720 |
| Median AE | 0.0664 hari |
| MAPE | 29.06% |
| Error <= 1 hari | 92.76% |
| Error <= 2 hari | 97.62% |
| Error <= 3 hari | 99.45% |

## Baseline Bisnis

| Metrik | Nilai |
| --- | ---: |
| MAE | 0.0132 hari |
| RMSE | 0.1585 hari |
| R² | 0.9913 |

## Perubahan MAE

- Baseline MAE: 0.0132
- Model MAE: 0.2811
- Perubahan: -2030.16%

## Status Distribusi

```text
{
  "🔴 Kritis": 2037,
  "🟠 Waspada": 172,
  "🟢 Aman": 140
}
```
