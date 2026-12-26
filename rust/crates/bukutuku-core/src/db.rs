//! Lapisan akses database SQLite (`toserba.db`) untuk BukuTuku.
//!
//! Skema, migrasi aman, dan aturan transaksi disalin persis dari `database.py`
//! agar file `toserba.db` dari HP Android (versi Python/Flet) bisa langsung dibuka
//! tanpa kehilangan data.

use std::collections::{HashMap, HashSet};
use std::fs;
use std::path::{Path, PathBuf};

use chrono::Local;
use rusqlite::{params, params_from_iter, types::Value, Connection, OptionalExtension};

use crate::error::{BukutukuError, Result};
use crate::format::format_ribuan;
use crate::models::{
    CartItem, CashFlowLog, CashFlowSort, CashFlowTypeFilter, CashSummary, Customer,
    CustomerWithSales, PosProduct, Product, ProductOption, ProductSort, SalesReport,
    SalesReportItem, SavedTransaction, StockFilter, StockLog, StockMovementItem, StoreProfile,
    TransactionItemDetail, TransactionRecord, TransactionSort, TransactionStatusFilter,
};

/// Koneksi terkelola ke database SQLite BukuTuku.
pub struct Database {
    conn: Connection,
    path: Option<PathBuf>,
}

impl Database {
    /// Membuka (atau membuat) file database SQLite dan menjalankan `init_db()`.
    pub fn open(path: impl AsRef<Path>) -> Result<Self> {
        let path_buf = path.as_ref().to_path_buf();
        let conn = Connection::open(&path_buf)?;
        conn.execute_batch("PRAGMA foreign_keys = ON;")?;
        let db = Self {
            conn,
            path: Some(path_buf),
        };
        db.init_db()?;
        Ok(db)
    }

    /// Membuka database SQLite di memori (berguna untuk pengujian unit/integrasi).
    pub fn open_in_memory() -> Result<Self> {
        let conn = Connection::open_in_memory()?;
        conn.execute_batch("PRAGMA foreign_keys = ON;")?;
        let db = Self { conn, path: None };
        db.init_db()?;
        Ok(db)
    }

    /// Mengakses path file database bila berbasis file.
    pub fn path(&self) -> Option<&Path> {
        self.path.as_deref()
    }

    /// Membuat tabel yang belum ada dan menerapkan migrasi kolom aman untuk database lama.
    pub fn init_db(&self) -> Result<()> {
        self.conn.execute_batch(
            r#"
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
            "#,
        )?;

        // Migrasi aman untuk database lama (cerminan database.py:init_db)
        let prod_cols = table_columns(&self.conn, "products")?;
        if !prod_cols.contains("is_ecer") {
            self.conn
                .execute("ALTER TABLE products ADD COLUMN is_ecer INTEGER DEFAULT 0", [])?;
        }
        if !prod_cols.contains("parent_product_id") {
            self.conn
                .execute("ALTER TABLE products ADD COLUMN parent_product_id INTEGER", [])?;
        }
        if !prod_cols.contains("is_deleted") {
            self.conn.execute(
                "ALTER TABLE products ADD COLUMN is_deleted INTEGER DEFAULT 0",
                [],
            )?;
        }

        let trx_cols = table_columns(&self.conn, "transactions")?;
        if !trx_cols.contains("status") {
            self.conn.execute(
                "ALTER TABLE transactions ADD COLUMN status TEXT DEFAULT 'SELESAI'",
                [],
            )?;
        }
        if !trx_cols.contains("keterangan_batal") {
            self.conn.execute(
                "ALTER TABLE transactions ADD COLUMN keterangan_batal TEXT",
                [],
            )?;
        }
        if !trx_cols.contains("tanggal_batal") {
            self.conn
                .execute("ALTER TABLE transactions ADD COLUMN tanggal_batal TEXT", [])?;
        }
        if !trx_cols.contains("customer_id") {
            self.conn
                .execute("ALTER TABLE transactions ADD COLUMN customer_id INTEGER", [])?;
        }

        let cust_cols = table_columns(&self.conn, "customers")?;
        if !cust_cols.is_empty() && !cust_cols.contains("is_deleted") {
            self.conn.execute(
                "ALTER TABLE customers ADD COLUMN is_deleted INTEGER DEFAULT 0",
                [],
            )?;
        }

        Ok(())
    }

    // -------------------------------------------------------------------------
    // Settings
    // -------------------------------------------------------------------------

    pub fn get_setting(&self, key: &str, default: &str) -> Result<String> {
        let val: Option<String> = self
            .conn
            .query_row("SELECT value FROM settings WHERE key = ?1", [key], |row| {
                row.get(0)
            })
            .optional()?;
        Ok(val.unwrap_or_else(|| default.to_string()))
    }

    pub fn set_setting(&self, key: &str, value: &str) -> Result<()> {
        self.conn.execute(
            "INSERT INTO settings (key, value) VALUES (?1, ?2) \
             ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            params![key, value],
        )?;
        Ok(())
    }

    /// Memuat profil toko & printer dari tabel `settings` dengan default yang sama seperti Python.
    pub fn load_store_profile(&self) -> Result<StoreProfile> {
        let paper_raw = self.get_setting("printer_paper_mm", "58")?;
        let paper_mm = paper_raw.trim().parse::<u16>().unwrap_or(58);
        let printer_paper_mm = if paper_mm == 80 { 80 } else { 58 };

        Ok(StoreProfile {
            store_name: self.get_setting("store_name", "TOKO SERBA ADA")?,
            store_address: self.get_setting("store_address", "")?,
            store_phone: self.get_setting("store_phone", "")?,
            printer_name: self.get_setting("printer_name", "")?,
            printer_paper_mm,
        })
    }

    // -------------------------------------------------------------------------
    // Products & Stock
    // -------------------------------------------------------------------------

    pub fn get_product_buy_price(&self, product_id: i64) -> Result<i64> {
        let price: Option<i64> = self
            .conn
            .query_row(
                "SELECT COALESCE(harga_beli, 0) FROM products WHERE id = ?1",
                [product_id],
                |row| row.get(0),
            )
            .optional()?;
        Ok(price.unwrap_or(0))
    }

    /// Mencari barang aktif untuk Kasir (POS), produk reguler didahulukan sebelum ecer.
    pub fn search_products(&self, keyword: &str, limit: i64) -> Result<Vec<PosProduct>> {
        let pola = format!("%{keyword}%");
        let mut stmt = self.conn.prepare(
            "SELECT id, COALESCE(barcode, ''), nama_barang, harga_jual, stok, COALESCE(is_ecer, 0) \
             FROM products \
             WHERE COALESCE(is_deleted, 0) = 0 \
               AND (nama_barang LIKE ?1 OR COALESCE(barcode, '') LIKE ?2) \
             ORDER BY COALESCE(is_ecer, 0) ASC, nama_barang ASC \
             LIMIT ?3",
        )?;
        let rows = stmt.query_map(params![pola, pola, limit], |row| {
            let is_ecer_int: i64 = row.get(5)?;
            Ok(PosProduct {
                id: row.get(0)?,
                barcode: row.get(1)?,
                nama_barang: row.get(2)?,
                harga_jual: row.get(3)?,
                stok: row.get(4)?,
                is_ecer: is_ecer_int != 0,
            })
        })?;
        collect_rows(rows)
    }

    pub fn get_distinct_units(&self, only_ecer: Option<bool>) -> Result<Vec<String>> {
        let sql = match only_ecer {
            Some(true) => {
                "SELECT DISTINCT satuan FROM products \
                 WHERE COALESCE(is_deleted, 0) = 0 AND COALESCE(is_ecer, 0) = 1 \
                 ORDER BY satuan ASC"
            }
            Some(false) => {
                "SELECT DISTINCT satuan FROM products \
                 WHERE COALESCE(is_deleted, 0) = 0 AND COALESCE(is_ecer, 0) = 0 \
                 ORDER BY satuan ASC"
            }
            None => {
                "SELECT DISTINCT satuan FROM products \
                 WHERE COALESCE(is_deleted, 0) = 0 \
                 ORDER BY satuan ASC"
            }
        };
        let mut stmt = self.conn.prepare(sql)?;
        let rows = stmt.query_map([], |row| row.get::<_, Option<String>>(0))?;
        let mut units = Vec::new();
        for item in rows {
            if let Some(u) = item? {
                if !u.is_empty() {
                    units.push(u);
                }
            }
        }
        Ok(units)
    }

    pub fn get_all_products(
        &self,
        keyword: &str,
        satuan_filter: &str,
        stok_filter: StockFilter,
        sort_by: ProductSort,
        only_ecer: Option<bool>,
    ) -> Result<Vec<Product>> {
        let mut conditions = vec!["COALESCE(is_deleted, 0) = 0"];
        let mut params: Vec<Value> = Vec::new();

        match only_ecer {
            Some(true) => conditions.push("COALESCE(is_ecer, 0) = 1"),
            Some(false) => conditions.push("COALESCE(is_ecer, 0) = 0"),
            None => {}
        }

        if !keyword.is_empty() {
            let pola = format!("%{keyword}%");
            conditions.push("(nama_barang LIKE ? OR COALESCE(barcode, '') LIKE ?)");
            params.push(Value::Text(pola.clone()));
            params.push(Value::Text(pola));
        }

        if !satuan_filter.is_empty() && satuan_filter != "Semua" {
            conditions.push("satuan = ?");
            params.push(Value::Text(satuan_filter.to_string()));
        }

        match stok_filter {
            StockFilter::Tersedia => conditions.push("stok > 15"),
            StockFilter::Menipis => conditions.push("stok BETWEEN 1 AND 15"),
            StockFilter::Habis => conditions.push("stok <= 0"),
            StockFilter::Semua => {}
        }

        let sql = format!(
            "SELECT id, COALESCE(barcode, '-'), nama_barang, satuan, harga_beli, harga_jual, stok \
             FROM products \
             WHERE {} \
             ORDER BY {}",
            conditions.join(" AND "),
            sort_by.as_sql()
        );

        let mut stmt = self.conn.prepare(&sql)?;
        let rows = stmt.query_map(params_from_iter(params), |row| {
            Ok(Product {
                id: row.get(0)?,
                barcode: row.get(1)?,
                nama_barang: row.get(2)?,
                satuan: row.get(3)?,
                harga_beli: row.get(4)?,
                harga_jual: row.get(5)?,
                stok: row.get(6)?,
            })
        })?;
        collect_rows(rows)
    }

    pub fn get_products_for_dropdown(
        &self,
        keyword: &str,
        only_regular: bool,
    ) -> Result<Vec<ProductOption>> {
        let mut conditions = vec!["COALESCE(is_deleted, 0) = 0"];
        let mut params: Vec<Value> = Vec::new();

        if only_regular {
            conditions.push("COALESCE(is_ecer, 0) = 0");
        }

        if !keyword.is_empty() {
            let pola = format!("%{keyword}%");
            conditions.push("(nama_barang LIKE ? OR COALESCE(barcode, '') LIKE ?)");
            params.push(Value::Text(pola.clone()));
            params.push(Value::Text(pola));
        }

        let sql = format!(
            "SELECT id, nama_barang, harga_beli, stok FROM products WHERE {} ORDER BY id ASC",
            conditions.join(" AND ")
        );
        let mut stmt = self.conn.prepare(&sql)?;
        let rows = stmt.query_map(params_from_iter(params), |row| {
            Ok(ProductOption {
                id: row.get(0)?,
                nama_barang: row.get(1)?,
                harga_beli: row.get(2)?,
                stok: row.get(3)?,
            })
        })?;
        collect_rows(rows)
    }

    pub fn get_stock_logs(&self, product_id: i64) -> Result<Vec<StockLog>> {
        let mut stmt = self.conn.prepare(
            "SELECT tanggal, tipe, qty_perubahan, COALESCE(keterangan, '-') \
             FROM stock_logs \
             WHERE product_id = ?1 \
             ORDER BY id DESC",
        )?;
        let rows = stmt.query_map([product_id], |row| {
            Ok(StockLog {
                tanggal: row.get(0)?,
                tipe: row.get(1)?,
                qty_perubahan: row.get(2)?,
                keterangan: row.get(3)?,
            })
        })?;
        collect_rows(rows)
    }

    pub fn add_existing_stock(
        &mut self,
        prod_id: i64,
        jumlah: i64,
        harga_beli_baru: i64,
    ) -> Result<()> {
        let tx = self.conn.transaction()?;
        let affected = tx.execute(
            "UPDATE products SET stok = stok + ?1, harga_beli = ?2 WHERE id = ?3",
            params![jumlah, harga_beli_baru, prod_id],
        )?;
        if affected == 0 {
            return Err(BukutukuError::NotFound(
                "Barang tidak ditemukan.".to_string(),
            ));
        }
        let ket = format!(
            "Tambah stok, update harga beli Rp {}",
            format_ribuan(harga_beli_baru)
        );
        tx.execute(
            "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) \
             VALUES (?1, 'masuk', ?2, ?3)",
            params![prod_id, jumlah, ket],
        )?;
        tx.commit()?;
        Ok(())
    }

    /// Menambah produk reguler baru. Bila `barcode` kosong, dibuat `AUTO-yymmddHHMMSS`.
    /// Mengembalikan `(product_id, barcode_final)`.
    pub fn add_new_product(
        &mut self,
        barcode: &str,
        nama_barang: &str,
        satuan: &str,
        harga_beli: i64,
        harga_jual: i64,
        stok_awal: i64,
    ) -> Result<(i64, String)> {
        let barcode_final = if barcode.trim().is_empty() {
            format!("AUTO-{}", Local::now().format("%y%m%d%H%M%S"))
        } else {
            barcode.trim().to_string()
        };

        let tx = self.conn.transaction()?;
        tx.execute(
            "INSERT INTO products \
             (barcode, nama_barang, satuan, harga_beli, harga_jual, stok, is_ecer, parent_product_id, is_deleted) \
             VALUES (?1, ?2, ?3, ?4, ?5, ?6, 0, NULL, 0)",
            params![
                barcode_final,
                nama_barang,
                satuan,
                harga_beli,
                harga_jual,
                stok_awal
            ],
        )?;
        let prod_id = tx.last_insert_rowid();
        let ket = format!("Produk baru ditambahkan (stok awal {stok_awal})");
        tx.execute(
            "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) \
             VALUES (?1, 'baru', ?2, ?3)",
            params![prod_id, stok_awal, ket],
        )?;
        tx.commit()?;
        Ok((prod_id, barcode_final))
    }

    /// Menghapus barang secara soft-delete (`is_deleted = 1`). Syarat: stok harus 0.
    pub fn delete_product(&mut self, prod_id: i64) -> Result<()> {
        let tx = self.conn.transaction()?;
        let row: Option<(String, i64, i64)> = tx
            .query_row(
                "SELECT nama_barang, stok, COALESCE(is_deleted, 0) FROM products WHERE id = ?1",
                [prod_id],
                |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)),
            )
            .optional()?;

        let (nama, stok, is_deleted) = row.ok_or_else(|| {
            BukutukuError::NotFound("Barang tidak ditemukan.".to_string())
        })?;
        if is_deleted == 1 {
            return Err(BukutukuError::Validation(format!(
                "Barang '{nama}' sudah dihapus sebelumnya."
            )));
        }
        if stok != 0 {
            return Err(BukutukuError::Validation(format!(
                "Barang '{nama}' tidak dapat dihapus karena stok masih {stok}.\nStok harus 0 terlebih dahulu."
            )));
        }

        tx.execute(
            "UPDATE products SET is_deleted = 1 WHERE id = ?1",
            [prod_id],
        )?;
        tx.execute(
            "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) \
             VALUES (?1, 'hapus', 0, ?2)",
            params![prod_id, format!("Barang '{nama}' dihapus dari daftar aktif")],
        )?;
        tx.commit()?;
        Ok(())
    }

    pub fn update_product(
        &mut self,
        prod_id: i64,
        nama_barang: &str,
        harga_beli: i64,
        harga_jual: i64,
    ) -> Result<()> {
        let tx = self.conn.transaction()?;
        let exists: Option<i64> = tx
            .query_row(
                "SELECT id FROM products WHERE id = ?1 AND COALESCE(is_deleted, 0) = 0",
                [prod_id],
                |r| r.get(0),
            )
            .optional()?;
        if exists.is_none() {
            return Err(BukutukuError::NotFound(
                "Barang tidak ditemukan.".to_string(),
            ));
        }
        tx.execute(
            "UPDATE products SET nama_barang = ?1, harga_beli = ?2, harga_jual = ?3 WHERE id = ?4",
            params![nama_barang, harga_beli, harga_jual, prod_id],
        )?;
        tx.commit()?;
        Ok(())
    }

    /// Memecah stok barang induk (reguler) menjadi produk ecer.
    /// Mengembalikan `(ecer_product_id, nama_produk_ecer)`.
    pub fn process_ecer(
        &mut self,
        parent_id: i64,
        qty_pack: i64,
        jumlah_hasil: i64,
        harga_jual_ecer: i64,
        nama_ecer: Option<&str>,
        satuan_ecer: &str,
    ) -> Result<(i64, String)> {
        if qty_pack <= 0 {
            return Err(BukutukuError::Validation(
                "Jumlah barang induk yang dipecah harus lebih dari 0.".to_string(),
            ));
        }
        if jumlah_hasil <= 0 {
            return Err(BukutukuError::Validation(
                "Jumlah hasil ecer harus lebih dari 0.".to_string(),
            ));
        }

        let tx = self.conn.transaction()?;
        let parent: Option<(String, String, i64, i64)> = tx
            .query_row(
                "SELECT nama_barang, satuan, harga_beli, stok FROM products WHERE id = ?1",
                [parent_id],
                |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?)),
            )
            .optional()?;

        let (nama_induk, satuan_induk, harga_beli_induk, stok_induk) = parent.ok_or_else(|| {
            BukutukuError::NotFound("Barang induk tidak ditemukan.".to_string())
        })?;

        if qty_pack > stok_induk {
            return Err(BukutukuError::Validation(format!(
                "Stok '{nama_induk}' tidak cukup (tersedia {stok_induk}, diminta {qty_pack})."
            )));
        }

        let nama_produk_ecer = nama_ecer
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .unwrap_or(&nama_induk)
            .to_string();

        // Python memakai round() (round-half-to-even), sama dengan f64::round_ties_even()
        let harga_beli_per_ecer =
            ((harga_beli_induk * qty_pack) as f64 / jumlah_hasil as f64).round_ties_even() as i64;

        tx.execute(
            "UPDATE products SET stok = stok - ?1 WHERE id = ?2",
            params![qty_pack, parent_id],
        )?;
        tx.execute(
            "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) \
             VALUES (?1, 'ecer_keluar', ?2, ?3)",
            params![
                parent_id,
                -qty_pack,
                format!("Diecer {qty_pack} {satuan_induk} -> {jumlah_hasil} {satuan_ecer}")
            ],
        )?;

        let existing_ecer: Option<i64> = tx
            .query_row(
                "SELECT id FROM products \
                 WHERE parent_product_id = ?1 \
                   AND COALESCE(is_ecer, 0) = 1 \
                   AND COALESCE(is_deleted, 0) = 0 \
                 LIMIT 1",
                [parent_id],
                |r| r.get(0),
            )
            .optional()?;

        let ecer_id = if let Some(eid) = existing_ecer {
            tx.execute(
                "UPDATE products \
                 SET stok = stok + ?1, harga_beli = ?2, harga_jual = ?3, satuan = ?4, nama_barang = ?5 \
                 WHERE id = ?6",
                params![
                    jumlah_hasil,
                    harga_beli_per_ecer,
                    harga_jual_ecer,
                    satuan_ecer,
                    nama_produk_ecer,
                    eid
                ],
            )?;
            eid
        } else {
            let barcode_ecer = format!("ECR-{parent_id}-{}", Local::now().format("%H%M%S"));
            tx.execute(
                "INSERT INTO products \
                 (barcode, nama_barang, satuan, harga_beli, harga_jual, stok, is_ecer, parent_product_id, is_deleted) \
                 VALUES (?1, ?2, ?3, ?4, ?5, ?6, 1, ?7, 0)",
                params![
                    barcode_ecer,
                    nama_produk_ecer,
                    satuan_ecer,
                    harga_beli_per_ecer,
                    harga_jual_ecer,
                    jumlah_hasil,
                    parent_id
                ],
            )?;
            tx.last_insert_rowid()
        };

        tx.execute(
            "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) \
             VALUES (?1, 'ecer_masuk', ?2, ?3)",
            params![
                ecer_id,
                jumlah_hasil,
                format!(
                    "Hasil ecer dari {qty_pack} {satuan_induk} {nama_induk} (Harga Rp {})",
                    format_ribuan(harga_jual_ecer)
                )
            ],
        )?;

        tx.commit()?;
        Ok((ecer_id, nama_produk_ecer))
    }

    pub fn write_off_stock(
        &mut self,
        prod_id: i64,
        jumlah: i64,
        keterangan: &str,
    ) -> Result<()> {
        let tx = self.conn.transaction()?;
        let row: Option<(String, i64)> = tx
            .query_row(
                "SELECT nama_barang, stok FROM products WHERE id = ?1",
                [prod_id],
                |r| Ok((r.get(0)?, r.get(1)?)),
            )
            .optional()?;
        let (nama, stok_saat_ini) = row.ok_or_else(|| {
            BukutukuError::NotFound("Barang tidak ditemukan.".to_string())
        })?;
        if jumlah > stok_saat_ini {
            return Err(BukutukuError::Validation(format!(
                "Jumlah WO ({jumlah}) melebihi stok '{nama}' saat ini ({stok_saat_ini})."
            )));
        }
        tx.execute(
            "UPDATE products SET stok = stok - ?1 WHERE id = ?2",
            params![jumlah, prod_id],
        )?;
        let ket = if keterangan.is_empty() {
            "Write-Off"
        } else {
            keterangan
        };
        tx.execute(
            "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) \
             VALUES (?1, 'write_off', ?2, ?3)",
            params![prod_id, -jumlah, ket],
        )?;
        tx.commit()?;
        Ok(())
    }

    // -------------------------------------------------------------------------
    // Transactions
    // -------------------------------------------------------------------------

    pub fn save_transaction(
        &mut self,
        cart_items: &[CartItem],
        total_belanja: i64,
        bayar: i64,
        customer_id: Option<i64>,
    ) -> Result<SavedTransaction> {
        if cart_items.is_empty() {
            return Err(BukutukuError::Validation(
                "Keranjang masih kosong.".to_string(),
            ));
        }
        let kembalian = bayar - total_belanja;
        let no_struk = format!("INV-{}", Local::now().format("%Y%m%d-%H%M%S"));

        let tx = self.conn.transaction()?;
        tx.execute(
            "INSERT INTO transactions \
             (no_struk, total_belanja, bayar, kembalian, status, customer_id) \
             VALUES (?1, ?2, ?3, ?4, 'SELESAI', ?5)",
            params![no_struk, total_belanja, bayar, kembalian, customer_id],
        )?;
        let transaction_id = tx.last_insert_rowid();

        for item in cart_items {
            tx.execute(
                "INSERT INTO transaction_items \
                 (transaction_id, product_id, harga_satuan, qty, subtotal) \
                 VALUES (?1, ?2, ?3, ?4, ?5)",
                params![transaction_id, item.id, item.harga, item.qty, item.subtotal],
            )?;
            tx.execute(
                "UPDATE products SET stok = stok - ?1 WHERE id = ?2",
                params![item.qty, item.id],
            )?;
            tx.execute(
                "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) \
                 VALUES (?1, 'penjualan', ?2, ?3)",
                params![item.id, -item.qty, format!("Penjualan {no_struk}")],
            )?;
        }

        tx.execute(
            "INSERT INTO cash_flow (tipe, kategori, keterangan, nominal) \
             VALUES ('masuk', 'Penjualan', ?1, ?2)",
            params![format!("Transaksi {no_struk}"), total_belanja],
        )?;

        tx.commit()?;
        Ok(SavedTransaction {
            transaction_id,
            no_struk,
            kembalian,
        })
    }

    pub fn get_transactions(
        &self,
        status_filter: TransactionStatusFilter,
        keyword: &str,
        sort_by: TransactionSort,
        tgl_awal: Option<&str>,
        tgl_akhir: Option<&str>,
    ) -> Result<Vec<TransactionRecord>> {
        let mut conditions: Vec<&str> = Vec::new();
        let mut params: Vec<Value> = Vec::new();

        match status_filter {
            TransactionStatusFilter::Selesai => {
                conditions.push("COALESCE(status, 'SELESAI') = ?");
                params.push(Value::Text("SELESAI".to_string()));
            }
            TransactionStatusFilter::Dibatalkan => {
                conditions.push("COALESCE(status, 'SELESAI') = ?");
                params.push(Value::Text("DIBATALKAN".to_string()));
            }
            TransactionStatusFilter::Semua => {}
        }

        if !keyword.is_empty() {
            let pola = format!("%{keyword}%");
            conditions.push(
                "(no_struk LIKE ? OR tanggal LIKE ? OR COALESCE(keterangan_batal, '') LIKE ?)",
            );
            params.push(Value::Text(pola.clone()));
            params.push(Value::Text(pola.clone()));
            params.push(Value::Text(pola));
        }

        if let (Some(awal), Some(akhir)) = (tgl_awal, tgl_akhir) {
            if !awal.is_empty() && !akhir.is_empty() {
                conditions.push("substr(tanggal, 1, 10) BETWEEN ? AND ?");
                params.push(Value::Text(awal.to_string()));
                params.push(Value::Text(akhir.to_string()));
            }
        }

        let where_clause = if conditions.is_empty() {
            String::new()
        } else {
            format!("WHERE {}", conditions.join(" AND "))
        };

        let sql = format!(
            "SELECT id, no_struk, tanggal, total_belanja, bayar, kembalian, \
                    COALESCE(status, 'SELESAI'), COALESCE(keterangan_batal, '-') \
             FROM transactions \
             {where_clause} \
             ORDER BY {}",
            sort_by.as_sql()
        );

        let mut stmt = self.conn.prepare(&sql)?;
        let rows = stmt.query_map(params_from_iter(params), |row| {
            Ok(TransactionRecord {
                id: row.get(0)?,
                no_struk: row.get(1)?,
                tanggal: row.get(2)?,
                total_belanja: row.get(3)?,
                bayar: row.get(4)?,
                kembalian: row.get(5)?,
                status: row.get(6)?,
                keterangan_batal: row.get(7)?,
            })
        })?;
        collect_rows(rows)
    }

    pub fn get_transaction_items(&self, trx_id: i64) -> Result<Vec<TransactionItemDetail>> {
        let mut stmt = self.conn.prepare(
            "SELECT p.nama_barang, ti.harga_satuan, ti.qty, ti.subtotal \
             FROM transaction_items ti \
             JOIN products p ON p.id = ti.product_id \
             WHERE ti.transaction_id = ?1 \
             ORDER BY ti.id ASC",
        )?;
        let rows = stmt.query_map([trx_id], |row| {
            Ok(TransactionItemDetail {
                nama_barang: row.get(0)?,
                harga_satuan: row.get(1)?,
                qty: row.get(2)?,
                subtotal: row.get(3)?,
            })
        })?;
        collect_rows(rows)
    }

    pub fn cancel_transaction(&mut self, trx_id: i64, keterangan: &str) -> Result<()> {
        let tx = self.conn.transaction()?;
        let row: Option<(String, i64, String)> = tx
            .query_row(
                "SELECT no_struk, total_belanja, COALESCE(status, 'SELESAI') \
                 FROM transactions WHERE id = ?1",
                [trx_id],
                |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)),
            )
            .optional()?;

        let (no_struk, total_belanja, status) = row.ok_or_else(|| {
            BukutukuError::NotFound("Transaksi tidak ditemukan.".to_string())
        })?;
        if status == "DIBATALKAN" {
            return Err(BukutukuError::Validation(format!(
                "Transaksi {no_struk} sudah pernah dibatalkan."
            )));
        }

        let waktu_batal = Local::now().format("%Y-%m-%d %H:%M:%S").to_string();
        tx.execute(
            "UPDATE transactions \
             SET status = 'DIBATALKAN', keterangan_batal = ?1, tanggal_batal = ?2 \
             WHERE id = ?3",
            params![keterangan, waktu_batal, trx_id],
        )?;

        let items: Vec<(i64, i64)> = {
            let mut stmt = tx.prepare(
                "SELECT product_id, qty FROM transaction_items WHERE transaction_id = ?1",
            )?;
            let mapped = stmt.query_map([trx_id], |r| {
                Ok((r.get::<_, i64>(0)?, r.get::<_, i64>(1)?))
            })?;
            collect_rows(mapped)?
        };

        for (prod_id, qty) in items {
            tx.execute(
                "UPDATE products SET stok = stok + ?1 WHERE id = ?2",
                params![qty, prod_id],
            )?;
            tx.execute(
                "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) \
                 VALUES (?1, 'batal_jual', ?2, ?3)",
                params![prod_id, qty, format!("Batal {no_struk}: {keterangan}")],
            )?;
        }

        tx.execute(
            "INSERT INTO cash_flow (tipe, kategori, keterangan, nominal) \
             VALUES ('keluar', 'Batal Penjualan', ?1, ?2)",
            params![format!("Batal {no_struk}: {keterangan}"), total_belanja],
        )?;

        tx.commit()?;
        Ok(())
    }

    // -------------------------------------------------------------------------
    // Cash Flow
    // -------------------------------------------------------------------------

    pub fn add_cash_flow(
        &self,
        tipe: &str,
        kategori: &str,
        keterangan: &str,
        nominal: i64,
    ) -> Result<()> {
        self.conn.execute(
            "INSERT INTO cash_flow (tipe, kategori, keterangan, nominal) \
             VALUES (?1, ?2, ?3, ?4)",
            params![tipe, kategori, keterangan, nominal],
        )?;
        Ok(())
    }

    pub fn get_cash_summary_and_logs(
        &self,
        tipe_filter: CashFlowTypeFilter,
        keyword: &str,
        sort_by: CashFlowSort,
    ) -> Result<CashSummary> {
        let total_masuk: i64 = self.conn.query_row(
            "SELECT COALESCE(SUM(nominal), 0) FROM cash_flow WHERE tipe = 'masuk'",
            [],
            |r| r.get(0),
        )?;
        let total_keluar: i64 = self.conn.query_row(
            "SELECT COALESCE(SUM(nominal), 0) FROM cash_flow WHERE tipe = 'keluar'",
            [],
            |r| r.get(0),
        )?;
        let saldo = total_masuk - total_keluar;

        let mut conditions: Vec<&str> = Vec::new();
        let mut params: Vec<Value> = Vec::new();

        match tipe_filter {
            CashFlowTypeFilter::Masuk => {
                conditions.push("tipe = ?");
                params.push(Value::Text("masuk".to_string()));
            }
            CashFlowTypeFilter::Keluar => {
                conditions.push("tipe = ?");
                params.push(Value::Text("keluar".to_string()));
            }
            CashFlowTypeFilter::Semua => {}
        }

        if !keyword.is_empty() {
            let pola = format!("%{keyword}%");
            conditions.push("(kategori LIKE ? OR keterangan LIKE ? OR tanggal LIKE ?)");
            params.push(Value::Text(pola.clone()));
            params.push(Value::Text(pola.clone()));
            params.push(Value::Text(pola));
        }

        let where_clause = if conditions.is_empty() {
            String::new()
        } else {
            format!("WHERE {}", conditions.join(" AND "))
        };

        let sql = format!(
            "SELECT id, tanggal, tipe, kategori, COALESCE(keterangan, ''), nominal \
             FROM cash_flow \
             {where_clause} \
             ORDER BY {}",
            sort_by.as_sql()
        );
        let mut stmt = self.conn.prepare(&sql)?;
        let rows = stmt.query_map(params_from_iter(params), |row| {
            Ok(CashFlowLog {
                id: row.get(0)?,
                tanggal: row.get(1)?,
                tipe: row.get(2)?,
                kategori: row.get(3)?,
                keterangan: row.get(4)?,
                nominal: row.get(5)?,
            })
        })?;
        let logs = collect_rows(rows)?;

        Ok(CashSummary {
            total_masuk,
            total_keluar,
            saldo,
            logs,
        })
    }

    // -------------------------------------------------------------------------
    // Reports
    // -------------------------------------------------------------------------

    pub fn get_sales_report(&self, start_date: &str, end_date: &str) -> Result<SalesReport> {
        let (jumlah_transaksi, total_penjualan): (i64, i64) = self.conn.query_row(
            "SELECT COUNT(*), COALESCE(SUM(total_belanja), 0) \
             FROM transactions \
             WHERE COALESCE(status, 'SELESAI') = 'SELESAI' \
               AND date(tanggal) BETWEEN date(?1) AND date(?2)",
            params![start_date, end_date],
            |r| Ok((r.get(0)?, r.get(1)?)),
        )?;

        let mut stmt = self.conn.prepare(
            "SELECT \
                p.id, \
                CASE WHEN COALESCE(p.is_ecer, 0) = 1 THEN '[ECER] ' || p.nama_barang ELSE p.nama_barang END AS nama_tampil, \
                p.satuan, \
                ti.harga_satuan, \
                SUM(ti.qty) AS total_qty, \
                SUM(ti.subtotal) AS total_subtotal \
             FROM transaction_items ti \
             JOIN transactions t ON t.id = ti.transaction_id \
             JOIN products p ON p.id = ti.product_id \
             WHERE COALESCE(t.status, 'SELESAI') = 'SELESAI' \
               AND date(t.tanggal) BETWEEN date(?1) AND date(?2) \
             GROUP BY p.id, p.nama_barang, p.satuan, p.is_ecer, ti.harga_satuan \
             ORDER BY total_qty DESC, nama_tampil ASC",
        )?;
        let rows = stmt.query_map(params![start_date, end_date], |row| {
            Ok(SalesReportItem {
                product_id: row.get(0)?,
                nama_tampil: row.get(1)?,
                satuan: row.get(2)?,
                harga_satuan: row.get(3)?,
                total_qty: row.get(4)?,
                total_subtotal: row.get(5)?,
            })
        })?;
        let items = collect_rows(rows)?;
        let total_qty = items.iter().map(|i| i.total_qty).sum();

        Ok(SalesReport {
            jumlah_transaksi,
            total_qty,
            total_penjualan,
            items,
        })
    }

    pub fn get_operational_expense(&self, start_date: &str, end_date: &str) -> Result<i64> {
        let val: i64 = self.conn.query_row(
            "SELECT COALESCE(SUM(ABS(nominal)), 0) \
             FROM cash_flow \
             WHERE tipe = 'keluar' \
               AND LOWER(TRIM(kategori)) = 'operasional' \
               AND date(tanggal) BETWEEN date(?1) AND date(?2)",
            params![start_date, end_date],
            |r| r.get(0),
        )?;
        Ok(val)
    }

    pub fn get_write_off_value(&self, start_date: &str, end_date: &str) -> Result<i64> {
        let val: i64 = self.conn.query_row(
            "SELECT COALESCE(SUM(ABS(sl.qty_perubahan) * COALESCE(p.harga_beli, 0)), 0) \
             FROM stock_logs sl \
             JOIN products p ON p.id = sl.product_id \
             WHERE sl.tipe = 'write_off' \
               AND date(sl.tanggal) BETWEEN date(?1) AND date(?2)",
            params![start_date, end_date],
            |r| r.get(0),
        )?;
        Ok(val)
    }

    pub fn get_stock_movement_report(
        &self,
        start_date: &str,
        end_date: &str,
        only_ecer: bool,
    ) -> Result<Vec<StockMovementItem>> {
        let ecer_flag: i64 = if only_ecer { 1 } else { 0 };
        let mut stmt = self.conn.prepare(
            "SELECT \
                p.id, \
                COALESCE(p.barcode, '-'), \
                p.nama_barang, \
                p.satuan, \
                p.harga_beli, \
                p.harga_jual, \
                p.stok, \
                COALESCE(SUM(CASE WHEN sl.qty_perubahan > 0 THEN sl.qty_perubahan ELSE 0 END), 0) AS total_masuk, \
                COALESCE(SUM(CASE WHEN sl.qty_perubahan < 0 THEN sl.qty_perubahan ELSE 0 END), 0) AS total_keluar \
             FROM products p \
             LEFT JOIN stock_logs sl \
                ON sl.product_id = p.id \
               AND date(sl.tanggal) BETWEEN date(?1) AND date(?2) \
             WHERE COALESCE(p.is_deleted, 0) = 0 \
               AND COALESCE(p.is_ecer, 0) = ?3 \
             GROUP BY p.id, p.barcode, p.nama_barang, p.satuan, p.harga_beli, p.harga_jual, p.stok \
             ORDER BY p.nama_barang ASC",
        )?;
        let rows = stmt.query_map(params![start_date, end_date, ecer_flag], |row| {
            Ok(StockMovementItem {
                id: row.get(0)?,
                barcode: row.get(1)?,
                nama_barang: row.get(2)?,
                satuan: row.get(3)?,
                harga_beli: row.get(4)?,
                harga_jual: row.get(5)?,
                stok: row.get(6)?,
                total_masuk: row.get(7)?,
                total_keluar: row.get(8)?,
            })
        })?;
        collect_rows(rows)
    }

    // -------------------------------------------------------------------------
    // Customers
    // -------------------------------------------------------------------------

    pub fn get_customers(&self, keyword: &str) -> Result<Vec<Customer>> {
        if keyword.is_empty() {
            let mut stmt = self.conn.prepare(
                "SELECT id, nama, COALESCE(no_wa, '') \
                 FROM customers \
                 WHERE COALESCE(is_deleted, 0) = 0 \
                 ORDER BY nama ASC",
            )?;
            let rows = stmt.query_map([], |row| {
                Ok(Customer {
                    id: row.get(0)?,
                    nama: row.get(1)?,
                    no_wa: row.get(2)?,
                })
            })?;
            collect_rows(rows)
        } else {
            let pola = format!("%{keyword}%");
            let mut stmt = self.conn.prepare(
                "SELECT id, nama, COALESCE(no_wa, '') \
                 FROM customers \
                 WHERE COALESCE(is_deleted, 0) = 0 \
                   AND (nama LIKE ?1 OR COALESCE(no_wa, '') LIKE ?2) \
                 ORDER BY nama ASC",
            )?;
            let rows = stmt.query_map(params![pola, pola], |row| {
                Ok(Customer {
                    id: row.get(0)?,
                    nama: row.get(1)?,
                    no_wa: row.get(2)?,
                })
            })?;
            collect_rows(rows)
        }
    }

    pub fn get_customers_with_sales(
        &self,
        keyword: &str,
        start_date: Option<&str>,
        end_date: Option<&str>,
    ) -> Result<Vec<CustomerWithSales>> {
        let trx_cols = table_columns(&self.conn, "transactions")?;
        let has_customer_id = trx_cols.contains("customer_id");

        let customers = self.get_customers(keyword)?;
        if customers.is_empty() {
            return Ok(Vec::new());
        }

        let mut all_stats: HashMap<i64, (i64, i64)> = HashMap::new();
        let mut range_stats: HashMap<i64, (i64, i64)> = HashMap::new();

        if has_customer_id {
            let mut stmt = self.conn.prepare(
                "SELECT customer_id, COUNT(*), COALESCE(SUM(total_belanja), 0) \
                 FROM transactions \
                 WHERE customer_id IS NOT NULL \
                   AND COALESCE(status, 'SELESAI') = 'SELESAI' \
                 GROUP BY customer_id",
            )?;
            let rows = stmt.query_map([], |r| {
                Ok((
                    r.get::<_, i64>(0)?,
                    r.get::<_, i64>(1)?,
                    r.get::<_, i64>(2)?,
                ))
            })?;
            for item in rows {
                let (cid, cnt, total): (i64, i64, i64) = item?;
                all_stats.insert(cid, (total, cnt));
            }

            if let (Some(sd), Some(ed)) = (start_date, end_date) {
                if !sd.is_empty() && !ed.is_empty() {
                    let mut stmt = self.conn.prepare(
                        "SELECT customer_id, COUNT(*), COALESCE(SUM(total_belanja), 0) \
                         FROM transactions \
                         WHERE customer_id IS NOT NULL \
                           AND COALESCE(status, 'SELESAI') = 'SELESAI' \
                           AND date(tanggal) BETWEEN date(?1) AND date(?2) \
                         GROUP BY customer_id",
                    )?;
                    let rows = stmt.query_map(params![sd, ed], |r| {
                        Ok((
                            r.get::<_, i64>(0)?,
                            r.get::<_, i64>(1)?,
                            r.get::<_, i64>(2)?,
                        ))
                    })?;
                    for item in rows {
                        let (cid, cnt, total): (i64, i64, i64) = item?;
                        range_stats.insert(cid, (total, cnt));
                    }
                }
            }
        }

        Ok(customers
            .into_iter()
            .map(|c| {
                let (total_all_time, trx_all_time) = all_stats.get(&c.id).copied().unwrap_or((0, 0));
                let (total_range, trx_range) = range_stats.get(&c.id).copied().unwrap_or((0, 0));
                CustomerWithSales {
                    id: c.id,
                    nama: c.nama,
                    no_wa: c.no_wa,
                    total_all_time,
                    trx_all_time,
                    total_range,
                    trx_range,
                }
            })
            .collect())
    }

    pub fn add_customer(&self, nama: &str, no_wa: &str) -> Result<i64> {
        self.conn.execute(
            "INSERT INTO customers (nama, no_wa, is_deleted) VALUES (?1, ?2, 0)",
            params![nama.trim(), no_wa.trim()],
        )?;
        Ok(self.conn.last_insert_rowid())
    }

    pub fn update_customer(&self, cust_id: i64, nama: &str, no_wa: &str) -> Result<()> {
        self.conn.execute(
            "UPDATE customers SET nama = ?1, no_wa = ?2 WHERE id = ?3",
            params![nama.trim(), no_wa.trim(), cust_id],
        )?;
        Ok(())
    }

    pub fn delete_customer(&self, cust_id: i64) -> Result<()> {
        self.conn.execute(
            "UPDATE customers SET is_deleted = 1 WHERE id = ?1",
            [cust_id],
        )?;
        Ok(())
    }

    // -------------------------------------------------------------------------
    // Backup / Restore / Reset
    // -------------------------------------------------------------------------

    /// Menyalin file database saat ini ke `dest_path` sebagai backup.
    pub fn export_database(&self, dest_path: impl AsRef<Path>) -> Result<()> {
        let src = self.path.as_deref().ok_or_else(|| {
            BukutukuError::Validation(
                "Export hanya didukung untuk database berbasis file.".to_string(),
            )
        })?;
        fs::copy(src, dest_path)?;
        Ok(())
    }

    /// Memvalidasi dan mengimpor file backup `.db` ke path database aktif, lalu menjalankan migrasi.
    pub fn import_database(&mut self, src_path: impl AsRef<Path>) -> Result<()> {
        let dest = self.path.clone().ok_or_else(|| {
            BukutukuError::Validation(
                "Import hanya didukung untuk database berbasis file.".to_string(),
            )
        })?;

        let src_ref = src_path.as_ref();
        {
            let test_conn = Connection::open(src_ref)?;
            let exists: Option<String> = test_conn
                .query_row(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='products'",
                    [],
                    |r| r.get(0),
                )
                .optional()?;
            if exists.is_none() {
                return Err(BukutukuError::Validation(
                    "File yang dipilih bukan database BukuTuku yang valid.".to_string(),
                ));
            }
        }

        // Ganti koneksi sementara dengan in-memory sebelum menimpa file di Windows
        let placeholder = Connection::open_in_memory()?;
        let old_conn = std::mem::replace(&mut self.conn, placeholder);
        drop(old_conn);

        fs::copy(src_ref, &dest)?;
        let new_conn = Connection::open(&dest)?;
        new_conn.execute_batch("PRAGMA foreign_keys = ON;")?;
        self.conn = new_conn;
        self.init_db()?;
        Ok(())
    }

    /// Mengosongkan semua data transaksi, stok, kas, pelanggan, dan produk.
    /// Tabel `settings` tetap dipertahankan (sama seperti `database.clear_database()`).
    pub fn clear_database(&mut self) -> Result<()> {
        let tx = self.conn.transaction()?;
        tx.execute("DELETE FROM transaction_items", [])?;
        tx.execute("DELETE FROM transactions", [])?;
        tx.execute("DELETE FROM stock_logs", [])?;
        tx.execute("DELETE FROM cash_flow", [])?;
        tx.execute("DELETE FROM customers", [])?;
        tx.execute("DELETE FROM products", [])?;
        // sqlite_sequence hanya ada jika minimal satu AUTOINCREMENT pernah digunakan
        let has_seq: Option<String> = tx
            .query_row(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='sqlite_sequence'",
                [],
                |r| r.get(0),
            )
            .optional()?;
        if has_seq.is_some() {
            tx.execute(
                "DELETE FROM sqlite_sequence WHERE name IN \
                 ('products', 'transactions', 'transaction_items', 'stock_logs', 'cash_flow', 'customers')",
                [],
            )?;
        }
        tx.commit()?;
        Ok(())
    }
}

fn table_columns(conn: &Connection, table: &str) -> Result<HashSet<String>> {
    let mut stmt = conn.prepare(&format!("PRAGMA table_info({table})"))?;
    let rows = stmt.query_map([], |row| row.get::<_, String>(1))?;
    let mut cols = HashSet::new();
    for item in rows {
        cols.insert(item?);
    }
    Ok(cols)
}

fn collect_rows<T>(rows: rusqlite::MappedRows<'_, impl FnMut(&rusqlite::Row<'_>) -> rusqlite::Result<T>>) -> Result<Vec<T>> {
    let mut out = Vec::new();
    for row in rows {
        out.push(row?);
    }
    Ok(out)
}
