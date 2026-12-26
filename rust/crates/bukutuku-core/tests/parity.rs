use std::time::{SystemTime, UNIX_EPOCH};

use bukutuku_core::report::build_profit_report;
use bukutuku_core::{
    BukutukuError, CartItem, CashFlowSort, CashFlowTypeFilter, Database, ProductSort, StockFilter,
    TransactionSort, TransactionStatusFilter,
};
use rusqlite::Connection;

fn temp_db_path(label: &str) -> std::path::PathBuf {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_nanos();
    std::env::temp_dir().join(format!("bukutuku_test_{label}_{nanos}.db"))
}

#[test]
fn product_crud_filters_and_soft_delete() {
    let mut db = Database::open_in_memory().unwrap();

    // Barcode kosong -> AUTO-...
    let (id1, bc1) = db
        .add_new_product("", "Buku Tulis", "pcs", 3_000, 5_000, 20)
        .unwrap();
    assert!(bc1.starts_with("AUTO-"));

    let (id2, bc2) = db
        .add_new_product("8991234", "Pulpen Biru", "pak", 10_000, 15_000, 5)
        .unwrap();
    assert_eq!(bc2, "8991234");

    let (id3, _) = db
        .add_new_product("8995678", "Penghapus", "pcs", 1_000, 2_000, 0)
        .unwrap();

    // Distinct units
    let units = db.get_distinct_units(Some(false)).unwrap();
    assert_eq!(units, vec!["pak", "pcs"]);

    // Stock filters
    let tersedia = db
        .get_all_products("", "Semua", StockFilter::Tersedia, ProductSort::NamaAsc, Some(false))
        .unwrap();
    assert_eq!(tersedia.len(), 1);
    assert_eq!(tersedia[0].id, id1);

    let menipis = db
        .get_all_products("", "Semua", StockFilter::Menipis, ProductSort::NamaAsc, Some(false))
        .unwrap();
    assert_eq!(menipis.len(), 1);
    assert_eq!(menipis[0].id, id2);

    let habis = db
        .get_all_products("", "Semua", StockFilter::Habis, ProductSort::NamaAsc, Some(false))
        .unwrap();
    assert_eq!(habis.len(), 1);
    assert_eq!(habis[0].id, id3);

    // Tambah stok & update harga beli
    db.add_existing_stock(id2, 10, 11_000).unwrap();
    assert_eq!(db.get_product_buy_price(id2).unwrap(), 11_000);
    let logs = db.get_stock_logs(id2).unwrap();
    assert_eq!(logs[0].tipe, "masuk");
    assert_eq!(logs[0].qty_perubahan, 10);

    // Update produk
    db.update_product(id1, "Buku Tulis 38 Lbr", 3_200, 5_500)
        .unwrap();
    let updated = db.search_products("38 Lbr", 10).unwrap();
    assert_eq!(updated.len(), 1);
    assert_eq!(updated[0].harga_jual, 5_500);

    // Gagal hapus jika stok > 0
    let err = db.delete_product(id1).unwrap_err();
    assert!(matches!(err, BukutukuError::Validation(_)));

    // Berhasil soft-delete jika stok == 0
    db.delete_product(id3).unwrap();
    let remaining = db
        .get_all_products("", "Semua", StockFilter::Semua, ProductSort::IdTerlama, None)
        .unwrap();
    assert_eq!(remaining.len(), 2);
}

#[test]
fn ecer_split_merge_and_write_off() {
    let mut db = Database::open_in_memory().unwrap();
    let (parent_id, _) = db
        .add_new_product("KRT-01", "Kertas A4 Rim", "rim", 50_000, 60_000, 5)
        .unwrap();

    // Stok kurang -> error
    assert!(matches!(
        db.process_ecer(parent_id, 10, 500, 200, Some("Kertas A4"), "lembar"),
        Err(BukutukuError::Validation(_))
    ));

    // Pecah 1 rim -> 500 lembar (HPP = 100/lembar)
    let (ecer_id, nama_ecer) = db
        .process_ecer(parent_id, 1, 500, 200, Some("Kertas A4"), "lembar")
        .unwrap();
    assert_eq!(nama_ecer, "Kertas A4");
    assert_eq!(db.get_product_buy_price(ecer_id).unwrap(), 100);

    // Pecah kedua menggabungkan ke produk ecer yang sama
    let (ecer_id_2, _) = db
        .process_ecer(parent_id, 1, 400, 250, None, "lembar")
        .unwrap();
    assert_eq!(ecer_id_2, ecer_id);
    // round(50000 / 400) = 125
    assert_eq!(db.get_product_buy_price(ecer_id).unwrap(), 125);

    let ecer_list = db
        .get_all_products("", "Semua", StockFilter::Semua, ProductSort::IdTerlama, Some(true))
        .unwrap();
    assert_eq!(ecer_list.len(), 1);
    assert_eq!(ecer_list[0].stok, 900);

    // Parent dropdown hanya reguler
    let dropdown = db.get_products_for_dropdown("", true).unwrap();
    assert_eq!(dropdown.len(), 1);
    assert_eq!(dropdown[0].id, parent_id);
    assert_eq!(dropdown[0].stok, 3);

    // Write-off
    assert!(matches!(
        db.write_off_stock(parent_id, 99, "Rusak"),
        Err(BukutukuError::Validation(_))
    ));
    db.write_off_stock(parent_id, 1, "Basah").unwrap();
    let logs = db.get_stock_logs(parent_id).unwrap();
    assert_eq!(logs[0].tipe, "write_off");
    assert_eq!(logs[0].qty_perubahan, -1);
}

#[test]
fn transaction_cancel_cash_flow_and_profit_report() {
    let mut db = Database::open_in_memory().unwrap();
    let cust_id = db.add_customer("Budi", "08123456789").unwrap();
    let (p1, _) = db
        .add_new_product("P1", "Indomie", "pcs", 2_500, 3_500, 10)
        .unwrap();
    let (p2, _) = db
        .add_new_product("P2", "Rokok Pak", "pak", 20_000, 25_000, 2)
        .unwrap();
    let (ecer_id, _) = db
        .process_ecer(p2, 1, 10, 3_000, Some("Rokok Batang"), "batang")
        .unwrap();

    // Simpan transaksi dengan pelanggan
    let cart = vec![
        CartItem::new(p1, "Indomie", 3_500, 2),       // 7,000 (HPP 5,000, laba 2,000)
        CartItem::new(ecer_id, "Rokok Batang", 3_000, 3), // 9,000 (HPP 6,000, laba 3,000)
    ];
    let saved = db.save_transaction(&cart, 16_000, 20_000, Some(cust_id)).unwrap();
    assert!(saved.no_struk.starts_with("INV-"));
    assert_eq!(saved.kembalian, 4_000);

    // Tambah biaya operasional & write-off
    db.add_cash_flow("keluar", "Operasional", "Listrik", 1_000)
        .unwrap();
    db.write_off_stock(p1, 1, "Kedaluwarsa").unwrap(); // nilai 2,500

    let today = chrono::Local::now().format("%Y-%m-%d").to_string();

    // Profit report
    let report = build_profit_report(&db, &today, &today).unwrap();
    assert_eq!(report.jumlah_transaksi, 1);
    assert_eq!(report.total_qty, 5);
    assert_eq!(report.total_penjualan, 16_000);
    assert_eq!(report.total_hpp, 11_000);
    assert_eq!(report.laba_kotor, 5_000);
    assert_eq!(report.biaya_operasional, 1_000);
    assert_eq!(report.nilai_write_off, 2_500);
    assert_eq!(report.laba_bersih, 1_500);
    assert!(report.items.iter().any(|i| i.nama_tampil == "[ECER] Rokok Batang"));

    // Customer sales stats
    let cust_stats = db
        .get_customers_with_sales("", Some(&today), Some(&today))
        .unwrap();
    assert_eq!(cust_stats.len(), 1);
    assert_eq!(cust_stats[0].total_all_time, 16_000);
    assert_eq!(cust_stats[0].trx_all_time, 1);
    assert_eq!(cust_stats[0].total_range, 16_000);

    // Item detail transaksi
    let trx_items = db.get_transaction_items(saved.transaction_id).unwrap();
    assert_eq!(trx_items.len(), 2);

    // Pergerakan stok reguler & ecer
    let mov_reg = db.get_stock_movement_report(&today, &today, false).unwrap();
    let indomie = mov_reg.iter().find(|m| m.id == p1).unwrap();
    assert_eq!(indomie.total_masuk, 10);
    assert_eq!(indomie.total_keluar, -3); // -2 terjual, -1 write-off

    // Batalkan transaksi -> stok kembali & cash flow keluar tercatat
    db.cancel_transaction(saved.transaction_id, "Salah input")
        .unwrap();
    assert!(matches!(
        db.cancel_transaction(saved.transaction_id, "Dobel"),
        Err(BukutukuError::Validation(_))
    ));

    let trx_batal = db
        .get_transactions(
            TransactionStatusFilter::Dibatalkan,
            "Salah",
            TransactionSort::Terbaru,
            Some(&today),
            Some(&today),
        )
        .unwrap();
    assert_eq!(trx_batal.len(), 1);

    let cash = db
        .get_cash_summary_and_logs(CashFlowTypeFilter::Semua, "", CashFlowSort::Terbaru)
        .unwrap();
    assert_eq!(cash.total_masuk, 16_000);
    assert_eq!(cash.total_keluar, 17_000); // 1,000 op + 16,000 batal
    assert_eq!(cash.saldo, -1_000);

    // Pelanggan tidak lagi menghitung transaksi yang dibatalkan
    let cust_after = db.get_customers_with_sales("", None, None).unwrap();
    assert_eq!(cust_after[0].total_all_time, 0);
}

#[test]
fn legacy_db_migration_export_import_and_clear() {
    let legacy_path = temp_db_path("legacy");
    let backup_path = temp_db_path("backup");
    let invalid_path = temp_db_path("invalid");

    // Buat skema lama tanpa kolom baru (is_ecer, parent_product_id, is_deleted, status, dll.)
    {
        let conn = Connection::open(&legacy_path).unwrap();
        conn.execute_batch(
            "CREATE TABLE products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                barcode TEXT UNIQUE,
                nama_barang TEXT NOT NULL,
                satuan TEXT DEFAULT 'pcs',
                harga_beli INTEGER NOT NULL,
                harga_jual INTEGER NOT NULL,
                stok INTEGER DEFAULT 0
            );
            CREATE TABLE transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                no_struk TEXT UNIQUE NOT NULL,
                tanggal TEXT DEFAULT (datetime('now', 'localtime')),
                total_belanja INTEGER NOT NULL,
                bayar INTEGER NOT NULL,
                kembalian INTEGER NOT NULL
            );
            CREATE TABLE customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nama TEXT NOT NULL,
                no_wa TEXT DEFAULT ''
            );
            INSERT INTO products (barcode, nama_barang, satuan, harga_beli, harga_jual, stok)
            VALUES ('OLD-1', 'Barang Lama', 'pcs', 1000, 2000, 7);",
        )
        .unwrap();
    }
    {
        let conn = Connection::open(&invalid_path).unwrap();
        conn.execute_batch("CREATE TABLE random_table (x INTEGER);")
            .unwrap();
    }

    let mut db = Database::open(&legacy_path).unwrap();
    let products = db
        .get_all_products("", "Semua", StockFilter::Semua, ProductSort::IdTerlama, None)
        .unwrap();
    assert_eq!(products.len(), 1);
    assert_eq!(products[0].nama_barang, "Barang Lama");

    // Settings dipertahankan saat clear_database
    db.set_setting("store_name", "TOKO BERKAH").unwrap();
    let profile = db.load_store_profile().unwrap();
    assert_eq!(profile.store_name, "TOKO BERKAH");
    assert_eq!(profile.printer_paper_mm, 58);

    // Export backup
    db.export_database(&backup_path).unwrap();

    // Import file tidak valid harus ditolak tanpa merusak DB aktif
    assert!(matches!(
        db.import_database(&invalid_path),
        Err(BukutukuError::Validation(_))
    ));
    assert_eq!(
        db.get_all_products("", "Semua", StockFilter::Semua, ProductSort::IdTerlama, None)
            .unwrap()
            .len(),
        1
    );

    // Clear database menghapus produk tapi mempertahankan settings
    db.clear_database().unwrap();
    assert!(db
        .get_all_products("", "Semua", StockFilter::Semua, ProductSort::IdTerlama, None)
        .unwrap()
        .is_empty());
    assert_eq!(db.get_setting("store_name", "").unwrap(), "TOKO BERKAH");

    // Restore dari backup mengembalikan produk lama
    db.import_database(&backup_path).unwrap();
    assert_eq!(
        db.get_all_products("", "Semua", StockFilter::Semua, ProductSort::IdTerlama, None)
            .unwrap()
            .len(),
        1
    );

    drop(db);
    let _ = std::fs::remove_file(legacy_path);
    let _ = std::fs::remove_file(backup_path);
    let _ = std::fs::remove_file(invalid_path);
}

#[test]
fn python_created_db_round_trip() {
    let Ok(py_db_path) = std::env::var("BUKUTUKU_PYTHON_DB") else {
        // Dilewati bila tidak dijalankan dari CI / tanpa seed DB dari Python
        return;
    };

    let mut db = Database::open(&py_db_path).unwrap();
    assert_eq!(db.get_setting("store_name", "").unwrap(), "TOKO UJI");

    let products = db
        .get_all_products("Buku Python", "Semua", StockFilter::Semua, ProductSort::IdTerlama, None)
        .unwrap();
    assert_eq!(products.len(), 1);
    assert_eq!(products[0].barcode, "PY-001");
    assert_eq!(products[0].stok, 12);

    let customers = db.get_customers("Ani").unwrap();
    assert_eq!(customers.len(), 1);
    assert_eq!(customers[0].no_wa, "0812345678");

    // Pastikan Rust dapat langsung menyimpan transaksi pada DB buatan Python
    let cart = vec![CartItem::new(
        products[0].id,
        &products[0].nama_barang,
        products[0].harga_jual,
        2,
    )];
    let saved = db
        .save_transaction(&cart, 12_000, 15_000, Some(customers[0].id))
        .unwrap();
    assert_eq!(saved.kembalian, 3_000);
}
