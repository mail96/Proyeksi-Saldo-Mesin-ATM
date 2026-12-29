import pandas as pd
import numpy as np
import pytest
from datetime import date, datetime

from scripts.data_preprocessing import preprocess


def test_dispensed_counter_and_refill_reset_logic():
    # Pada data nyata PT BGI:
    # total_lmb adalah counter akumulasi lembar yang telah ditarik.
    # Kapasitas pagu = 8000
    # 1 Jan: total_lmb = 500  (sisa kas = 7500)
    # 2 Jan: total_lmb = 1000 (ditarik 500, sisa kas = 7000)
    # 3 Jan: total_lmb = 1400 (ditarik 400, sisa kas = 6600)
    # 4 Jan: total_lmb = 7500 (ditarik 6100, sisa kas = 500)
    # 5 Jan: REFILL! Counter direset ke 100 lembar (sisa kas = 7900)
    # 6 Jan: total_lmb = 700  (ditarik 600, sisa kas = 7300)
    raw_data = [
        {"tid": "401", "updated": "2026-01-01 10:00:00", "lmb1": 200,  "lmb2": 100,  "lmb3": 100,  "lmb4": 100,  "pagu_existing": 8000},
        {"tid": "401", "updated": "2026-01-02 10:00:00", "lmb1": 400,  "lmb2": 200,  "lmb3": 200,  "lmb4": 200,  "pagu_existing": 8000},
        {"tid": "401", "updated": "2026-01-03 10:00:00", "lmb1": 500,  "lmb2": 300,  "lmb3": 300,  "lmb4": 300,  "pagu_existing": 8000},
        {"tid": "401", "updated": "2026-01-04 10:00:00", "lmb1": 2000, "lmb2": 2000, "lmb3": 2000, "lmb4": 1500, "pagu_existing": 8000},
        {"tid": "401", "updated": "2026-01-05 10:00:00", "lmb1": 25,   "lmb2": 25,   "lmb3": 25,   "lmb4": 25,   "pagu_existing": 8000},
        {"tid": "401", "updated": "2026-01-06 10:00:00", "lmb1": 200,  "lmb2": 200,  "lmb3": 150,  "lmb4": 150,  "pagu_existing": 8000},
    ]
    df_raw = pd.DataFrame(raw_data)
    
    result = preprocess(df_raw)
    
    # 1. Pastikan sisa_pagu adalah kas aktual fisik di dalam ATM (pagu_existing - total_lmb)
    assert result.loc[result["tanggal"] == date(2026, 1, 1), "sisa_pagu"].iloc[0] == 7500
    assert result.loc[result["tanggal"] == date(2026, 1, 2), "sisa_pagu"].iloc[0] == 7000
    assert result.loc[result["tanggal"] == date(2026, 1, 5), "sisa_pagu"].iloc[0] == 7900
    
    # 2. Pastikan pada saat refill (5 Jan, counter reset 7500 -> 100), selisih_lmb BUKAN 7400
    assert result.loc[result["tanggal"] == date(2026, 1, 5), "is_refill"].iloc[0] == 1
    assert result.loc[result["tanggal"] == date(2026, 1, 5), "selisih_lmb"].iloc[0] == 0
    
    # 3. Pastikan penarikan aktual (kenaikan counter) tercatat dengan benar
    assert result.loc[result["tanggal"] == date(2026, 1, 2), "selisih_lmb"].iloc[0] == 500
    assert result.loc[result["tanggal"] == date(2026, 1, 3), "selisih_lmb"].iloc[0] == 400
    assert result.loc[result["tanggal"] == date(2026, 1, 4), "selisih_lmb"].iloc[0] == 6100
    assert result.loc[result["tanggal"] == date(2026, 1, 6), "selisih_lmb"].iloc[0] == 600

    # 4. Pastikan jumlah_hari pada saat ATM baru diisi (5 Jan) adalah sisa_pagu / ratas_harian > 3 (status AMAN)
    assert result.loc[result["tanggal"] == date(2026, 1, 5), "jumlah_hari"].iloc[0] >= 3
