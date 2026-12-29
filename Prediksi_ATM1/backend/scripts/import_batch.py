import pandas as pd
from sqlalchemy import DateTime, String, Text, create_engine

engine = create_engine('mysql+pymysql://root:@localhost/pt_bgi')
file_csv = r'C:\BGI\Cemputdes37.csv'

chunk_size = 10000
print("Mulai proses pengimporan data...")

# Daftar kolom tanggal untuk mencegah error format MySQL (Error 1292)
kolom_tanggal = ['last_tunai', 'tgl_problem', 'capture_rpl', 'last_rpl', 'updated', 'rtl_update', 'get_date']

# Pemetaan tipe data (Opsional saat mode 'append', tapi sangat bagus untuk keamanan)
dtype_mapping = {
    'rtl_data_tiket': Text(),
    'rtl_data_keterangan': Text(),
    'rtl_data_problem': Text(),
    'rtl_data': Text(),
    'keterangan': Text(),
    'rtl_keterangan': Text(),
    'rtl_problem': Text(),
    'problem': Text(),
    'lokasi': Text(),
    'updated': DateTime(),
    'get_date': DateTime(),
    'sn': String(255)
}

for i, chunk in enumerate(pd.read_csv(file_csv, chunksize=chunk_size, low_memory=False, encoding='latin1', on_bad_lines='skip')):
    
    # 1. Bersihkan format ekspor Excel pada get_date (mis. =\2026-01-01 00:00:18\"")
    if 'get_date' in chunk.columns:
        chunk['get_date'] = (
            chunk['get_date']
            .astype('string')
            .str.replace('=', '', regex=False)
            .str.replace('\\', '', regex=False)
            .str.strip()
            .str.strip('"')
        )

    # 2. Konversi format tanggal (termasuk format campuran YYYY-MM-DD dan M/D/YYYY) sebelum masuk MySQL
    for col in kolom_tanggal:
        if col in chunk.columns:
            chunk[col] = pd.to_datetime(chunk[col], format='mixed', errors='coerce')

    # 3. SELALU gunakan 'append'. Jangan pernah gunakan 'replace' 
    # agar struktur Partisi Tabel di MySQL tetap utuh.
    chunk.to_sql('data_2026', con=engine, if_exists='append', index=False, dtype=dtype_mapping)
        
    print(f"Batch ke-{i+1} ({len(chunk)} baris) berhasil diimpor.")

print("SELESAI! Seluruh data CSV berhasil diimpor ke tabel data_2026.")