import pandas as pd
from sqlalchemy import DateTime, String, Text, create_engine

engine = create_engine('mysql+pymysql://root:@localhost/pt_bgi')
file_csv = r'C:\BGI\cempaka032026.csv'

chunk_size = 10000
print("Mulai proses pengimporan data...")

kolom_tanggal = ['last_tunai', 'tgl_problem', 'capture_rpl', 'last_rpl', 'updated', 'rtl_update', 'get_date']

# Pemetaan tipe data kolom teks dan tanggal agar konsisten dengan struktur MySQL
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

for i, chunk in enumerate(pd.read_csv(file_csv, chunksize=chunk_size, low_memory=False)):
    if 'get_date' in chunk.columns:
        chunk['get_date'] = (
            chunk['get_date']
            .astype('string')
            .str.replace('=', '', regex=False)
            .str.replace('\\', '', regex=False)
            .str.strip()
            .str.strip('"')
        )

    for col in kolom_tanggal:
        if col in chunk.columns:
            chunk[col] = pd.to_datetime(chunk[col], format='mixed', errors='coerce')

    # Batch pertama membuat tabel (if_exists='replace') dengan tipe data yang sudah disesuaikan
    if i == 0:
        chunk.to_sql('data_2026', con=engine, if_exists='replace', index=False, dtype=dtype_mapping)
    else:
        chunk.to_sql('data_2026', con=engine, if_exists='append', index=False)
        
    print(f"Batch ke-{i+1} ({len(chunk)} baris) berhasil diimpor.")

print("SELESAI! Seluruh data CSV berhasil diimpor ke tabel data_2026.")