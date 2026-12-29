"""
Data Preprocessing — ATM Prediction
--------------------------------------
Membaca data mentah dari MySQL, melakukan preprocessing + feature engineering,
dan menyimpan hasilnya ke tabel `preprocessing`.

Pendekatan:
  - Business Rule-Based ML: target = ceil(sisa_pagu / ratas_harian)
  - Model belajar pola temporal, kalender, dan interaksi fitur dari target ini.

Output:
  - Tabel `preprocessing` berisi 48+ fitur siap training:
    * Balance & usage : sisa_pagu, ratas_harian, selisih_lmb
    * Temporal        : hari, bulan, tahun, hari_ke, kuartal, cyclic encoding
    * Kalender cerdas : is_weekend, is_payday, is_holiday
    * Target          : jumlah_hari
"""

import os
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    Float,
    Integer,
    SmallInteger,
    String,
)

# Tambahkan root project dan folder scripts ke sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(__file__))
SCRIPTS_DIR = os.path.dirname(__file__)
for p in [PROJECT_ROOT, SCRIPTS_DIR]:
  if p not in sys.path:
    sys.path.insert(0, p)

from config.config import get_db_engine

try:
  from calendar_features import (
      add_calendar_flags,
      get_holidays,
      get_payday_date,
  )
except ModuleNotFoundError:
  from scripts.calendar_features import (
      add_calendar_flags,
      get_holidays,
      get_payday_date,
  )

# ==========================================================
# KONFIGURASI
# ==========================================================

SOURCE_TABLE = os.getenv("SOURCE_TABLE", "data_2026")
OUTPUT_TABLE = "preprocessing"
DT_COL = "updated"

PAYDAY_DATE = os.getenv("PAYDAY_DATE", "25")
CALENDARIFIC_API_KEY = os.getenv("CALENDARIFIC_API_KEY", "")
HOLIDAY_COUNTRY = os.getenv("HOLIDAY_COUNTRY", "ID")

print(f"[CONFIG] SOURCE_TABLE        : {SOURCE_TABLE}")
print(f"[CONFIG] PAYDAY_DATE         : {PAYDAY_DATE}")
print(f"[CONFIG] HOLIDAY_COUNTRY     : {HOLIDAY_COUNTRY}")
print(
    "[CONFIG] CALENDARIFIC_API_KEY:"
    f" {'*SET*' if CALENDARIFIC_API_KEY else '(tidak diset — pakai fallback)'}"
)

QUERY = f"""
    SELECT
        tid,
        updated,
        lmb1,
        lmb2,
        lmb3,
        lmb4,
        pagu_existing
    FROM {SOURCE_TABLE}
    ORDER BY tid, updated
"""


# ==========================================================
# 1. LOAD DATA DARI DATABASE
# ==========================================================


def load_data_from_db(engine, query: str = QUERY) -> pd.DataFrame:
  """Membaca data mentah dari MySQL."""
  print("Menghubungkan ke database MySQL...")
  try:
    df = pd.read_sql(query, con=engine)
    print(f"Data berhasil dimuat: {len(df)} baris, {len(df.columns)} kolom")
    return df
  except Exception as e:
    print(f"Gagal membaca data dari database: {e}")
    raise


# ==========================================================
# 2. PREPROCESSING
# ==========================================================


def preprocess(df: pd.DataFrame) -> pd.DataFrame:
  """Preprocessing + ekstraksi fitur dasar."""
  print("\n" + "=" * 60)
  print("INFORMASI DATA")
  print("=" * 60)
  print("Jumlah baris :", len(df))
  print("Jumlah kolom :", len(df.columns))
  print("Shape        :", df.shape)

  # Konversi tipe data
  df[DT_COL] = pd.to_datetime(df[DT_COL], errors="coerce")
  df["tanggal"] = df[DT_COL].dt.date

  kolom_lmb = ["lmb1", "lmb2", "lmb3", "lmb4"]
  df[kolom_lmb] = (
      df[kolom_lmb].apply(pd.to_numeric, errors="coerce").fillna(0)
  )
  df["pagu_existing"] = (
      pd.to_numeric(df["pagu_existing"], errors="coerce").fillna(0)
  )

  # Hitung total LMB
  df["total_lmb"] = df[kolom_lmb].sum(axis=1)

  # Sorting & Deduplikasi
  df = (
      df.sort_values(["tid", "tanggal", DT_COL])
      .drop_duplicates(subset=["tid", DT_COL])
      .reset_index(drop=True)
  )

  # Hitung perubahan saldo per transaksi / snapshot
  # Pada sistem monitoring ATM PT BGI:
  # total_lmb adalah counter akumulasi lembar yang SUDAH ditarik oleh nasabah.
  # - Penarikan nasabah: ketika counter total_lmb bertambah naik (diff > 0).
  # - Pengisian ulang (refill) petugas: ketika counter direset turun drastis (diff < 0).
  df["diff_lmb"] = df.groupby("tid")["total_lmb"].diff()
  df["penarikan_transaksi"] = np.where(df["diff_lmb"] > 0, df["diff_lmb"], 0).astype(int)
  df["is_refill_transaksi"] = np.where(df["diff_lmb"] < -300, 1, 0).astype(int)

  # Agregasi Harian per TID
  df_harian = df.groupby(["tid", "tanggal"], as_index=False).agg(
      updated=(DT_COL, "last"),
      lmb1=("lmb1", "last"),
      lmb2=("lmb2", "last"),
      lmb3=("lmb3", "last"),
      lmb4=("lmb4", "last"),
      total_lmb=("total_lmb", "last"),
      pagu_existing=("pagu_existing", "last"),
      selisih_lmb=("penarikan_transaksi", "sum"),
      is_refill=("is_refill_transaksi", "max"),
  )

  # Tangani transisi antar-hari jika snapshot hanya 1 baris per hari
  df_harian = df_harian.sort_values(["tid", "tanggal"]).reset_index(drop=True)
  day_diff = df_harian.groupby("tid")["total_lmb"].diff()
  day_withdrawal = np.where(day_diff > 0, day_diff, 0)
  day_refill = np.where(day_diff < -300, 1, 0)

  df_harian["selisih_lmb"] = np.where(
      df_harian["selisih_lmb"] > 0,
      df_harian["selisih_lmb"],
      day_withdrawal,
  ).astype(int)
  df_harian["is_refill"] = np.maximum(df_harian["is_refill"].fillna(0), day_refill).astype(int)

  # Hitung Ratas Harian per TID (Hanya dari hari penarikan aktif > 0)
  rata = (
      df_harian[(df_harian["selisih_lmb"] > 0) & (df_harian["selisih_lmb"] < 4000)]
      .groupby("tid")["selisih_lmb"]
      .mean()
      .reset_index(name="ratas_harian")
  )
  rata["ratas_harian"] = np.ceil(rata["ratas_harian"]).astype(int)
  df_harian = df_harian.merge(rata, on="tid", how="left")
  df_harian["ratas_harian"] = df_harian["ratas_harian"].fillna(0).astype(int)

  # Sisa saldo kas aktual fisik yang tersisa di dalam mesin ATM
  # (Kapasitas pagu dikurangi akumulasi lembar yang sudah ditarik)
  df_harian["sisa_pagu"] = (
      (df_harian["pagu_existing"] - df_harian["total_lmb"])
      .clip(lower=0)
      .astype(int)
  )

  # TREND FEATURES (Rolling Window Vektorisasi)
  df_harian = df_harian.sort_values(["tid", "tanggal"]).reset_index(drop=True)

  df_harian["rolling_7d"] = df_harian.groupby("tid")["selisih_lmb"].transform(
      lambda s: s.shift(1).rolling(window=7, min_periods=1).mean()
  )
  df_harian["rolling_14d"] = df_harian.groupby("tid")["selisih_lmb"].transform(
      lambda s: s.shift(1).rolling(window=14, min_periods=1).mean()
  )
  df_harian["rolling_30d"] = df_harian.groupby("tid")["selisih_lmb"].transform(
      lambda s: s.shift(1).rolling(window=30, min_periods=1).mean()
  )

  df_harian["rolling_std_7d"] = (
      df_harian.groupby("tid")["selisih_lmb"]
      .transform(lambda s: s.shift(1).rolling(window=7, min_periods=1).std())
      .fillna(0.0)
  )
  df_harian["rolling_std_14d"] = (
      df_harian.groupby("tid")["selisih_lmb"]
      .transform(lambda s: s.shift(1).rolling(window=14, min_periods=1).std())
      .fillna(0.0)
  )

  # Lag Features
  df_harian["lag_1_ratas"] = (
      df_harian.groupby("tid")["ratas_harian"].shift(1).fillna(0).astype(int)
  )
  df_harian["lag_7_ratas"] = (
      df_harian.groupby("tid")["ratas_harian"].shift(7).fillna(0).astype(int)
  )
  df_harian["lag_14_ratas"] = (
      df_harian.groupby("tid")["ratas_harian"].shift(14).fillna(0).astype(int)
  )
  df_harian["lag_7_sisa_pagu"] = (
      df_harian.groupby("tid")["sisa_pagu"].shift(7).fillna(0).astype(int)
  )

  # Ratios
  df_harian["rolling_7d_ratio"] = (
      df_harian["rolling_7d"].replace(0, np.nan)
      / df_harian["rolling_14d"].replace(0, np.nan)
  ).fillna(1.0)
  df_harian["trend_7d_ratio"] = (
      df_harian["selisih_lmb"] / df_harian["rolling_7d"].replace(0, np.nan)
  ).fillna(1.0)
  df_harian["trend_14d_ratio"] = (
      df_harian["selisih_lmb"] / df_harian["rolling_14d"].replace(0, np.nan)
  ).fillna(1.0)

  # Cumulative Sums
  df_harian["cum_prev_3d"] = df_harian.groupby("tid")["selisih_lmb"].transform(
      lambda s: s.shift(1).rolling(window=3, min_periods=1).sum()
  )
  df_harian["cum_prev_7d"] = df_harian.groupby("tid")["selisih_lmb"].transform(
      lambda s: s.shift(1).rolling(window=7, min_periods=1).sum()
  )
  df_harian["cum_prev_14d"] = df_harian.groupby("tid")[
      "selisih_lmb"
  ].transform(lambda s: s.shift(1).rolling(window=14, min_periods=1).sum())

  # Event Uplift
  df_harian["event_uplift"] = (
      df_harian["rolling_7d"] / df_harian["rolling_30d"].replace(0, np.nan)
  )
  df_harian["event_uplift"] = (
      df_harian["event_uplift"]
      .replace([np.inf, -np.inf], np.nan)
      .fillna(1.0)
  )

  # Target Calculation (Estimasi Hari Habis sampai Mendekati 0)
  # Jika sisa saldo < ratas_harian: kas tidak cukup untuk 1 hari penarikan (habis hari ini / 0 hari)
  # Jika sisa saldo >= ratas_harian: int(sisa_pagu / ratas_harian)
  _jumlah_hari_raw = (
      (df_harian["sisa_pagu"] / df_harian["ratas_harian"].replace(0, np.nan))
      .fillna(0)
      .astype(float)
  )
  df_harian["jumlah_hari"] = np.where(
      df_harian["sisa_pagu"] < df_harian["ratas_harian"],
      0,
      np.floor(_jumlah_hari_raw).astype(int),
  )

  df_harian["tanggal_habis"] = (
      pd.to_datetime(df_harian[DT_COL])
      + pd.to_timedelta(df_harian["jumlah_hari"], unit="D")
  ).dt.strftime("%d-%m-%Y")

  return df_harian


# ==========================================================
# 3. FEATURE ENGINEERING (OPTIMIZED)
# ==========================================================


def feature_engineering(df: pd.DataFrame, engine=None) -> pd.DataFrame:
  """Fitur turunan datetime + kalender cerdas (Vektorized)."""
  df[DT_COL] = pd.to_datetime(df[DT_COL])

  # Kalender dasar
  df["hari"] = df[DT_COL].dt.day
  df["bulan"] = df[DT_COL].dt.month
  df["tahun"] = df[DT_COL].dt.year
  df["hari_ke"] = df[DT_COL].dt.dayofyear
  df["kuartal"] = df[DT_COL].dt.quarter

  # Cyclic encoding
  df["hari_sin"] = np.sin(2 * np.pi * df["hari"] / 31)
  df["hari_cos"] = np.cos(2 * np.pi * df["hari"] / 31)
  df["bulan_sin"] = np.sin(2 * np.pi * df["bulan"] / 12)
  df["bulan_cos"] = np.cos(2 * np.pi * df["bulan"] / 12)
  df["hari_ke_sin"] = np.sin(2 * np.pi * df["hari_ke"] / 365)
  df["hari_ke_cos"] = np.cos(2 * np.pi * df["hari_ke"] / 365)

  df["weekday"] = df[DT_COL].dt.dayofweek
  df["weekday_sin"] = np.sin(2 * np.pi * df["weekday"] / 7)
  df["weekday_cos"] = np.cos(2 * np.pi * df["weekday"] / 7)

  # Add Calendar Flags
  df = add_calendar_flags(
      df,
      dt_col=DT_COL,
      engine=engine,
      payday_config=PAYDAY_DATE,
      api_key=CALENDARIFIC_API_KEY,
      country=HOLIDAY_COUNTRY,
  )

  # --------------------------------------------------------
  # OPTIMASI VEKTORISASI: PRE-FETCH HOLIDAYS & PAYDAYS
  # --------------------------------------------------------
  years = df["tahun"].unique()

  # 1. Fast Set Lookup untuk Hari Libur
  all_holidays = set()
  for yr in years:
    try:
      h_dates = get_holidays(
          yr,
          engine=engine,
          api_key=CALENDARIFIC_API_KEY,
          country=HOLIDAY_COUNTRY,
      )
      all_holidays.update(h_dates)
    except Exception as e:
      print(f"Warning: Gagal load libur tahun {yr}: {e}")

  dates_ser = df[DT_COL].dt.date
  # Calculate holiday_count_next_7
  holiday_counts = np.zeros(len(df), dtype=int)
  for i in range(1, 8):
    next_dates = dates_ser + pd.Timedelta(days=i)
    holiday_counts += next_dates.isin(all_holidays).astype(int)
  df["holiday_count_next_7"] = holiday_counts

  # 2. Fast Set Lookup untuk Payday Cluster
  payday_dates = set()
  for yr in years:
    for mo in range(1, 13):
      try:
        p_date = get_payday_date(yr, mo, PAYDAY_DATE)
        if p_date:
          payday_dates.add(p_date)
      except Exception:
        pass

  payday_cluster_flags = np.zeros(len(df), dtype=int)
  for offset in range(-3, 4):
    check_dates = dates_ser + pd.Timedelta(days=offset)
    payday_cluster_flags |= check_dates.isin(payday_dates).astype(int)
  df["payday_cluster_flag"] = payday_cluster_flags

  # Sample Weights
  df["sample_weight_event"] = 1.0 + (
      df.get("is_payday", 0).astype(int) * 2.0
      + df.get("is_near_holiday_3d", 0).astype(int) * 1.5
  )

  # Interaction features
  df["weekend_x_ratas_harian"] = df["is_weekend"] * df["ratas_harian"]
  df["payday_x_sisa_pagu"] = df["is_payday"] * df["sisa_pagu"]
  df["holiday_x_ratas_harian"] = df["is_holiday"] * df["ratas_harian"]

  df["weekend_x_trend"] = df["is_weekend"] * df["trend_7d_ratio"]
  df["payday_x_trend"] = df["is_payday"] * df["trend_7d_ratio"]
  df["holiday_x_trend"] = df["is_holiday"] * df["trend_7d_ratio"]

  df["payday_x_weekday_sin"] = df["is_payday"] * df["weekday_sin"]
  df["weekend_x_rolling_std_7d"] = df["is_weekend"] * df["rolling_std_7d"]

  return df


# ==========================================================
# 4. SIMPAN KE DATABASE
# ==========================================================


def save_to_db(
    df: pd.DataFrame, engine, table_name: str = OUTPUT_TABLE
) -> None:
  """Menyimpan hasil preprocessing ke tabel MySQL."""
  print(f"\nMenyimpan data ke tabel '{table_name}'...")
  try:
    df["tid"] = df["tid"].astype(str)
    df["tanggal"] = pd.to_datetime(df["tanggal"]).dt.date
    df[DT_COL] = pd.to_datetime(df[DT_COL])
    df["tanggal_habis"] = (
        df["tanggal_habis"].astype(str) if "tanggal_habis" in df.columns else None
    )

    # Cast Integer Columns
    int_cols = [
        "lmb1",
        "lmb2",
        "lmb3",
        "lmb4",
        "total_lmb",
        "pagu_existing",
        "sisa_pagu",
        "ratas_harian",
        "selisih_lmb",
        "is_refill",
        "jumlah_hari",
        "hari",
        "bulan",
        "tahun",
        "hari_ke",
        "kuartal",
        "is_weekend",
        "is_payday",
        "is_holiday",
        "days_to_payday",
        "days_since_payday",
        "is_near_holiday_3d",
        "lag_1_ratas",
        "lag_7_ratas",
        "lag_14_ratas",
        "lag_7_sisa_pagu",
        "holiday_count_next_7",
        "payday_cluster_flag",
    ]
    for col in int_cols:
      if col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype("int64")

    # Cast Float Columns
    float_cols = [
        "hari_sin",
        "hari_cos",
        "bulan_sin",
        "bulan_cos",
        "hari_ke_sin",
        "hari_ke_cos",
        "weekday_sin",
        "weekday_cos",
        "rolling_7d",
        "rolling_14d",
        "rolling_30d",
        "rolling_std_7d",
        "rolling_std_14d",
        "rolling_7d_ratio",
        "trend_7d_ratio",
        "trend_14d_ratio",
        "weekend_x_ratas_harian",
        "payday_x_sisa_pagu",
        "holiday_x_ratas_harian",
        "weekend_x_trend",
        "payday_x_trend",
        "holiday_x_trend",
        "cum_prev_3d",
        "cum_prev_7d",
        "cum_prev_14d",
        "event_uplift",
        "sample_weight_event",
        "payday_x_weekday_sin",
        "weekend_x_rolling_std_7d",
    ]
    for col in float_cols:
      if col in df.columns:
        df[col] = (
            pd.to_numeric(df[col], errors="coerce").fillna(0.0).astype("float64")
        )

    dtype_map = {
        "tid": String(50),
        "tanggal": Date(),
        DT_COL: DateTime(),
        "tanggal_habis": String(20),
        "lmb1": BigInteger(),
        "lmb2": BigInteger(),
        "lmb3": BigInteger(),
        "lmb4": BigInteger(),
        "total_lmb": BigInteger(),
        "pagu_existing": BigInteger(),
        "selisih_lmb": BigInteger(),
        "is_refill": SmallInteger(),
        "sisa_pagu": BigInteger(),
        "ratas_harian": Integer(),
        "jumlah_hari": Integer(),
        "hari": SmallInteger(),
        "bulan": SmallInteger(),
        "tahun": SmallInteger(),
        "hari_ke": SmallInteger(),
        "kuartal": SmallInteger(),
        "is_weekend": SmallInteger(),
        "is_payday": SmallInteger(),
        "is_holiday": SmallInteger(),
        "days_to_payday": SmallInteger(),
        "days_since_payday": SmallInteger(),
        "is_near_holiday_3d": SmallInteger(),
        "payday_cluster_flag": SmallInteger(),
        "holiday_count_next_7": Integer(),
    }
    dtype_map = {k: v for k, v in dtype_map.items() if k in df.columns}

    df.to_sql(
        name=table_name,
        con=engine,
        if_exists="replace",
        index=False,
        chunksize=2000,
        dtype=dtype_map,
    )
    print(f"✓ Berhasil menyimpan {len(df)} baris ke tabel '{table_name}'")
  except Exception as e:
    print(f"✗ Gagal menyimpan ke database: {e}")
    raise


# ==========================================================
# MAIN
# ==========================================================


def main():
  print("=" * 70)
  print("DATA PREPROCESSING — FEATURE EXTRACTION ONLY")
  print("=" * 70)

  # Buat single DB engine connection
  engine = get_db_engine()

  df = load_data_from_db(engine=engine)
  result = preprocess(df)
  result = feature_engineering(result, engine=engine)
  save_to_db(result, engine=engine)

  print("\n" + "=" * 70)
  print("PREPROCESSING SELESAI")
  print("=" * 70)
  print(f"Total record : {len(result)}")
  print(f"Tabel output : '{OUTPUT_TABLE}'")

  return result


if __name__ == "__main__":
  main()