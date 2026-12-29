# Handover Proyek — Prediksi Waktu Habis Saldo ATM

Dokumen ini menjadi penjelasan operasional dan teknis utama untuk penerima proyek.
Dokumen tidak berisi kredensial atau nilai rahasia.

## Ringkasan Sistem

Proyek ini memprediksi sisa hari sebelum kas ATM diperkirakan habis.
Sistem terdiri atas:

- Backend Python menggunakan FastAPI.
- Machine learning menggunakan LightGBM, dengan fallback Random Forest.
- Database MySQL/MariaDB.
- Frontend Laravel dan Blade.
- Scheduler untuk prediksi berkala dan pelatihan ulang mingguan.

Arsitektur:

```text
Data raw MySQL
    -> preprocessing.py
    -> tabel preprocessing
    -> train_model.py -> model LightGBM
    -> predict_realtime.py
    -> tabel hasil_prediksi
    -> API FastAPI
    -> dashboard Laravel
```

Alamat layanan standar:

| Komponen | Alamat |
|---|---|
| Backend API | http://127.0.0.1:8001 |
| Swagger API | http://127.0.0.1:8001/docs |
| Frontend Laravel | http://127.0.0.1:8000 |

## Struktur Proyek yang Penting

```text
Prediksi_ATM1/
|-- backend/
|   |-- app/
|   |   |-- main.py
|   |   |-- scheduler.py
|   |   |-- api/routes/predictions.py
|   |   `-- services/
|   |       |-- prediction_service.py
|   |       `-- spike_service.py
|   |-- config/
|   |   |-- config.py
|   |   `-- database.py
|   |-- scripts/
|   |   |-- data_preprocessing.py
|   |   |-- calendar_features.py
|   |   |-- train_model.py
|   |   `-- predict_realtime.py
|   |-- models/
|   |   |-- model_prediksi_habis.pkl
|   |   |-- scaler.pkl
|   |   `-- fitur.pkl
|   `-- visualizations/reports/
|-- frontend/
|   |-- app/Http/Controllers/DashboardController.php
|   |-- app/Services/ApiService.php
|   |-- resources/views/dashboard.blade.php
|   `-- routes/web.php
`-- README.md
```

## Sumber Data dan Tabel Utama

### Data mentah

Tabel sumber ditentukan oleh `SOURCE_TABLE`, default `data_2026`.
Kolom minimum:

- `tid`: identitas mesin ATM.
- `updated`: waktu snapshot.
- `lmb1`, `lmb2`, `lmb3`, `lmb4`: counter lembar kas.
- `pagu_existing`: kapasitas pagu kas awal.

Nilai LMB dijumlahkan menjadi:

\[
total\_lmb=lmb1+lmb2+lmb3+lmb4
\]

### Tabel `preprocessing`

Berisi data harian, fitur kalender, rolling, lag, target, dan fitur interaksi.
Tabel ini digunakan untuk:

- Training model.
- Analisis lonjakan historis.
- Prediksi ATM terbaru.

### Tabel `hasil_prediksi`

Berisi satu baris per TID aktif pada periode terbaru.
Kolom inti:

- `tid`
- `updated`
- `total_lmb`
- `pagu_existing`
- `sisa_pagu`
- `ratas_harian`
- `prediksi_hari_model`
- `prediksi_hari`
- `tanggal_habis`
- `prediksi_at`
- `spike_risk_level`
- `spike_uplift_ratio`
- `spike_event_label`
- `spike_date`

`prediksi_hari_model` adalah hasil LightGBM sebelum simulasi lonjakan.
`prediksi_hari` adalah hasil akhir yang ditampilkan dashboard.

## Alur Perhitungan dari Awal

### 1. Membaca dan normalisasi data

Skrip:

- [backend/scripts/data_preprocessing.py](backend/scripts/data_preprocessing.py)

Langkah:

1. Membaca seluruh snapshot dari tabel sumber.
2. Mengubah `updated` menjadi datetime.
3. Mengubah kolom LMB dan pagu menjadi numerik.
4. Nilai kosong LMB dan pagu diisi nol.
5. Mengurutkan data berdasarkan `tid` dan `updated`.
6. Menghapus duplikat snapshot berdasarkan `tid` dan `updated`.

### 2. Membaca perubahan counter LMB

Untuk setiap snapshot:

\[
diff\_lmb_t=total\_lmb_t-total\_lmb_{t-1}
\]

Interpretasi:

- `diff_lmb > 0`: penarikan nasabah.
- `diff_lmb < -300`: pengisian ulang kas atau refill.
- Perubahan negatif yang kecil belum dianggap refill dan tidak dihitung sebagai penarikan.

Penarikan yang terdeteksi:

\[
penarikan=
\begin{cases}
diff\_lmb,&diff\_lmb>0\\
0,&\text{selainnya}
\end{cases}
\]

Karena counter dapat bertambah beberapa kali dalam satu hari, semua penarikan transaksi dijumlahkan menjadi `selisih_lmb`.

Refill dipisahkan agar pengisian kas tidak dianggap sebagai lonjakan penarikan.

### 3. Agregasi harian

Data digabung per:

\[
(tid,tanggal)
\]

Nilai yang diambil:

- LMB dan pagu pada snapshot terakhir hari tersebut.
- Jumlah `selisih_lmb` sepanjang hari.
- Indikator refill harian.

Jika hanya satu baris tersedia untuk sehari, perpindahan antar-hari tetap dihitung melalui perubahan `total_lmb`.

### 4. Menghitung rata-rata penarikan harian

Setiap TID dihitung dari hari aktif, yaitu:

\[
0<selisih\_lmb<4000
\]

Batas 4000 mengurangi pengaruh nilai pembacaan yang tidak wajar.

\[
ratas\_harian=
\left\lceil
\frac{\sum selisih\_lmb}{jumlahHariAktif}
\right\rceil
\]

Contoh:

- Penarikan aktif: 300, 450, 500, 550.
- Jumlah: 1.800.
- Rata-rata: 450 lembar/hari.

Pembulatan ke atas berarti rata-rata 450.2 menjadi 451 lembar/hari.

### 5. Menghitung sisa kas

\[
sisaPagu=\max(paguExisting-totalLmb,0)
\]

Contoh:

- Pagu existing: 10.000 lembar.
- Total LMB: 7.250 lembar.
- Sisa: 2.750 lembar.

Sisa yang negatif dibatasi menjadi nol.

### 6. Menghitung target jumlah hari

Target dasar preprocessing:

\[
jumlahHari=
\begin{cases}
0,&sisaPagu<ratasHarian\\
\left\lfloor\dfrac{sisaPagu}{ratasHarian}\right\rfloor,&sisaPagu\ge ratasHarian
\end{cases}
\]

Contoh:

| Sisa kas | Rata-rata harian | Perhitungan | Target |
|---:|---:|---|---:|
| 200 | 500 | Kas kurang dari satu hari | 0 |
| 499 | 500 | Kas kurang dari satu hari | 0 |
| 500 | 500 | floor(500 / 500) | 1 |
| 2.750 | 500 | floor(2.750 / 500) | 5 |

Tanggal habis kasar:

\[
tanggalHabis=updated+jumlahHari
\]

### 7. Menciptakan fitur tren

Fitur rolling menggunakan data sebelumnya dan tidak memasukkan hari saat ini:

- `rolling_7d`
- `rolling_14d`
- `rolling_30d`
- `rolling_std_7d`
- `rolling_std_14d`

Contoh:

\[
rolling7=\text{rata-rata 7 nilai selisihLMB sebelumnya}
\]

\[
rollingStd7=\text{standar deviasi 7 nilai sebelumnya}
\]

Fitur lag:

- `lag_1_ratas`
- `lag_7_ratas`
- `lag_14_ratas`
- `lag_7_sisa_pagu`

Contoh:

\[
lag1Ratas=ratasHarian_{t-1}
\]

Fitur rasio:

\[
rolling7Ratio=\frac{rolling7}{rolling14}
\]

\[
trend7Ratio=\frac{selisihLmbSaatIni}{rolling7}
\]

\[
trend14Ratio=\frac{selisihLmbSaatIni}{rolling14}
\]

\[
eventUplift=\frac{rolling7}{rolling30}
\]

### 8. Menciptakan fitur kalender

Skrip:

- [backend/scripts/calendar_features.py](backend/scripts/calendar_features.py)

Fitur utama:

- `is_weekend`: Sabtu atau Minggu.
- `is_payday`: jatuh pada tanggal gajian.
- `is_holiday`: jatuh pada hari libur nasional.
- `days_to_payday`: jarak menuju gajian.
- `days_since_payday`: jarak sejak gajian.
- `is_near_holiday_3d`: berada dalam jendela ±3 hari libur.
- `payday_cluster_flag`: berada dalam ±3 hari dari gajian.
- `holiday_count_next_7`: jumlah hari libur dalam tujuh hari berikutnya.

Tanggal gajian default adalah tanggal 25.
Jika tanggal 25 Sabtu, dipindahkan ke Jumat sebelumnya.
Jika Minggu, dipindahkan dua hari ke Jumat sebelumnya.
Konfigurasi `last_workday` memilih hari kerja terakhir bulan.

Hari libur diambil dengan urutan:

1. Cache tabel `holiday_cache`.
2. API Calendarific jika API key tersedia.
3. Daftar fallback yang disimpan di kode.

### 9. Encoding siklis

Karena bulan dan hari bersifat siklis, digunakan encoding sinus/cosinus:

\[
hariSin=\sin\left(\frac{2\pi hari}{31}\right),
\quad
hariCos=\cos\left(\frac{2\pi hari}{31}\right)
\]

\[
bulanSin=\sin\left(\frac{2\pi bulan}{12}\right),
\quad
bulanCos=\cos\left(\frac{2\pi bulan}{12}\right)
\]

\[
hariKeSin=\sin\left(\frac{2\pi hariKe}{365}\right),
\quad
hariKeCos=\cos\left(\frac{2\pi hariKe}{365}\right)
\]

Encoding ini juga berlaku untuk hari dalam minggu.

### 10. Fitur interaksi

Beberapa kombinasi fitur dibuat untuk menangkap kondisi khusus:

- Weekend dikalikan rata-rata harian.
- Payday dikalikan sisa pagu.
- Holiday dikalikan rata-rata harian.
- Weekend/payday/holiday dikalikan trend tujuh hari.
- Payday dikalikan weekday sinus.
- Weekend dikalikan standar deviasi rolling tujuh hari.

## Training Model

Skrip utama:

- [backend/scripts/train_model.py](backend/scripts/train_model.py)

### Fitur model

Model menggunakan 48 fitur yang tersimpan di `backend/models/fitur.pkl`.
Kelompok utamanya:

- Sisa kas dan penggunaan.
- Kalender.
- Rolling historis.
- Lag.
- Rasio trend.
- Fitur interaksi.

### Pembagian data

Pembagian dilakukan per TID, bukan acak:

- 80% data awal untuk training.
- 20% data akhir untuk testing.

Contoh TID dengan 100 hari:

- Hari 1–80: training.
- Hari 81–100: testing.

TID yang memiliki kurang dari lima baris dilewati.

### Penyaringan data

Sebelum training:

- Target kosong dibuang.
- Rata-rata harian nol dibuang.
- Target negatif dibuang.
- Missing value fitur diisi median.
- `selisih_lmb` dan `ratas_harian` dibatasi dengan winsorization 1%–99%.

### Scaling

Scaling:

\[
z=\frac{x-\mu}{\sigma}
\]

Scaler disimpan sebagai `backend/models/scaler.pkl`.

### Model

Model utama adalah:

- LightGBM Regressor

Parameter:

```text
objective: regression
n_estimators: 500
learning_rate: 0.05
max_depth: 8
num_leaves: 31
min_child_samples: 20
subsample: 0.8
colsample_bytree: 0.8
random_state: 42
n_jobs: -1
```

Jika LightGBM gagal, skrip mencoba Random Forest:

```text
n_estimators: 500
max_depth: 15
min_samples_split: 5
min_samples_leaf: 5
max_features: sqrt
random_state: 42
n_jobs: -1
```

## Prediksi Realtime

Skrip:

- [backend/scripts/predict_realtime.py](backend/scripts/predict_realtime.py)

Urutan prediksi:

1. Membaca tanggal maksimum pada tabel sumber.
2. Menentukan tahun dan bulan terbaru.
3. Mengambil daftar TID aktif pada bulan tersebut.
4. Membaca satu baris preprocessing terbaru untuk masing-masing TID.
5. Memvalidasi bahwa semua fitur model tersedia.
6. Mengisi fitur kosong dengan median.
7. Menjalankan prediksi model.
8. Membulatkan prediksi ke atas.
9. Menjamin prediksi tidak negatif.
10. Menjaga kasus mendekati nol.
11. Mensimulasikan lonjakan.
12. Menentukan status.
13. Menyimpan ke `hasil_prediksi`.

Prediksi model:

\[
prediksiHariModel=\max(\lceil modelPredict(X)\rceil,0)
\]

Kasus mendekati nol:

\[
sisaPagu<ratasHarian
\Rightarrow prediksiHariModel=0
\]

Tanggal habis:

\[
tanggalHabis=updated+prediksiHari
\]

## Status ATM

Status ditentukan dari hasil akhir `prediksi_hari`:

| Prediksi akhir | Status |
|---:|---|
| 0–1 hari | 🔴 Kritis |
| 2–3 hari | 🟠 Waspada |
| Lebih dari 3 hari | 🟢 Aman |

## Analisis Lonjakan Historis

Skrip:

- [backend/app/services/spike_service.py](backend/app/services/spike_service.py)

Jenis kejadian:

- Payday.
- Periode sekitar gajian, ±3 hari.
- Akhir pekan.
- Hari libur nasional.
- Periode sekitar libur, ±3 hari.

Untuk setiap TID dan jenis kejadian:

\[
upliftRatio=
\frac{
median(selisihLmb_{kejadian})
}{
median(selisihLmb_{bukanKejadian})
}
\]

Contoh:

- Median penarikan hari gajian: 900 lembar.
- Median hari biasa: 600 lembar.
- Uplift: 900 / 600 = 1.5.

Artinya penarikan pada kejadian diperkirakan 50% lebih tinggi.

Sinyal lonjakan hanya dipakai jika:

- Minimal 4 periode kejadian tersedia.
- Minimal 7 hari baseline tersedia.
- Median baseline lebih dari nol.
- Uplift ratio minimal 1.5.

Klasifikasi risiko:

- `Sedang`: uplift 1.5–1.99 atau bukti kurang kuat.
- `Tinggi`: uplift minimal 2.0 dan minimal 6 periode kejadian.

## Simulasi Penyesuaian Hari

Jika prediksi model adalah 10 hari dan konsumsi normal adalah:

\[
normalPerHari=\frac{sisaPagu}{prediksiModel}
\]

Dengan sisa 5.000 lembar:

\[
normalPerHari=\frac{5000}{10}=500
\]

Jika pada payday uplift ratio adalah 1.5:

\[
konsumsiHari=500\times1.5=750
\]

Selama horizon prediksi, sistem mengurangi saldo aktual untuk setiap hari:

\[
sisaSisa=sisaSisa-konsumsiHari
\]

Hari berhenti dihitung pada hari pertama saldo tidak cukup untuk konsumsi hari berikutnya.

Jika tidak ada lonjakan dalam horizon prediksi, prediksi model tidak berubah.

## Metrik Evaluasi

Metrik:

\[
MAE=\frac{1}{n}\sum|y-yPrediksi|
\]

\[
RMSE=\sqrt{\frac{1}{n}\sum(y-yPrediksi)^2}
\]

\[
MAPE=\frac{100}{n}\sum
\left|
\frac{y-yPrediksi}{y}
\right|
\]

\[
R^2=1-\frac{\sum(y-yPrediksi)^2}
{\sum(y-\bar y)^2}
\]

Hasil evaluasi terbaru disimpan di:

- [backend/visualizations/reports/model_evaluation_latest.json](backend/visualizations/reports/model_evaluation_latest.json)
- [backend/visualizations/reports/model_evaluation_latest.md](backend/visualizations/reports/model_evaluation_latest.md)
- [backend/visualizations/reports/feature_importance.csv](backend/visualizations/reports/feature_importance.csv)

Hasil terbaru:

| Metrik | Nilai |
|---|---:|
| Data | 105.187 baris |
| Training | 83.985 baris |
| Testing | 21.202 baris |
| MAE | 0.3264 hari |
| RMSE | 1.2830 hari |
| R² | 0.9661 |
| Median absolute error | 0.2062 hari |
| MAPE | 9.64% |
| Error ≤1 hari | 97.72% |
| Error ≤2 hari | 99.10% |
| Error ≤3 hari | 99.38% |

Baseline rule bisnis memiliki MAE lebih rendah pada hasil terbaru:

- Baseline MAE: 0.1530 hari.
- Model MAE: 0.3264 hari.
- Namun model memiliki RMSE dan R² yang lebih baik.
- Nilai ini tidak berarti model selalu salah pada seluruh prediksi; metrik dihitung pada distribusi test yang berbeda.

## Frontend dan API

### Endpoint backend

| Endpoint | Fungsi |
|---|---|
| `GET /` | Status dasar backend |
| `GET /api/health` | Health check |
| `GET /api/predictions` | Semua prediksi ATM |
| `GET /api/predictions/{tid}` | Prediksi satu TID |
| `GET /api/predictions/{tid}/history?days=7` | Riwayat saldo 1–30 hari |
| `GET /api/spike-alerts?days=3` | Peringatan lonjakan 1–7 hari |
| `/docs` | Swagger dokumentasi |

### Frontend

Controller:

- [frontend/app/Http/Controllers/DashboardController.php](frontend/app/Http/Controllers/DashboardController.php)

Service API:

- [frontend/app/Services/ApiService.php](frontend/app/Services/ApiService.php)

Dashboard:

- [frontend/resources/views/dashboard.blade.php](frontend/resources/views/dashboard.blade.php)

Frontend memanggil FastAPI secara hardcoded ke:

```text
http://127.0.0.1:8001
```

Jika backend berpindah host atau port, ubah base URL di `ApiService.php`.

## Scheduler Otomatis

Skrip:

- [backend/app/scheduler.py](backend/app/scheduler.py)

### Prediksi realtime

Default setiap 15 menit:

1. Jalankan preprocessing.
2. Cek periode dan TID aktif.
3. Jalankan prediksi.
4. Bersihkan dan isi ulang/replace `hasil_prediksi`.

Perilaku saat tidak ada data baru:

- Prediksi dapat dilewati.
- `hasil_prediksi` tetap berisi prediksi terakhir.

### Retraining

Default Minggu pukul 02.00 WIB:

1. Full preprocessing.
2. Training ulang model.
3. Prediksi ulang menggunakan model baru.
4. Simpan model dan laporan evaluasi baru.

## Konfigurasi Environment

Contoh ada di [backend/.env.example](backend/.env.example).

Variabel penting:

```env
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=
DB_NAME=PT_BGI

SOURCE_TABLE=data_2026
PAYDAY_DATE=25
CALENDARIFIC_API_KEY=
HOLIDAY_COUNTRY=ID

PREDICT_INTERVAL_MINUTES=15
PREDICT_WINDOW_DAYS=31
RETRAIN_DAY_OF_WEEK=sun
RETRAIN_HOUR=2
```

Catatan:

- Jangan commit `.env`.
- Jangan masukkan password database ke dokumentasi atau repository.
- `PREDICT_WINDOW_DAYS` bukan sumber utama prediksi saat ini, tetapi 31 harus dipertahankan minimum untuk rolling 30 hari.

## Cara Menjalankan

### Backend

```powershell
cd C:\BGI\Implementasi_ML\Prediksi_ATM1\backend
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

python scripts\data_preprocessing.py
python scripts\train_model.py
python scripts\predict_realtime.py

uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Urutan pertama kali:

1. Pastikan MySQL aktif.
2. Pastikan tabel sumber tersedia.
3. Jalankan preprocessing.
4. Jalankan training.
5. Jalankan prediksi realtime.
6. Jalankan backend.

### Frontend

```powershell
cd C:\BGI\Implementasi_ML\Prediksi_ATM1\frontend
composer install
copy .env.example .env
php artisan key:generate
npm install
npm run build
php artisan serve --host 127.0.0.1 --port 8000
```

Untuk database SQLite Laravel:

```powershell
New-Item -ItemType File -Path database/database.sqlite -Force
php artisan migrate
```

## Startup Production yang Disarankan

Jalankan backend dan frontend sebagai service terpisah.

Urutan startup:

1. Database MySQL.
2. Backend FastAPI.
3. Frontend Laravel.

Scheduler backend dimulai saat FastAPI lifecycle berjalan.

## Pemeliharaan Rutin

### Harian

- Cek FastAPI dan Laravel tetap aktif.
- Cek tabel `hasil_prediksi` diperbarui.
- Cek waktu `prediksi_at`.
- Cek data source terbaru.

### Mingguan

- Pantau laporan model terbaru.
- Bandingkan MAE, RMSE, dan R².
- Cek distribusi prediksi kritis, waspada, dan aman.
- Pastikan retraining berhasil.

### Tahunan

- Perbarui fallback libur nasional.
- Verifikasi aturan payday.
- Pastikan API Calendarific aktif jika digunakan.
- Periksa apakah format data mentah berubah.

## Titik yang Perlu Diperhatikan Saat Maintenance

### Target tidak selalu konsisten

Ada perbedaan logika pada validasi target:

- Preprocessing memakai `floor(sisa/rata-rata)`.
- Fungsi validasi juga memiliki bentuk `floor(sisa/rata-rata) - 1`.
- Target asli tetap dipakai untuk training.

Jika ingin mengubah formula target, dampaknya sangat besar karena:

- Target training berubah.
- Retraining ulang diperlukan.
- Model lama tidak boleh dipakai sembarangan.

### Perubahan data mentah

Jika:

- Nama kolom berubah.
- Format `updated` berubah.
- Nilai counter LMB berubah skala.
- Refill tidak lagi berjarak lebih dari 300.

Maka preprocessing dan lonjakan harus diuji ulang.

### Perubahan TID

Kode membersihkan format TID dengan menghapus:

- Spasi di awal/akhir.
- Akhiran `.0`.

TID tetap sebaiknya disimpan sebagai string.

### Perubahan tahun libur

Fallback hanya berisi data 2026 pada implementasi saat ini.
Untuk tahun lain:

- API Calendarific sebaiknya digunakan.
- Cache database sebaiknya tersedia.
- Jika API dan cache gagal, fallback bisa kosong.

### Data lama atau data kosong

Peringatan lonjakan menandai data sebagai stale jika lebih lama dari dua hari.
Jika tidak ada riwayat:

- Peringatan lonjakan tidak dibuat.
- Prediksi model masih bisa berjalan.

## Troubleshooting

### Backend tidak dapat dijangkau

Periksa:

1. MySQL berjalan.
2. `.env` backend benar.
3. Port 8001 tidak dipakai proses lain.
4. Virtual environment aktif.

### Dashboard kosong

Periksa:

1. `/api/health`.
2. `/api/predictions`.
3. Tabel `hasil_prediksi` berisi baris.
4. Preprocessing sudah dijalankan.
5. Model, scaler, dan fitur tersedia.

### Prediksi semua menjadi nol

Kemungkinan:

- `sisa_pagu` kurang dari `ratas_harian`.
- `ratas_harian` bernilai nol.
- Counter LMB reset tidak terdeteksi sebagai refill.
- Format sumber salah.

### Lonjakan tidak muncul

Kemungkinan:

- Median baseline nol.
- Kurang dari empat periode kejadian.
- Uplift kurang dari 1.5.
- Cache/libur tidak memuat tahun yang dicari.
- `tanggal` historis kosong atau invalid.

### Retraining gagal

Periksa:

1. Data preprocessing minimal cukup.
2. Setiap kolom fitur tersedia.
3. LightGBM terpasang dengan benar.
4. Scikit-learn kompatibel.
5. MySQL memiliki hak tulis.
6. Folder `models` dapat ditulis.

## Aturan Perubahan yang Disarankan

Perubahan berikut harus dianggap sebagai perubahan model, bukan sekadar perubahan UI:

- Formula sisa kas.
- Formula rata-rata harian.
- Penyaringan hari penarikan.
- Formula target.
- Daftar fitur.
- Pembagian training/testing.
- Parameter model.
- Formula uplift.
- Formula status.
- Ambang minimum 1, 2, atau 3 hari.

Setelah perubahan tersebut, minimal lakukan:

1. Full preprocessing.
2. Retraining.
3. Evaluasi model.
4. Pengujian prediksi satu TID.
5. Pengujian API.
6. Pengujian dashboard.

## Ringkasan Pemahaman Cepat

- `total_lmb` adalah counter lembar yang sudah ditarik.
- Naik berarti penarikan.
- Turun drastis berarti refill.
- Rata-rata dihitung dari hari penarikan aktif.
- Sisa kas = pagu dikurangi total counter LMB.
- Target dasar = sisa kas dibagi rata-rata harian.
- ML mempelajari pola temporer dan deviasi dari target dasar.
- Payday, akhir pekan, dan hari libur dapat mempercepat konsumsi.
- Prediksi model dapat disesuaikan turun karena lonjakan historis.
- Status diputuskan dari jumlah hari akhir.
- Dashboard membaca hasil yang sudah disimpan, bukan menghitung model langsung.

## File Sumber Utama

- `backend/scripts/data_preprocessing.py`
- `backend/scripts/calendar_features.py`
- `backend/scripts/train_model.py`
- `backend/scripts/predict_realtime.py`
- `backend/app/services/spike_service.py`
- `backend/app/services/prediction_service.py`
- `backend/app/api/routes/predictions.py`
- `backend/app/scheduler.py`
- `frontend/app/Http/Controllers/DashboardController.php`
- `frontend/app/Services/ApiService.php`
- `frontend/resources/views/dashboard.blade.php`
