import shutil
import sqlite3
from datetime import datetime

DB_NAME = "toserba.db"


def get_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.executescript("""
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
    """)

    # Migrasi aman untuk database lama
    cur.execute("PRAGMA table_info(products)")
    prod_cols = {row[1] for row in cur.fetchall()}
    if "is_ecer" not in prod_cols:
        cur.execute("ALTER TABLE products ADD COLUMN is_ecer INTEGER DEFAULT 0")
    if "parent_product_id" not in prod_cols:
        cur.execute("ALTER TABLE products ADD COLUMN parent_product_id INTEGER")
    if "is_deleted" not in prod_cols:
        cur.execute("ALTER TABLE products ADD COLUMN is_deleted INTEGER DEFAULT 0")

    cur.execute("PRAGMA table_info(transactions)")
    trx_cols = {row[1] for row in cur.fetchall()}
    if "status" not in trx_cols:
        cur.execute("ALTER TABLE transactions ADD COLUMN status TEXT DEFAULT 'SELESAI'")
    if "keterangan_batal" not in trx_cols:
        cur.execute("ALTER TABLE transactions ADD COLUMN keterangan_batal TEXT")
    if "tanggal_batal" not in trx_cols:
        cur.execute("ALTER TABLE transactions ADD COLUMN tanggal_batal TEXT")
    if "customer_id" not in trx_cols:
        cur.execute("ALTER TABLE transactions ADD COLUMN customer_id INTEGER")

    cur.execute("PRAGMA table_info(customers)")
    cust_cols = {row[1] for row in cur.fetchall()}
    if cust_cols and "is_deleted" not in cust_cols:
        cur.execute("ALTER TABLE customers ADD COLUMN is_deleted INTEGER DEFAULT 0")

    conn.commit()
    conn.close()


def seed_dummy_data():
    conn = get_connection()
    cur = conn.cursor()

    dummy_products = [
        ("8991001001", "Buku Tulis Kiky 38 Lembar", "pcs", 3500, 4500, 60, 0, None, 0),
        ("8991001002", "Buku Tulis Kiky 58 Lembar", "pcs", 5000, 6500, 40, 0, None, 0),
        ("8991001003", "Buku Tulis Sidu 38 Lembar", "pcs", 3200, 4000, 80, 0, None, 0),
        ("8991001004", "Buku Gambar A4 Kiky", "pcs", 6000, 8000, 25, 0, None, 0),
        ("8991001005", "Pulpen Standard AE7 Hitam", "pcs", 2000, 3000, 100, 0, None, 0),
        ("8991001006", "Pensil 2B Faber-Castell", "pcs", 3500, 5000, 50, 0, None, 0),
        ("8991001007", "Kertas Mika", "pack", 25000, 35000, 10, 0, None, 0),
        ("8992001001", "Indomie Goreng 85g", "pcs", 2800, 3500, 120, 0, None, 0),
        ("8992001002", "Indomie Kuah Ayam Bawang", "pcs", 2700, 3500, 90, 0, None, 0),
        ("8992001003", "Aqua Botol 600ml", "pcs", 2500, 3500, 60, 0, None, 0),
        ("8992001004", "Le Minerale 600ml", "pcs", 2400, 3500, 55, 0, None, 0),
        ("8992001005", "Teh Pucuk Harum 350ml", "pcs", 3000, 4000, 45, 0, None, 0),
        ("8992001006", "Kopi Kapal Api Special Mix", "sachet", 1200, 2000, 150, 0, None, 0),
        ("8993001001", "Gula Pasir Gulaku 1kg", "pcs", 15500, 18000, 30, 0, None, 0),
        ("8993001002", "Minyak Goreng Bimoli 1L", "pouch", 17000, 19500, 25, 0, None, 0),
        ("8993001003", "Minyak Goreng SunCo 2L", "pouch", 33500, 37500, 18, 0, None, 0),
        ("8993001004", "Beras Ramos 5kg", "sak", 68000, 75000, 12, 0, None, 0),
        ("8993001005", "Sabun Mandi Lifebuoy Cair 450ml", "pouch", 19000, 23000, 20, 0, None, 0),
        ("8993001006", "Shampoo Clear Menthol 160ml", "botol", 21000, 25000, 15, 0, None, 0),
    ]

    cur.executemany(
        """
        INSERT OR IGNORE INTO products
            (barcode, nama_barang, satuan, harga_beli, harga_jual, stok, is_ecer, parent_product_id, is_deleted)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        dummy_products,
    )

    cur.execute(
        "INSERT OR IGNORE INTO settings (key, value) VALUES ('font_size', 'Normal')"
    )

    conn.commit()
    conn.close()


def get_setting(key, default=""):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT value FROM settings WHERE key = ?", (key,))
    row = cur.fetchone()
    conn.close()
    return row[0] if row else default


def set_setting(key, value):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, str(value)),
    )
    conn.commit()
    conn.close()


def get_product_buy_price(product_id):
    """Mengambil harga beli (HPP satuan) produk berdasarkan ID."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COALESCE(harga_beli, 0) FROM products WHERE id = ?", (product_id,))
    row = cur.fetchone()
    conn.close()
    return int(row[0]) if row else 0


def search_products(keyword="", limit=15):
    """Mencari barang aktif untuk Kasir (POS), termasuk penanda is_ecer."""
    conn = get_connection()
    cur = conn.cursor()
    pola = f"%{keyword}%"
    cur.execute(
        """
        SELECT id, COALESCE(barcode, ''), nama_barang, harga_jual, stok, COALESCE(is_ecer, 0)
        FROM products
        WHERE COALESCE(is_deleted, 0) = 0
          AND (nama_barang LIKE ? OR COALESCE(barcode, '') LIKE ?)
        ORDER BY COALESCE(is_ecer, 0) ASC, nama_barang ASC
        LIMIT ?
        """,
        (pola, pola, limit),
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def get_distinct_units(only_ecer=None):
    conn = get_connection()
    cur = conn.cursor()
    if only_ecer is True:
        cur.execute(
            "SELECT DISTINCT satuan FROM products WHERE COALESCE(is_deleted, 0) = 0 AND COALESCE(is_ecer, 0) = 1 ORDER BY satuan ASC"
        )
    elif only_ecer is False:
        cur.execute(
            "SELECT DISTINCT satuan FROM products WHERE COALESCE(is_deleted, 0) = 0 AND COALESCE(is_ecer, 0) = 0 ORDER BY satuan ASC"
        )
    else:
        cur.execute(
            "SELECT DISTINCT satuan FROM products WHERE COALESCE(is_deleted, 0) = 0 ORDER BY satuan ASC"
        )
    units = [row[0] for row in cur.fetchall() if row[0]]
    conn.close()
    return units


def get_all_products(
    keyword="",
    satuan_filter="Semua",
    stok_filter="Semua",
    sort_by="ID Terlama",
    only_ecer=None,
):
    conn = get_connection()
    cur = conn.cursor()

    conditions = ["COALESCE(is_deleted, 0) = 0"]
    params = []

    if only_ecer is True:
        conditions.append("COALESCE(is_ecer, 0) = 1")
    elif only_ecer is False:
        conditions.append("COALESCE(is_ecer, 0) = 0")

    if keyword:
        pola = f"%{keyword}%"
        conditions.append("(nama_barang LIKE ? OR COALESCE(barcode, '') LIKE ?)")
        params.extend([pola, pola])

    if satuan_filter and satuan_filter != "Semua":
        conditions.append("satuan = ?")
        params.append(satuan_filter)

    if stok_filter == "Tersedia (>15)":
        conditions.append("stok > 15")
    elif stok_filter == "Menipis (1-15)":
        conditions.append("stok BETWEEN 1 AND 15")
    elif stok_filter == "Habis (0)":
        conditions.append("stok <= 0")

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    sort_map = {
        "ID Terlama": "id ASC",
        "ID Terbaru": "id DESC",
        "Nama A-Z": "nama_barang ASC",
        "Nama Z-A": "nama_barang DESC",
        "Stok Terbanyak": "stok DESC, nama_barang ASC",
        "Stok Paling Sedikit": "stok ASC, nama_barang ASC",
        "Harga Jual Tertinggi": "harga_jual DESC, nama_barang ASC",
        "Harga Jual Terendah": "harga_jual ASC, nama_barang ASC",
        "Harga Beli Tertinggi": "harga_beli DESC, nama_barang ASC",
        "Harga Beli Terendah": "harga_beli ASC, nama_barang ASC",
    }
    order_clause = sort_map.get(sort_by, "id ASC")

    cur.execute(
        f"""
        SELECT id, COALESCE(barcode, '-'), nama_barang, satuan, harga_beli, harga_jual, stok
        FROM products
        {where_clause}
        ORDER BY {order_clause}
        """,
        params,
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def get_products_for_dropdown(keyword="", only_regular=False):
    conn = get_connection()
    cur = conn.cursor()

    conditions = ["COALESCE(is_deleted, 0) = 0"]
    params = []

    if only_regular:
        conditions.append("COALESCE(is_ecer, 0) = 0")

    if keyword:
        pola = f"%{keyword}%"
        conditions.append("(nama_barang LIKE ? OR COALESCE(barcode, '') LIKE ?)")
        params.extend([pola, pola])

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    cur.execute(
        f"""
        SELECT id, nama_barang, harga_beli, stok
        FROM products
        {where_clause}
        ORDER BY id ASC
        """,
        params,
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def get_stock_logs(product_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT tanggal, tipe, qty_perubahan, COALESCE(keterangan, '-')
        FROM stock_logs
        WHERE product_id = ?
        ORDER BY id DESC
        """,
        (product_id,),
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def add_existing_stock(prod_id, jumlah, harga_beli_baru):
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "UPDATE products SET stok = stok + ?, harga_beli = ? WHERE id = ?",
            (jumlah, harga_beli_baru, prod_id),
        )
        cur.execute(
            "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) VALUES (?, ?, ?, ?)",
            (prod_id, "masuk", jumlah, f"Tambah stok, update harga beli Rp {harga_beli_baru:,}"),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def add_new_product(barcode, nama_barang, satuan, harga_beli, harga_jual, stok_awal):
    if not barcode:
        barcode = f"AUTO-{datetime.now().strftime('%y%m%d%H%M%S')}"

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            INSERT INTO products
                (barcode, nama_barang, satuan, harga_beli, harga_jual, stok, is_ecer, parent_product_id, is_deleted)
            VALUES (?, ?, ?, ?, ?, ?, 0, NULL, 0)
            """,
            (barcode, nama_barang, satuan, harga_beli, harga_jual, stok_awal),
        )
        prod_id = cur.lastrowid
        cur.execute(
            "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) VALUES (?, ?, ?, ?)",
            (prod_id, "baru", stok_awal, f"Produk baru ditambahkan (stok awal {stok_awal})"),
        )
        conn.commit()
        return barcode
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def delete_product(prod_id):
    """
    Menghapus barang dari daftar aktif (soft delete: is_deleted = 1)
    dengan syarat stok harus 0 agar riwayat transaksi lama tetap aman.
    """
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT nama_barang, stok, COALESCE(is_deleted, 0) FROM products WHERE id = ?",
            (prod_id,),
        )
        row = cur.fetchone()
        if not row:
            raise ValueError("Barang tidak ditemukan.")
        nama, stok, is_deleted = row
        if is_deleted == 1:
            raise ValueError(f"Barang '{nama}' sudah dihapus sebelumnya.")
        if stok != 0:
            raise ValueError(
                f"Barang '{nama}' tidak dapat dihapus karena stok masih {stok}.\n"
                f"Stok harus 0 terlebih dahulu."
            )

        cur.execute("UPDATE products SET is_deleted = 1 WHERE id = ?", (prod_id,))
        cur.execute(
            "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) VALUES (?, ?, ?, ?)",
            (prod_id, "hapus", 0, f"Barang '{nama}' dihapus dari daftar aktif"),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def update_product(prod_id, nama_barang, harga_beli, harga_jual):
    """
    Mengubah nama, harga beli, dan harga jual sebuah produk (biasa maupun
    ecer). Stok, satuan, dan barcode tidak berubah. Dipakai dialog Edit
    di daftar Stok dan Stok Ecer.
    """
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT nama_barang FROM products WHERE id = ? AND COALESCE(is_deleted, 0) = 0",
            (prod_id,),
        )
        row = cur.fetchone()
        if not row:
            raise ValueError("Barang tidak ditemukan.")
        cur.execute(
            "UPDATE products SET nama_barang = ?, harga_beli = ?, harga_jual = ? WHERE id = ?",
            (nama_barang, harga_beli, harga_jual, prod_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def process_ecer(parent_id, qty_pack, jumlah_hasil, harga_jual_ecer, nama_ecer=None, satuan_ecer="lembar"):
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT nama_barang, satuan, harga_beli, stok FROM products WHERE id = ?",
            (parent_id,),
        )
        row = cur.fetchone()
        if not row:
            raise ValueError("Barang induk tidak ditemukan.")
        nama_induk, satuan_induk, harga_beli_induk, stok_induk = row

        if qty_pack > stok_induk:
            raise ValueError(
                f"Stok '{nama_induk}' tidak cukup (tersedia {stok_induk}, diminta {qty_pack})."
            )

        nama_produk_ecer = (nama_ecer or nama_induk).strip()
        harga_beli_per_ecer = int(round((harga_beli_induk * qty_pack) / jumlah_hasil))

        cur.execute("UPDATE products SET stok = stok - ? WHERE id = ?", (qty_pack, parent_id))
        cur.execute(
            "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) VALUES (?, ?, ?, ?)",
            (
                parent_id,
                "ecer_keluar",
                -qty_pack,
                f"Diecer {qty_pack} {satuan_induk} -> {jumlah_hasil} {satuan_ecer}",
            ),
        )

        cur.execute(
            """
            SELECT id FROM products
            WHERE parent_product_id = ?
              AND COALESCE(is_ecer, 0) = 1
              AND COALESCE(is_deleted, 0) = 0
            LIMIT 1
            """,
            (parent_id,),
        )
        existing_ecer = cur.fetchone()

        if existing_ecer:
            ecer_id = existing_ecer[0]
            cur.execute(
                """
                UPDATE products
                SET stok = stok + ?,
                    harga_beli = ?,
                    harga_jual = ?,
                    satuan = ?,
                    nama_barang = ?
                WHERE id = ?
                """,
                (jumlah_hasil, harga_beli_per_ecer, harga_jual_ecer, satuan_ecer, nama_produk_ecer, ecer_id),
            )
        else:
            barcode_ecer = f"ECR-{parent_id}-{datetime.now().strftime('%H%M%S')}"
            cur.execute(
                """
                INSERT INTO products
                    (barcode, nama_barang, satuan, harga_beli, harga_jual, stok, is_ecer, parent_product_id, is_deleted)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?, 0)
                """,
                (
                    barcode_ecer,
                    nama_produk_ecer,
                    satuan_ecer,
                    harga_beli_per_ecer,
                    harga_jual_ecer,
                    jumlah_hasil,
                    parent_id,
                ),
            )
            ecer_id = cur.lastrowid

        cur.execute(
            "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) VALUES (?, ?, ?, ?)",
            (
                ecer_id,
                "ecer_masuk",
                jumlah_hasil,
                f"Hasil ecer dari {qty_pack} {satuan_induk} {nama_induk} (Harga Rp {harga_jual_ecer:,})",
            ),
        )

        conn.commit()
        return nama_produk_ecer
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def write_off_stock(prod_id, jumlah, keterangan):
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT nama_barang, stok FROM products WHERE id = ?", (prod_id,))
        row = cur.fetchone()
        if not row:
            raise ValueError("Barang tidak ditemukan.")
        nama, stok_saat_ini = row
        if jumlah > stok_saat_ini:
            raise ValueError(f"Jumlah WO ({jumlah}) melebihi stok '{nama}' saat ini ({stok_saat_ini}).")

        cur.execute("UPDATE products SET stok = stok - ? WHERE id = ?", (jumlah, prod_id))
        cur.execute(
            "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) VALUES (?, ?, ?, ?)",
            (prod_id, "write_off", -jumlah, keterangan or "Write-Off"),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def save_transaction(cart_items, total_belanja, bayar, customer_id=None):
    kembalian = bayar - total_belanja
    no_struk = f"INV-{datetime.now().strftime('%Y%m%d-%H%M%S')}"

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            INSERT INTO transactions
                (no_struk, total_belanja, bayar, kembalian, status, customer_id)
            VALUES (?, ?, ?, ?, 'SELESAI', ?)
            """,
            (no_struk, total_belanja, bayar, kembalian, customer_id),
        )
        trx_id = cur.lastrowid

        for item in cart_items:
            cur.execute(
                "INSERT INTO transaction_items (transaction_id, product_id, harga_satuan, qty, subtotal) VALUES (?, ?, ?, ?, ?)",
                (trx_id, item["id"], item["harga"], item["qty"], item["subtotal"]),
            )
            cur.execute(
                "UPDATE products SET stok = stok - ? WHERE id = ?",
                (item["qty"], item["id"]),
            )
            cur.execute(
                "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) VALUES (?, ?, ?, ?)",
                (item["id"], "penjualan", -item["qty"], f"Penjualan {no_struk}"),
            )

        cur.execute(
            "INSERT INTO cash_flow (tipe, kategori, keterangan, nominal) VALUES (?, ?, ?, ?)",
            ("masuk", "Penjualan", f"Transaksi {no_struk}", total_belanja),
        )

        conn.commit()
        return no_struk, kembalian
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_transactions(status_filter="Semua", keyword="", sort_by="Terbaru"):
    conn = get_connection()
    cur = conn.cursor()

    conditions = []
    params = []

    if status_filter in ("SELESAI", "DIBATALKAN"):
        conditions.append("COALESCE(status, 'SELESAI') = ?")
        params.append(status_filter)

    if keyword:
        pola = f"%{keyword}%"
        conditions.append(
            "(no_struk LIKE ? OR tanggal LIKE ? OR COALESCE(keterangan_batal, '') LIKE ?)"
        )
        params.extend([pola, pola, pola])

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    sort_map = {
        "Terbaru": "id DESC",
        "Terlama": "id ASC",
        "Nominal Terbesar": "total_belanja DESC",
        "Nominal Terkecil": "total_belanja ASC",
    }
    order_clause = sort_map.get(sort_by, "id DESC")

    cur.execute(
        f"""
        SELECT
            id,
            no_struk,
            tanggal,
            total_belanja,
            bayar,
            kembalian,
            COALESCE(status, 'SELESAI'),
            COALESCE(keterangan_batal, '-')
        FROM transactions
        {where_clause}
        ORDER BY {order_clause}
        """,
        params,
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def get_transaction_items(trx_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT p.nama_barang, ti.harga_satuan, ti.qty, ti.subtotal
        FROM transaction_items ti
        JOIN products p ON p.id = ti.product_id
        WHERE ti.transaction_id = ?
        ORDER BY ti.id ASC
        """,
        (trx_id,),
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def cancel_transaction(trx_id, keterangan):
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT no_struk, total_belanja, COALESCE(status, 'SELESAI') FROM transactions WHERE id = ?",
            (trx_id,),
        )
        row = cur.fetchone()
        if not row:
            raise ValueError("Transaksi tidak ditemukan.")
        no_struk, total_belanja, status = row
        if status == "DIBATALKAN":
            raise ValueError(f"Transaksi {no_struk} sudah pernah dibatalkan.")

        waktu_batal = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute(
            """
            UPDATE transactions
            SET status = 'DIBATALKAN',
                keterangan_batal = ?,
                tanggal_batal = ?
            WHERE id = ?
            """,
            (keterangan, waktu_batal, trx_id),
        )

        cur.execute(
            "SELECT product_id, qty FROM transaction_items WHERE transaction_id = ?",
            (trx_id,),
        )
        items = cur.fetchall()
        for prod_id, qty in items:
            cur.execute("UPDATE products SET stok = stok + ? WHERE id = ?", (qty, prod_id))
            cur.execute(
                "INSERT INTO stock_logs (product_id, tipe, qty_perubahan, keterangan) VALUES (?, ?, ?, ?)",
                (prod_id, "batal_jual", qty, f"Batal {no_struk}: {keterangan}"),
            )

        cur.execute(
            "INSERT INTO cash_flow (tipe, kategori, keterangan, nominal) VALUES (?, ?, ?, ?)",
            ("keluar", "Batal Penjualan", f"Batal {no_struk}: {keterangan}", total_belanja),
        )

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def add_cash_flow(tipe, kategori, keterangan, nominal):
    """Mencatat arus kas manual ('masuk' atau 'keluar')."""
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO cash_flow (tipe, kategori, keterangan, nominal) VALUES (?, ?, ?, ?)",
            (tipe, kategori, keterangan, nominal),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_cash_summary_and_logs(tipe_filter="Semua", keyword="", sort_by="Terbaru"):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("SELECT COALESCE(SUM(nominal), 0) FROM cash_flow WHERE tipe = 'masuk'")
    total_masuk = cur.fetchone()[0]

    cur.execute("SELECT COALESCE(SUM(nominal), 0) FROM cash_flow WHERE tipe = 'keluar'")
    total_keluar = cur.fetchone()[0]

    saldo = total_masuk - total_keluar

    conditions = []
    params = []

    if tipe_filter in ("masuk", "keluar"):
        conditions.append("tipe = ?")
        params.append(tipe_filter)

    if keyword:
        pola = f"%{keyword}%"
        conditions.append("(kategori LIKE ? OR keterangan LIKE ? OR tanggal LIKE ?)")
        params.extend([pola, pola, pola])

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    sort_map = {
        "Terbaru": "id DESC",
        "Terlama": "id ASC",
        "Nominal Terbesar": "nominal DESC",
        "Nominal Terkecil": "nominal ASC",
        "Kategori A-Z": "kategori ASC, id DESC",
        "Kategori Z-A": "kategori DESC, id DESC",
        "Tipe (Masuk dulu)": "tipe ASC, id DESC",
        "Tipe (Keluar dulu)": "tipe DESC, id DESC",
    }
    order_clause = sort_map.get(sort_by, "id DESC")

    cur.execute(
        f"""
        SELECT id, tanggal, tipe, kategori, keterangan, nominal
        FROM cash_flow
        {where_clause}
        ORDER BY {order_clause}
        """,
        params,
    )
    logs = cur.fetchall()
    conn.close()
    return total_masuk, total_keluar, saldo, logs


def get_sales_report(start_date, end_date):
    """
    Mengambil ringkasan & detail barang laku untuk transaksi berstatus 'SELESAI'
    pada rentang tanggal YYYY-MM-DD (inklusif).
    """
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        SELECT
            COUNT(*),
            COALESCE(SUM(total_belanja), 0)
        FROM transactions
        WHERE COALESCE(status, 'SELESAI') = 'SELESAI'
          AND date(tanggal) BETWEEN date(?) AND date(?)
        """,
        (start_date, end_date),
    )
    jumlah_transaksi, total_penjualan = cur.fetchone()

    cur.execute(
        """
        SELECT
            p.id,
            CASE
                WHEN COALESCE(p.is_ecer, 0) = 1 THEN '[ECER] ' || p.nama_barang
                ELSE p.nama_barang
            END AS nama_tampil,
            p.satuan,
            ti.harga_satuan,
            SUM(ti.qty) AS total_qty,
            SUM(ti.subtotal) AS total_subtotal
        FROM transaction_items ti
        JOIN transactions t ON t.id = ti.transaction_id
        JOIN products p ON p.id = ti.product_id
        WHERE COALESCE(t.status, 'SELESAI') = 'SELESAI'
          AND date(t.tanggal) BETWEEN date(?) AND date(?)
        GROUP BY p.id, p.nama_barang, p.satuan, p.is_ecer, ti.harga_satuan
        ORDER BY total_qty DESC, nama_tampil ASC
        """,
        (start_date, end_date),
    )
    items = cur.fetchall()
    conn.close()

    total_qty = sum(row[4] for row in items)
    return jumlah_transaksi, total_qty, total_penjualan, items


def get_operational_expense(start_date, end_date):
    """Total pengeluaran kas kategori 'Operasional' pada rentang tanggal (inklusif)."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT COALESCE(SUM(ABS(nominal)), 0)
        FROM cash_flow
        WHERE tipe = 'keluar'
          AND LOWER(TRIM(kategori)) = 'operasional'
          AND date(tanggal) BETWEEN date(?) AND date(?)
        """,
        (start_date, end_date),
    )
    val = cur.fetchone()[0]
    conn.close()
    return int(val or 0)


def get_write_off_value(start_date, end_date):
    """Total nilai barang rusak / write-off (qty * harga_beli) pada rentang tanggal."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT COALESCE(SUM(ABS(sl.qty_perubahan) * COALESCE(p.harga_beli, 0)), 0)
        FROM stock_logs sl
        JOIN products p ON p.id = sl.product_id
        WHERE sl.tipe = 'write_off'
          AND date(sl.tanggal) BETWEEN date(?) AND date(?)
        """,
        (start_date, end_date),
    )
    val = cur.fetchone()[0]
    conn.close()
    return int(val or 0)


def get_customers(keyword=""):
    conn = get_connection()
    cur = conn.cursor()
    if keyword:
        pola = f"%{keyword}%"
        cur.execute(
            """
            SELECT id, nama, COALESCE(no_wa, '')
            FROM customers
            WHERE COALESCE(is_deleted, 0) = 0
              AND (nama LIKE ? OR COALESCE(no_wa, '') LIKE ?)
            ORDER BY nama ASC
            """,
            (pola, pola),
        )
    else:
        cur.execute(
            """
            SELECT id, nama, COALESCE(no_wa, '')
            FROM customers
            WHERE COALESCE(is_deleted, 0) = 0
            ORDER BY nama ASC
            """
        )
    rows = cur.fetchall()
    conn.close()
    return rows


def get_customers_with_sales(keyword="", start_date=None, end_date=None):
    """
    Mengembalikan daftar pelanggan aktif beserta:
    (id, nama, no_wa, total_all_time, trx_all_time, total_range, trx_range)
    """
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("PRAGMA table_info(transactions)")
    trx_cols = {row[1] for row in cur.fetchall()}
    has_customer_id = "customer_id" in trx_cols

    where_cust = ["COALESCE(c.is_deleted, 0) = 0"]
    params_cust = []
    if keyword:
        pola = f"%{keyword}%"
        where_cust.append("(c.nama LIKE ? OR COALESCE(c.no_wa, '') LIKE ?)")
        params_cust.extend([pola, pola])

    cur.execute(
        f"""
        SELECT c.id, c.nama, COALESCE(c.no_wa, '')
        FROM customers c
        WHERE {' AND '.join(where_cust)}
        ORDER BY c.nama ASC
        """,
        params_cust,
    )
    customers = cur.fetchall()
    if not customers:
        conn.close()
        return []

    all_stats = {}
    range_stats = {}

    if has_customer_id:
        cur.execute(
            """
            SELECT
                customer_id,
                COUNT(*),
                COALESCE(SUM(total_belanja), 0)
            FROM transactions
            WHERE customer_id IS NOT NULL
              AND COALESCE(status, 'SELESAI') = 'SELESAI'
            GROUP BY customer_id
            """
        )
        for cid, cnt, total in cur.fetchall():
            all_stats[cid] = (int(total or 0), int(cnt or 0))

        if start_date and end_date:
            cur.execute(
                """
                SELECT
                    customer_id,
                    COUNT(*),
                    COALESCE(SUM(total_belanja), 0)
                FROM transactions
                WHERE customer_id IS NOT NULL
                  AND COALESCE(status, 'SELESAI') = 'SELESAI'
                  AND date(tanggal) BETWEEN date(?) AND date(?)
                GROUP BY customer_id
                """,
                (start_date, end_date),
            )
            for cid, cnt, total in cur.fetchall():
                range_stats[cid] = (int(total or 0), int(cnt or 0))

    conn.close()

    result = []
    for cid, nama, no_wa in customers:
        all_total, all_cnt = all_stats.get(cid, (0, 0))
        rng_total, rng_cnt = range_stats.get(cid, (0, 0))
        result.append((cid, nama, no_wa, all_total, all_cnt, rng_total, rng_cnt))
    return result


def add_customer(nama, no_wa=""):
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO customers (nama, no_wa, is_deleted) VALUES (?, ?, 0)",
            (nama.strip(), (no_wa or "").strip()),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def update_customer(cust_id, nama, no_wa=""):
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "UPDATE customers SET nama = ?, no_wa = ? WHERE id = ?",
            (nama.strip(), (no_wa or "").strip(), cust_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def delete_customer(cust_id):
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("UPDATE customers SET is_deleted = 1 WHERE id = ?", (cust_id,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def export_database(dest_path):
    """Menyalin file database saat ini ke path tujuan sebagai backup."""
    shutil.copy2(DB_NAME, dest_path)


def import_database(src_path):
    """Mengganti file database saat ini dengan file backup .db yang dipilih."""
    test_conn = sqlite3.connect(src_path)
    try:
        cur = test_conn.cursor()
        cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='products'"
        )
        if not cur.fetchone():
            raise ValueError(
                "File yang dipilih bukan database BukuTuku yang valid."
            )
    finally:
        test_conn.close()

    shutil.copy2(src_path, DB_NAME)
    init_db()


def clear_database():
    """
    Mengosongkan seluruh data produk, stok, transaksi, arus kas, dan pelanggan.
    Pengaturan toko, printer, dan ukuran font di tabel 'settings' tetap dipertahankan.
    """
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM transaction_items")
        cur.execute("DELETE FROM transactions")
        cur.execute("DELETE FROM stock_logs")
        cur.execute("DELETE FROM cash_flow")
        cur.execute("DELETE FROM customers")
        cur.execute("DELETE FROM products")
        cur.execute(
            "DELETE FROM sqlite_sequence WHERE name IN ('products', 'transactions',"
            " 'transaction_items', 'stock_logs', 'cash_flow', 'customers')"
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_stock_movement_report(start_date, end_date, only_ecer=False):
    """
    Mengambil daftar barang aktif beserta ringkasan pergerakan stok (+ / -)
    pada rentang tanggal YYYY-MM-DD (inklusif) dari tabel stock_logs.
    """
    conn = get_connection()
    cur = conn.cursor()

    ecer_flag = 1 if only_ecer else 0
    cur.execute(
        """
        SELECT
            p.id,
            COALESCE(p.barcode, '-'),
            p.nama_barang,
            p.satuan,
            p.harga_beli,
            p.harga_jual,
            p.stok,
            COALESCE(SUM(CASE WHEN sl.qty_perubahan > 0 THEN sl.qty_perubahan ELSE 0 END), 0) AS total_masuk,
            COALESCE(SUM(CASE WHEN sl.qty_perubahan < 0 THEN sl.qty_perubahan ELSE 0 END), 0) AS total_keluar
        FROM products p
        LEFT JOIN stock_logs sl
            ON sl.product_id = p.id
           AND date(sl.tanggal) BETWEEN date(?) AND date(?)
        WHERE COALESCE(p.is_deleted, 0) = 0
          AND COALESCE(p.is_ecer, 0) = ?
        GROUP BY p.id, p.barcode, p.nama_barang, p.satuan, p.harga_beli, p.harga_jual, p.stok
        ORDER BY p.nama_barang ASC
        """,
        (start_date, end_date, ecer_flag),
    )
    rows = cur.fetchall()
    conn.close()
    return rows