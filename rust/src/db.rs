//! Lapisan database BukuTuku (SQLite).
//!
//! Skema disalin persis dari `database.py` versi Flet supaya versi Rust
//! membuka file database yang sama (`toserba.db`) — data toko tidak hilang
//! saat pengguna pindah dari APK Flet ke APK Rust.

use chrono::Local;
use rusqlite::{params, Connection};
use std::path::{Path, PathBuf};

pub const DB_NAME: &str = "toserba.db";

/// Lokasi file database.
/// - Desktop: `./toserba.db` (folder kerja saat ini).
/// - Android: `android_main` memanggil ini dengan `internal_data_path()`
///   aplikasi — lokasi yang sama dipakai aplikasi Flet.
pub fn default_db_path() -> PathBuf {
    PathBuf::from(DB_NAME)
}

#[derive(Debug, Clone)]
pub struct ProductRow {
    pub id: i64,
    pub barcode: String,
    pub nama_barang: String,
    pub satuan: String,
    pub harga_beli: i64,
    pub harga_jual: i64,
    pub stok: i64,
}

#[derive(Debug, Clone)]
pub struct CartItemInput {
    pub id: i64,
    pub harga: i64,
    pub qty: i64,
    pub subtotal: i64,
}

/// Membuat semua tabel (identik dengan `init_db()` di database.py)
/// plus migrasi aman untuk database lama.
pub fn init_db(conn: &Connection) -> rusqlite::Result<()> {
    conn.execute_batch(
        "
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            barcode TEXT UNIQUE,
            nama_barang TEXT NOT NULL,
            satuan TEXT DEFAULT 'pcs',
            harga_beli INTEGER NOT NULL,
            harga_jual INTEGER NOT NULL,
            stok INTEGER DEFAULT 0,
            is_ecer INTEGER DEFAULT 0,
            parent_product_id INTEGER,
            is_deleted INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            no_struk TEXT UNIQUE NOT NULL,
            tanggal TEXT DEFAULT (datetime('now', 'localtime')),
            total_belanja INTEGER NOT NULL,
            bayar INTEGER NOT NULL,
            kembalian INTEGER NOT NULL,
            status TEXT DEFAULT 'SELESAI',
            keterangan_batal TEXT,
            tanggal_batal TEXT,
            customer_id INTEGER
        );

        CREATE TABLE IF NOT EXISTS transaction_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            transaction_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            harga_satuan INTEGER NOT NULL,
            qty INTEGER NOT NULL,
            subtotal INTEGER NOT NULL,
            FOREIGN KEY (transaction_id) REFERENCES transactions(id),
            FOREIGN KEY (product_id) REFERENCES products(id)
        );

        CREATE TABLE IF NOT EXISTS cash_flow (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tanggal TEXT DEFAULT (datetime('now', 'localtime')),
            tipe TEXT NOT NULL,
            kategori TEXT NOT NULL,
            keterangan TEXT,
            nominal INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS stock_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            tipe TEXT NOT NULL,
            qty_perubahan INTEGER NOT NULL,
            keterangan TEXT,
            tanggal TEXT DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (product_id) REFERENCES products(id)
        );

        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nama TEXT NOT NULL,
            no_wa TEXT DEFAULT '',
            is_deleted INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        ",
    )?;

    // Migrasi aman untuk database lama (kolom yang belum ada ditambahkan).
    let add_column_if_missing = |table: &str, column: &str, ddl: &str| -> rusqlite::Result<()> {
        let mut stmt = conn.prepare(&format!("PRAGMA table_info({table})"))?;
        let cols: Vec<String> = stmt
            .query_map([], |row| row.get(1))?
            .collect::<Result<_, _>>()?;
        if !cols.iter().any(|c| c == column) {
            conn.execute_batch(&format!("ALTER TABLE {table} ADD COLUMN {ddl}"))?;
        }
        Ok(())
    };
    add_column_if_missing("products", "is_ecer", "is_ecer INTEGER DEFAULT 0")?;
    add_column_if_missing("products", "parent_product_id", "parent_product_id INTEGER")?;
    add_column_if_missing("products", "is_deleted", "is_deleted INTEGER DEFAULT 0")?;
    add_column_if_missing("transactions", "status", "status TEXT DEFAULT 'SELESAI'")?;
    add_column_if_missing("transactions", "keterangan_batal", "keterangan_batal TEXT")?;
    add_column_if_missing("transactions", "tanggal_batal", "tanggal_batal TEXT")?;
    add_column_if_missing("transactions", "customer_id", "customer_id INTEGER")?;
    add_column_if_missing("customers", "is_deleted", "is_deleted INTEGER DEFAULT 0")?;
    Ok(())
}

pub fn open_and_init(path: &Path) -> rusqlite::Result<Connection> {
    let conn = Connection::open(path)?;
    conn.execute_batch("PRAGMA foreign_keys = ON;")?;
    init_db(&conn)?;
    Ok(conn)
}

/// Cari barang aktif untuk Kasir (sama seperti `search_products` di database.py).
pub fn search_products(conn: &Connection, keyword: &str, limit: i64) -> rusqlite::Result<Vec<ProductRow>> {
    let pola = format!("%{keyword}%");
    let mut stmt = conn.prepare(
        "
        SELECT id, COALESCE(barcode, ''), nama_barang, satuan, harga_beli, harga_jual, stok
        FROM products
        WHERE COALESCE(is_deleted, 0) = 0
          AND (nama_barang LIKE ?1 OR COALESCE(barcode, '') LIKE ?1)
        ORDER BY COALESCE(is_ecer, 0) ASC, nama_barang ASC
        LIMIT ?2
        ",
    )?;
    let rows = stmt
        .query_map(params![pola, limit], |row| {
            Ok(ProductRow {
                id: row.get(0)?,
                barcode: row.get(1)?,
                nama_barang: row.get(2)?,
                satuan: row.get(3)?,
                harga_beli: row.get(4)?,
                harga_jual: row.get(5)?,
                stok: row.get(6)?,
            })
        })?
        .collect::<Result<_, _>>()?;
    Ok(rows)
}

/// Semua barang aktif (untuk tampilan Stok).
pub fn get_all_products(conn: &Connection, keyword: &str) -> rusqlite::Result<Vec<ProductRow>> {
    let pola = format!("%{keyword}%");
    let mut stmt = conn.prepare(
        "
        SELECT id, COALESCE(barcode, ''), nama_barang, satuan, harga_beli, harga_jual, stok
        FROM products
        WHERE COALESCE(is_deleted, 0) = 0
          AND (nama_barang LIKE ?1 OR COALESCE(barcode, '') LIKE ?1)
        ORDER BY id ASC
        ",
    )?;
    let rows = stmt
        .query_map(params![pola], |row| {
            Ok(ProductRow {
                id: row.get(0)?,
                barcode: row.get(1)?,
                nama_barang: row.get(2)?,
                satuan: row.get(3)?,
                harga_beli: row.get(4)?,
                harga_jual: row.get(5)?,
                stok: row.get(6)?,
            })
        })?
        .collect::<Result<_, _>>()?;
    Ok(rows)
}

/// Tambah barang baru. Barcode kosong -> dibuat otomatis `AUTO-yymmddHHMMSS`.
/// Mengembalikan barcode yang dipakai.
pub fn add_new_product(
    conn: &mut Connection,
    barcode: &str,
    nama_barang: &str,
    satuan: &str,
    harga_beli: i64,
    harga_jual: i64,
    stok_awal: i64,
) -> rusqlite::Result<String> {
    let barcode = if barcode.trim().is_empty() {
        format!("AUTO-{}", Local::now().format("%y%m%d%H%M%S"))
    } else {
        barcode.trim().to_string()
    };
    let tx = conn.transaction()?;
    tx.execute(
        "
        INSERT INTO products
            (barcode, nama_barang, satuan, harga_beli, harga_jual, stok, is_ecer, parent_product_id, is_deleted)
        VALUES (?1, ?2, ?3, ?4, ?5, ?6, 0, NULL, 0)
        ",
        params![barcode, nama_barang, satuan, harga_beli, harga_jual, stok_awal],
    )?;
    let prod_id = tx.last_insert_rowid();
    tx.execute(
        "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) VALUES (?1, 'baru', ?2, ?3)",
        params![prod_id, stok_awal, format!("Produk baru ditambahkan (stok awal {stok_awal})")],
    )?;
    tx.commit()?;
    Ok(barcode)
}

/// Tambah stok barang yang sudah ada + update harga beli (sama seperti
/// `add_existing_stock` di database.py).
pub fn add_existing_stock(
    conn: &mut Connection,
    prod_id: i64,
    jumlah: i64,
    harga_beli_baru: i64,
) -> rusqlite::Result<()> {
    let tx = conn.transaction()?;
    tx.execute(
        "UPDATE products SET stok = stok + ?1, harga_beli = ?2 WHERE id = ?3",
        params![jumlah, harga_beli_baru, prod_id],
    )?;
    tx.execute(
        "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) VALUES (?1, 'masuk', ?2, ?3)",
        params![prod_id, jumlah, format!("Tambah stok, update harga beli Rp {harga_beli_baru}")],
    )?;
    tx.commit()?;
    Ok(())
}

/// Simpan transaksi: potong stok, catat stock_logs + cash_flow.
/// Mengembalikan (no_struk, kembalian). Sama seperti `save_transaction`.
pub fn save_transaction(
    conn: &mut Connection,
    items: &[CartItemInput],
    total_belanja: i64,
    bayar: i64,
) -> rusqlite::Result<(String, i64)> {
    let kembalian = bayar - total_belanja;
    let no_struk = format!("INV-{}", Local::now().format("%Y%m%d-%H%M%S"));
    let tx = conn.transaction()?;
    tx.execute(
        "
        INSERT INTO transactions
            (no_struk, total_belanja, bayar, kembalian, status, customer_id)
        VALUES (?1, ?2, ?3, ?4, 'SELESAI', NULL)
        ",
        params![no_struk, total_belanja, bayar, kembalian],
    )?;
    let trx_id = tx.last_insert_rowid();
    for item in items {
        tx.execute(
            "INSERT INTO transaction_items (transaction_id, product_id, harga_satuan, qty, subtotal) VALUES (?1, ?2, ?3, ?4, ?5)",
            params![trx_id, item.id, item.harga, item.qty, item.subtotal],
        )?;
        tx.execute(
            "UPDATE products SET stok = stok - ?1 WHERE id = ?2",
            params![item.qty, item.id],
        )?;
        tx.execute(
            "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) VALUES (?1, 'penjualan', ?2, ?3)",
            params![item.id, -item.qty, format!("Penjualan {no_struk}")],
        )?;
    }
    tx.execute(
        "INSERT INTO cash_flow (tipe, kategori, keterangan, nominal) VALUES ('masuk', 'Penjualan', ?1, ?2)",
        params![format!("Transaksi {no_struk}"), total_belanja],
    )?;
    tx.commit()?;
    Ok((no_struk, kembalian))
}
