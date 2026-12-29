#!/usr/bin/env python
"""
Prediksi Realtime ATM (Filter Bulan Aktif Terbaru)
--------------------------------------------------
Alur:
  1. Deteksi tahun & bulan paling akhir (terbaru) dari SOURCE_TABLE (mendukung format tanggal campuran).
  2. Ambil daftar TID yang aktif HANYA pada bulan terbaru tersebut.
  3. Baca 1 baris terbaru per TID dari preprocessing (khusus bulan terbaru).
  4. Validasi fitur sesuai model.
  5. Load model -> predict.
  6. Bersihkan sisa prediksi bulan lama di hasil_prediksi & simpan prediksi bulan aktif (1 baris per TID).
"""

# LightGBM versi yang digunakan masih meneruskan `force_all_finite`, yang
# diganti menjadi `ensure_all_finite` pada scikit-learn terbaru.
import sklearn.utils.validation

if not hasattr(sklearn.utils.validation, "_orig_check_array_patched"):
    _orig_check_array = sklearn.utils.validation.check_array

    def _patched_check_array(*args, **kwargs):
        if "force_all_finite" in kwargs:
            kwargs["ensure_all_finite"] = kwargs.pop("force_all_finite")
        return _orig_check_array(*args, **kwargs)

    sklearn.utils.validation.check_array = _patched_check_array
    sklearn.utils.validation._orig_check_array_patched = True

import json
import sys
import warnings
import os
from datetime import date, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import BigInteger, DateTime, Float, Integer, String, bindparam, text

warnings.filterwarnings("ignore")

# ----------------------------------------------------------
# PATH & KONFIGURASI
# ----------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR   = PROJECT_ROOT / "models"
SCRIPTS_DIR  = Path(__file__).resolve().parent

for p in [str(PROJECT_ROOT), str(SCRIPTS_DIR)]:
    if p not in sys.path:
        sys.path.insert(0, p)

from config.config import get_db_engine
from app.services.spike_service import (
    compute_spike_stats,
    group_spike_stats_by_tid,
    load_holidays_for_years,
    load_spike_history,
    simulate_spike_adjusted_days,
)

SOURCE_TABLE     = os.getenv("SOURCE_TABLE",     "data_2026")
PREPROCESS_TABLE = os.getenv("PREPROCESS_TABLE") or "preprocessing"
PREDICTION_TABLE = os.getenv("PREDICTION_TABLE") or "hasil_prediksi"
DT_COL           = "updated"

PAYDAY_DATE          = os.getenv("PAYDAY_DATE", "25")
CALENDARIFIC_API_KEY = os.getenv("CALENDARIFIC_API_KEY", "")
HOLIDAY_COUNTRY      = os.getenv("HOLIDAY_COUNTRY", "ID")
BUSINESS_RULE_FALLBACK_ENABLED = os.getenv("BUSINESS_RULE_FALLBACK_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}


def clean_tid(val) -> str:
    """Normalisasi format TID agar konsisten (hapus spasi dan akhiran .0)."""
    return str(val).strip().removesuffix(".0")


def business_rule_days(sisa_pagu, ratas_harian):
    """Hitung estimasi hari habis sampai mendekati 0."""
    if pd.isna(sisa_pagu) or pd.isna(ratas_harian):
        return 0

    sisa_pagu = float(sisa_pagu)
    ratas_harian = float(ratas_harian)
    if ratas_harian <= 0:
        return 0

    if sisa_pagu < ratas_harian:
        return 0

    return max(int(sisa_pagu / ratas_harian), 0)


def status_from_hari(hari):
    """Return label status tunggal yang dipakai seluruh layer."""
    if hari is None or pd.isna(hari):
        return "🟢 Aman"

    h = int(float(hari))
    if h <= 1:
        return "🔴 Kritis"
    if h <= 3:
        return "🟠 Waspada"
    return "🟢 Aman"


print(f"[CONFIG] SOURCE_TABLE        : {SOURCE_TABLE}")
print(f"[CONFIG] PREPROCESS_TABLE    : {PREPROCESS_TABLE}")
print(f"[CONFIG] PAYDAY_DATE         : {PAYDAY_DATE}")
print(f"[CONFIG] CALENDARIFIC_API_KEY: {'*SET*' if CALENDARIFIC_API_KEY else '(tidak diset — pakai fallback)'}")


# ==========================================================
# FITUR MODEL
# ==========================================================

def get_model_feature_list():
    feature_file = MODELS_DIR / "fitur.pkl"
    if feature_file.exists():
        return joblib.load(feature_file)
    try:
        from train_model import FITUR_ML
        return FITUR_ML
    except Exception:
        raise FileNotFoundError(
            "File model belum dibuat. Jalankan train_model.py terlebih dahulu."
        )


FITUR_ML = get_model_feature_list()


# ==========================================================
# 1. CEK DATA RAW (KHUSUS BULAN & TAHUN PALING TERBARU)
# ==========================================================

def check_new_raw(engine) -> tuple:
    """Deteksi bulan terbaru di SOURCE_TABLE mengikuti format asli data mentah."""
    df_dates = pd.read_sql(
        f"SELECT DISTINCT {DT_COL} FROM {SOURCE_TABLE} WHERE {DT_COL} IS NOT NULL",
        con=engine
    )
    if df_dates.empty:
        return None, [], False

    # Parsing otomatis format campuran ('9/10/2026 9:45' maupun '2026-10-30 23:45:00')
    df_dates["parsed_ts"] = pd.to_datetime(df_dates[DT_COL], format="mixed", errors="coerce")
    df_dates = df_dates.dropna(subset=["parsed_ts"])

    if df_dates.empty:
        return None, [], False

    max_ts = df_dates["parsed_ts"].max()
    active_year = int(max_ts.year)
    active_month = int(max_ts.month)

    # Ambil seluruh string tanggal mentah yang termasuk ke bulan & tahun terbaru
    raw_dates_active = df_dates.loc[
        (df_dates["parsed_ts"].dt.year == active_year) &
        (df_dates["parsed_ts"].dt.month == active_month),
        DT_COL
    ].tolist()

    if not raw_dates_active:
        return None, [], False

    query_tids = text(f"""
        SELECT DISTINCT tid 
        FROM {SOURCE_TABLE}
        WHERE {DT_COL} IN :raw_dates
    """).bindparams(bindparam("raw_dates", expanding=True))

    df_tids = pd.read_sql(query_tids, con=engine, params={"raw_dates": raw_dates_active})
    tids = df_tids["tid"].tolist()

    if not tids:
        print(f"[RAW] Tidak ada data pada periode {active_month:02d}-{active_year} di {SOURCE_TABLE}.")
        return None, [], False

    print(f"[RAW] Periode aktif terdeteksi : {active_month:02d}-{active_year} (Maks: {max_ts})")
    print(f"[RAW] Total {len(tids)} TID aktif ditemukan pada periode tersebut.")
    return max_ts, tids, True


# ==========================================================
# 2. LOAD DATA DARI preprocessing (1 baris terbaru per TID di bulan aktif)
# ==========================================================

def load_latest_from_preprocessing(engine, max_ts: pd.Timestamp) -> pd.DataFrame:
    """
    Baca 1 baris terbaru per TID dari tabel preprocessing khusus untuk bulan & tahun terbaru.
    Data bulan-bulan lama tetap aman di tabel untuk kebutuhan training model.
    """
    active_year = int(max_ts.year)
    active_month = int(max_ts.month)

    print("=" * 70)
    print(f"LOAD DATA TERBARU PER TID (PERIODE {active_month:02d}-{active_year})")
    print("=" * 70)

    query = text(f"""
        SELECT t.*
        FROM {PREPROCESS_TABLE} t
        INNER JOIN (
            SELECT tid, MAX({DT_COL}) AS max_updated
            FROM {PREPROCESS_TABLE}
            WHERE YEAR({DT_COL}) = :yr AND MONTH({DT_COL}) = :mo
            GROUP BY tid
        ) latest
        ON t.tid = latest.tid
        AND t.{DT_COL} = latest.max_updated
    """)
    df = pd.read_sql(query, con=engine, params={"yr": active_year, "mo": active_month})
    
    # Jaga-jaga jika ada 2 record pada detik yang sama persis untuk 1 TID
    if not df.empty:
        df["tid"] = df["tid"].apply(clean_tid)
        df = df.drop_duplicates(subset=["tid"], keep="last")

    print(f"Data dimuat       : {len(df)} TID unik, {len(df.columns)} kolom")
    print(f"Timestamp terbaru : {df[DT_COL].max() if not df.empty else 'kosong'}")
    return df


# ==========================================================
# 3. FILTER HANYA TID TERDAMPAK
# ==========================================================

def filter_affected_tids(df: pd.DataFrame, affected_tids: list) -> pd.DataFrame:
    """Ambil hanya baris untuk TID yang aktif di bulan terbaru (normalisasi format .0)."""
    affected_tids_str = {clean_tid(t) for t in affected_tids}
    df_copy = df.copy()
    df_copy["tid"] = df_copy["tid"].apply(clean_tid)

    df_filtered = df_copy[df_copy["tid"].isin(affected_tids_str)].copy()
    print(f"\n[Filter] {len(df_filtered)} dari {len(df)} TID siap diprediksi.")
    return df_filtered


# ==========================================================
# 4. VALIDASI FITUR
# ==========================================================

def validate_features(df: pd.DataFrame) -> pd.DataFrame:
    """Validasi ketersediaan fitur dan isi missing value dengan median."""
    if df.empty:
        raise ValueError("Tidak ada data untuk diprediksi.")

    df = df.copy()
    df[DT_COL] = pd.to_datetime(df[DT_COL], errors="coerce")

    missing_cols = [col for col in FITUR_ML if col not in df.columns]
    if missing_cols:
        raise ValueError(
            f"Kolom fitur tidak ditemukan: {missing_cols}\n"
            "Pastikan data_preprocessing.py sudah dijalankan."
        )

    for col in FITUR_ML:
        df[col] = pd.to_numeric(df[col], errors="coerce")
        if df[col].isna().any():
            df[col] = df[col].fillna(df[col].median())

    print(f"\nValidasi fitur : {len(FITUR_ML)} fitur siap | {len(df)} TID")
    return df


# ==========================================================
# 5. LOAD MODEL
# ==========================================================

def load_model():
    """Memuat model, scaler, dan daftar fitur dari disk."""
    model_path  = MODELS_DIR / "model_prediksi_habis.pkl"
    scaler_path = MODELS_DIR / "scaler.pkl"
    fitur_path  = MODELS_DIR / "fitur.pkl"

    for p in [model_path, scaler_path, fitur_path]:
        if not p.exists():
            raise FileNotFoundError(
                f"File model tidak ditemukan: {p}\n"
                "Jalankan train_model.py terlebih dahulu."
            )

    model  = joblib.load(model_path)
    scaler = joblib.load(scaler_path)
    fitur  = joblib.load(fitur_path)
    print(f"\n✅ Model dimuat : {model_path.name} | {len(fitur)} fitur")
    return model, scaler, fitur


# ==========================================================
# 6. PREDIKSI
# ==========================================================

def normalize_prediction_days(df: pd.DataFrame) -> pd.DataFrame:
    """Pastikan nilai prediksi_hari berupa integer non-negatif yang valid."""
    df = df.copy()
    if "prediksi_hari" not in df.columns:
        return df

    df["prediksi_hari"] = pd.to_numeric(df["prediksi_hari"], errors="coerce").fillna(0)
    df["prediksi_hari"] = np.maximum(df["prediksi_hari"], 0).astype(int)
    return df


def assign_threshold(df: pd.DataFrame) -> pd.DataFrame:
    """Tetapkan label status berdasarkan prediksi_hari."""
    df = df.copy()
    df["prediksi_hari"] = pd.to_numeric(df["prediksi_hari"], errors="coerce").fillna(0)
    df["threshold"] = df["prediksi_hari"].apply(status_from_hari)
    return df


def apply_business_rule_fallback(df: pd.DataFrame) -> pd.DataFrame:
    """Tetap memakai hasil model sepenuhnya."""
    df = df.copy()
    print("  ℹ️  Business rule fallback OFF — memakai hasil model saja")
    return assign_threshold(df)


def apply_spike_integration(
    df: pd.DataFrame,
    engine=None,
    spike_history: pd.DataFrame | None = None,
    holidays: set[date] | None = None,
) -> pd.DataFrame:
    """Integrasikan faktor lonjakan historis ke simulasi prediksi_hari per TID."""
    df = df.copy()
    df["prediksi_hari"] = pd.to_numeric(df["prediksi_hari"], errors="coerce").fillna(0).astype(int)
    df["prediksi_hari_model"] = df["prediksi_hari"].astype(int)
    df["spike_risk_level"] = None
    df["spike_uplift_ratio"] = np.nan
    df["spike_event_label"] = None
    df["spike_date"] = None

    if df.empty:
        return df

    if spike_history is None:
        try:
            db_engine = engine if engine is not None else get_db_engine()
            spike_history = load_spike_history(db_engine)
        except Exception as exc:
            print(f"  ⚠️  Integrasi lonjakan dilewati (riwayat tidak tersedia): {exc}")
            return df

    if spike_history.empty:
        return df

    if holidays is None:
        years: set[int] = set()
        if "tanggal" in spike_history.columns:
            hist_years = pd.to_datetime(spike_history["tanggal"], errors="coerce").dropna().dt.year.unique()
            years.update(int(y) for y in hist_years)
        pred_dates = pd.to_datetime(df[DT_COL], errors="coerce").dropna()
        if not pred_dates.empty:
            min_yr = int(pred_dates.dt.year.min())
            max_yr = int(pred_dates.dt.year.max()) + 1
            years.update(range(min_yr, max_yr + 1))
        try:
            db_engine = engine if engine is not None else get_db_engine()
            holidays = load_holidays_for_years(db_engine, years)
        except Exception:
            holidays = set()

    stats, _, _ = compute_spike_stats(
        history=spike_history,
        payday_config=PAYDAY_DATE,
        holidays=holidays,
    )
    tid_stats_map = group_spike_stats_by_tid(stats)

    adjusted_count = 0
    flagged_count = 0
    for idx, row in df.iterrows():
        tid_key = clean_tid(row["tid"])
        tid_stats = tid_stats_map.get(tid_key)
        if not tid_stats:
            continue

        row_dt = pd.to_datetime(row[DT_COL], errors="coerce")
        if pd.isna(row_dt):
            continue

        sim = simulate_spike_adjusted_days(
            base_days=int(row["prediksi_hari_model"]),
            sisa_pagu=float(row.get("sisa_pagu", 0) or 0),
            ratas_harian=float(row.get("ratas_harian", 0) or 0),
            start_date=row_dt.date(),
            tid_stats=tid_stats,
            holidays=holidays,
            payday_config=PAYDAY_DATE,
        )
        new_days = int(sim["adjusted_days"])
        if new_days != int(row["prediksi_hari_model"]):
            adjusted_count += 1
        if sim["spike_risk_level"] is not None:
            flagged_count += 1

        df.at[idx, "prediksi_hari"] = new_days
        df.at[idx, "spike_risk_level"] = sim["spike_risk_level"]
        df.at[idx, "spike_uplift_ratio"] = (
            float(sim["spike_uplift_ratio"]) if sim["spike_uplift_ratio"] is not None else np.nan
        )
        df.at[idx, "spike_event_label"] = sim["spike_event_label"]
        df.at[idx, "spike_date"] = sim["spike_date"]

    df = normalize_prediction_days(df)
    df["tanggal_habis"] = (
        pd.to_datetime(df[DT_COL]) +
        pd.to_timedelta(df["prediksi_hari"], unit="D")
    ).dt.strftime("%d-%m-%Y")
    df = assign_threshold(df)

    print(
        f"  ⚡ Integrasi lonjakan: {flagged_count} ATM terindikasi lonjakan, "
        f"{adjusted_count} ATM disesuaikan estimasi harinya"
    )
    return df


def predict(
    df: pd.DataFrame,
    model,
    scaler,
    fitur: list,
    engine=None,
    spike_history: pd.DataFrame | None = None,
    holidays: set[date] | None = None,
    integrate_spikes: bool = True,
) -> pd.DataFrame:
    """Jalankan prediksi jumlah_hari, integrasi lonjakan, dan hitung tanggal_habis."""
    print("\n" + "=" * 70)
    print("PREDIKSI")
    print("=" * 70)

    fitur_kurang = [f for f in fitur if f not in df.columns]
    if fitur_kurang:
        raise ValueError(f"Kolom fitur tidak tersedia: {fitur_kurang}")

    X = df[fitur].copy()
    for col in fitur:
        if X[col].isna().any():
            X[col] = X[col].fillna(X[col].median() if len(X) > 0 else 0)

    X_scaled      = scaler.transform(X)
    prediksi_hari = np.maximum(np.ceil(model.predict(X_scaled)).astype(int), 0)

    df = df.copy()
    # Sisa saldo kas aktual fisik yang ada di mesin ATM:
    # Kapasitas pagu dikurangi akumulasi lembar yang sudah ditarik
    if "pagu_existing" in df.columns and "total_lmb" in df.columns:
        df["sisa_pagu"] = (df["pagu_existing"] - df["total_lmb"]).clip(lower=0).astype(int)

    # Logika mendekati 0: jika saldo kas tersisa kurang dari 1 hari penarikan rata-rata,
    # maka mesin ATM tidak akan cukup untuk 1 hari (status habis hari ini / 0 hari)
    if "sisa_pagu" in df.columns and "ratas_harian" in df.columns:
        near_zero_mask = df["sisa_pagu"] < df["ratas_harian"]
        prediksi_hari = np.where(near_zero_mask, 0, prediksi_hari)

    df["prediksi_hari"] = prediksi_hari
    df = normalize_prediction_days(df)
    df["prediksi_hari_model"] = df["prediksi_hari"].astype(int)
    df["tanggal_habis"] = (
        pd.to_datetime(df[DT_COL]) +
        pd.to_timedelta(df["prediksi_hari"], unit="D")
    ).dt.strftime("%d-%m-%Y")
    df["prediksi_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    df = assign_threshold(df)

    if integrate_spikes:
        df = apply_spike_integration(
            df,
            engine=engine,
            spike_history=spike_history,
            holidays=holidays,
        )

    kolom_tampil = [
        "tid", DT_COL, "sisa_pagu", "ratas_harian",
        "prediksi_hari_model", "prediksi_hari", "spike_risk_level", "tanggal_habis",
    ]
    kolom_ada = [k for k in kolom_tampil if k in df.columns]
    print("\n📊 HASIL PREDIKSI (20 ATM TERAWAL):")
    print(df[kolom_ada].head(20).to_string())
    print(f"\n📊 STATISTIK:")
    print(f"  Total ATM         : {len(df)}")
    print(f"  Rata-rata prediksi: {df['prediksi_hari'].mean():.1f} hari")
    print(f"  Min prediksi      : {df['prediksi_hari'].min()} hari")
    print(f"  Max prediksi      : {df['prediksi_hari'].max()} hari")
    print(f"\n📊 DISTRIBUSI STATUS (log only):")
    print(df["threshold"].value_counts().to_string() if "threshold" in df.columns else "(threshold tidak disimpan)")

    return df


# ==========================================================
# 7. SIMPAN KE hasil_prediksi (HANYA BULAN AKTIF TERBARU)
# ==========================================================

def ensure_prediction_table_schema(conn) -> None:
    """Pastikan tabel hasil_prediksi punya kolom sesuai skema terbaru."""
    conn.execute(text(f"""
        CREATE TABLE IF NOT EXISTS {PREDICTION_TABLE} (
            tid                 VARCHAR(50) PRIMARY KEY,
            {DT_COL}            DATETIME,
            total_lmb           BIGINT,
            pagu_existing       BIGINT,
            sisa_pagu           BIGINT,
            ratas_harian        INT,
            selisih_lmb         INT NULL,
            prediksi_hari_model INT NULL,
            prediksi_hari       INT,
            spike_risk_level    VARCHAR(20) NULL,
            spike_uplift_ratio  FLOAT NULL,
            spike_event_label   VARCHAR(100) NULL,
            spike_date          VARCHAR(20) NULL,
            tanggal_habis       VARCHAR(20),
            prediksi_at         DATETIME
        )
    """))

    existing_cols = {
        row[0]
        for row in conn.execute(text("""
            SELECT COLUMN_NAME
            FROM information_schema.columns
            WHERE table_schema = DATABASE()
              AND table_name = :table_name
        """), {"table_name": PREDICTION_TABLE}).fetchall()
    }

    required_columns = {
        "selisih_lmb": "ALTER TABLE {table_name} ADD COLUMN selisih_lmb INT NULL",
        "prediksi_hari_model": "ALTER TABLE {table_name} ADD COLUMN prediksi_hari_model INT NULL",
        "spike_risk_level": "ALTER TABLE {table_name} ADD COLUMN spike_risk_level VARCHAR(20) NULL",
        "spike_uplift_ratio": "ALTER TABLE {table_name} ADD COLUMN spike_uplift_ratio FLOAT NULL",
        "spike_event_label": "ALTER TABLE {table_name} ADD COLUMN spike_event_label VARCHAR(100) NULL",
        "spike_date": "ALTER TABLE {table_name} ADD COLUMN spike_date VARCHAR(20) NULL",
    }

    for col_name, ddl_template in required_columns.items():
        if col_name not in existing_cols:
            conn.execute(text(ddl_template.format(table_name=PREDICTION_TABLE)))


def save_predictions(df: pd.DataFrame) -> None:
    """
    Simpan hasil prediksi terbaru ke tabel hasil_prediksi.
    Menghapus data sisa bulan-bulan lama agar dashboard murni menampilkan bulan aktif.
    """
    print(f"\n💾 Menyimpan hasil prediksi bulan aktif ke '{PREDICTION_TABLE}'...")

    kolom_simpan = [
        "tid", DT_COL, "total_lmb", "pagu_existing", "sisa_pagu",
        "ratas_harian", "selisih_lmb", "prediksi_hari_model", "prediksi_hari",
        "spike_risk_level", "spike_uplift_ratio", "spike_event_label",
        "spike_date", "tanggal_habis", "prediksi_at",
    ]
    kolom_ada = [k for k in kolom_simpan if k in df.columns]
    df_save   = df[kolom_ada].copy()

    # Pastikan 100% unik per TID (1 baris per mesin ATM)
    df_save["tid"] = df_save["tid"].apply(clean_tid)
    df_save = df_save.drop_duplicates(subset=["tid"], keep="last")

    # Cast tipe data
    df_save[DT_COL]          = pd.to_datetime(df_save[DT_COL])
    df_save["tanggal_habis"] = df_save["tanggal_habis"].astype(str)
    df_save["prediksi_at"]   = pd.to_datetime(df_save["prediksi_at"])

    for col in ["total_lmb", "pagu_existing", "sisa_pagu",
                "ratas_harian", "selisih_lmb", "prediksi_hari_model", "prediksi_hari"]:
        if col in df_save.columns:
            df_save[col] = (
                pd.to_numeric(df_save[col], errors="coerce").fillna(0).astype("int64")
            )

    if "spike_uplift_ratio" in df_save.columns:
        df_save["spike_uplift_ratio"] = pd.to_numeric(
            df_save["spike_uplift_ratio"], errors="coerce"
        ).astype("float64")

    dtype_map = {
        "tid":                 String(50),
        DT_COL:                DateTime(),
        "total_lmb":           BigInteger(),
        "pagu_existing":       BigInteger(),
        "sisa_pagu":           BigInteger(),
        "ratas_harian":        Integer(),
        "selisih_lmb":         Integer(),
        "prediksi_hari_model": Integer(),
        "prediksi_hari":       Integer(),
        "spike_risk_level":    String(20),
        "spike_uplift_ratio":  Float(),
        "spike_event_label":   String(100),
        "spike_date":          String(20),
        "tanggal_habis":       String(20),
        "prediksi_at":         DateTime(),
    }
    dtype_map = {k: v for k, v in dtype_map.items() if k in df_save.columns}

    staging_table = f"_staging_pred_{datetime.now().strftime('%Y%m%d%H%M%S')}"

    engine = get_db_engine()
    with engine.begin() as conn:
        # 1. Pastikan tabel hasil_prediksi punya skema baru
        ensure_prediction_table_schema(conn)

        # 2. Tulis ke staging
        df_save.to_sql(
            name=staging_table,
            con=conn,
            if_exists="replace",
            index=False,
            chunksize=500,
            dtype=dtype_map,
        )

        # 3. Bersihkan seluruh isi dashboard lama (menghilangkan sisa bulan 3 & 9)
        conn.execute(text(f"DELETE FROM {PREDICTION_TABLE}"))

        # 4. INSERT hasil prediksi bulan aktif dari staging
        cols = ", ".join(df_save.columns.tolist())
        conn.execute(text(f"""
            INSERT INTO {PREDICTION_TABLE} ({cols})
            SELECT {cols} FROM {staging_table}
        """))

        # 5. Drop staging
        conn.execute(text(f"DROP TABLE IF EXISTS {staging_table}"))

    print(f"✅ Selesai: {len(df_save)} ATM aktif berhasil diperbarui ke '{PREDICTION_TABLE}'")


# ==========================================================
# MAIN
# ==========================================================

def main():
    now = datetime.now()
    print("=" * 70)
    print("PREDIKSI REALTIME TANGGAL HABIS ATM (BULAN AKTIF TERBARU)")
    print(f"Waktu eksekusi : {now.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    try:
        engine = get_db_engine()

        # 1. Cek bulan & tahun terbaru dari data RAW
        max_updated, affected_tids, is_new = check_new_raw(engine)

        if not is_new:
            print("\n⏭️  Tidak ada data baru. Prediksi di-skip.")
            return None

        # 2. Load 1 baris terbaru per TID dari preprocessing (khusus bulan aktif)
        df_all = load_latest_from_preprocessing(engine, max_updated)

        if df_all.empty:
            print("❌ Data bulan aktif di preprocessing kosong. Jalankan data_preprocessing.py terlebih dahulu.")
            return None

        # 3. Filter TID yang aktif di bulan terbaru
        df_terdampak = filter_affected_tids(df_all, affected_tids)

        if df_terdampak.empty:
            print("⏭️  Tidak ada TID aktif yang ditemukan di preprocessing.")
            return None

        # 4. Validasi fitur
        df_ready = validate_features(df_terdampak)

        # 5. Load model
        model, scaler, fitur = load_model()

        # 6. Prediksi + integrasi faktor lonjakan
        df_hasil = predict(df_ready, model, scaler, fitur, engine=engine)

        # 7. Simpan ke dashboard (hanya bulan aktif terbaru)
        save_predictions(df_hasil)

        print("\n" + "=" * 70)
        print("✅ SELESAI! Dashboard kini hanya menampilkan prediksi bulan terbaru.")
        print(f"   Total ATM ditampilkan: {len(df_hasil)} TID")
        print("=" * 70)

        return df_hasil

    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        raise


if __name__ == "__main__":
    main()