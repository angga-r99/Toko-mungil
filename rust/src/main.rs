//! BukuTuku versi Rust (Slint) — cakupan minimal: Kasir + Stok + SQLite.
//!
//! Logika bisnis disalin dari `database.py` versi Flet supaya file database
//! yang sama (`toserba.db`) bisa dibuka kedua versi aplikasi.

mod db;
mod models;

use db::{CartItemInput, ProductRow};
use models::{format_rupiah, parse_rupiah, CartItem};
use rusqlite::Connection;
use slint::{ModelRc, SharedString, VecModel};
use std::cell::RefCell;
use std::rc::Rc;

slint::include_modules!();

struct AppState {
    conn: RefCell<Connection>,
    cart: RefCell<Vec<CartItem>>,
    products: RefCell<Vec<ProductRow>>,
    search_keyword: RefCell<String>,
}

fn to_slint_product(p: &ProductRow) -> Product {
    Product {
        id: p.id as i32,
        barcode: p.barcode.clone().into(),
        nama: p.nama_barang.clone().into(),
        satuan: p.satuan.clone().into(),
        harga_beli: p.harga_beli as i32,
        harga_jual: p.harga_jual as i32,
        harga_jual_text: format_rupiah(p.harga_jual).into(),
        stok: p.stok as i32,
        stok_text: p.stok.to_string().into(),
    }
}

fn to_slint_cart_item(item: &CartItem) -> CartItemView {
    CartItemView {
        product_id: item.product_id as i32,
        nama: item.nama.clone().into(),
        harga: item.harga as i32,
        harga_text: format_rupiah(item.harga).into(),
        qty: item.qty as i32,
        qty_text: item.qty.to_string().into(),
        subtotal: item.subtotal() as i32,
        subtotal_text: format_rupiah(item.subtotal()).into(),
    }
}

/// Muat ulang daftar barang ke UI.
/// Tampilan Kasir: hasil pencarian (maks. 15). Tampilan Stok: semua barang.
fn refresh_products(window: &MainWindow, state: &AppState) {
    let conn = state.conn.borrow();
    let result = if window.get_view() == 1 {
        db::get_all_products(&conn, &state.search_keyword.borrow())
    } else {
        db::search_products(&conn, &state.search_keyword.borrow(), 15)
    };
    match result {
        Ok(rows) => {
            let model: VecModel<Product> = rows.iter().map(to_slint_product).collect();
            *state.products.borrow_mut() = rows;
            window.set_products(ModelRc::new(model));
        }
        Err(e) => window.set_message(format!("Gagal memuat barang: {e}").into()),
    }
}

fn refresh_cart(window: &MainWindow, state: &AppState) {
    let cart = state.cart.borrow();
    let total: i64 = cart.iter().map(|i| i.subtotal()).sum();
    let model: VecModel<CartItemView> = cart.iter().map(to_slint_cart_item).collect();
    window.set_cart(ModelRc::new(model));
    window.set_total_text(format!("Rp {}", format_rupiah(total)).into());
}

fn run(conn: Connection) {
    let state = Rc::new(AppState {
        conn: RefCell::new(conn),
        cart: RefCell::new(Vec::new()),
        products: RefCell::new(Vec::new()),
        search_keyword: RefCell::new(String::new()),
    });
    let window = MainWindow::new().unwrap();
    refresh_products(&window, &state);
    refresh_cart(&window, &state);

    // Cari barang (Kasir).
    {
        let weak = window.as_weak();
        let state = state.clone();
        window.on_search(move |keyword: SharedString| {
            let window = weak.unwrap();
            *state.search_keyword.borrow_mut() = keyword.to_string();
            refresh_products(&window, &state);
        });
    }

    // Tambah barang ke keranjang (ketuk baris barang).
    {
        let weak = window.as_weak();
        let state = state.clone();
        window.on_add_to_cart(move |product_id: i32| {
            let window = weak.unwrap();
            let found = {
                let products = state.products.borrow();
                products.iter().find(|p| p.id == product_id as i64).cloned()
            };
            let Some(p) = found else {
                return;
            };
            let mut cart = state.cart.borrow_mut();
            let in_cart: i64 = cart
                .iter()
                .filter(|i| i.product_id == product_id as i64)
                .map(|i| i.qty)
                .sum();
            if in_cart + 1 > p.stok {
                window.set_message("Stok tidak cukup.".into());
                return;
            }
            if let Some(item) = cart.iter_mut().find(|i| i.product_id == product_id as i64) {
                item.qty += 1;
            } else {
                cart.push(CartItem {
                    product_id: p.id,
                    nama: p.nama_barang.clone(),
                    harga: p.harga_jual,
                    qty: 1,
                });
            }
            drop(cart);
            window.set_message("".into());
            refresh_cart(&window, &state);
        });
    }

    // Ubah jumlah item di keranjang (+1 / -1).
    {
        let weak = window.as_weak();
        let state = state.clone();
        window.on_change_qty(move |product_id: i32, delta: i32| {
            let window = weak.unwrap();
            let mut cart = state.cart.borrow_mut();
            if let Some(pos) = cart.iter().position(|i| i.product_id == product_id as i64) {
                if delta > 0 {
                    let products = state.products.borrow();
                    let stok = products
                        .iter()
                        .find(|p| p.id == product_id as i64)
                        .map(|p| p.stok)
                        .unwrap_or(0);
                    if cart[pos].qty + 1 > stok {
                        window.set_message("Stok tidak cukup.".into());
                        return;
                    }
                }
                cart[pos].qty += delta as i64;
                if cart[pos].qty <= 0 {
                    cart.remove(pos);
                }
            }
            drop(cart);
            refresh_cart(&window, &state);
        });
    }

    // Simpan transaksi (potong stok, catat struk).
    {
        let weak = window.as_weak();
        let state = state.clone();
        window.on_checkout(move |bayar_text: SharedString| {
            let window = weak.unwrap();
            let bayar = parse_rupiah(&bayar_text);
            let items: Vec<CartItemInput> = state
                .cart
                .borrow()
                .iter()
                .map(|i| CartItemInput {
                    id: i.product_id,
                    harga: i.harga,
                    qty: i.qty,
                    subtotal: i.subtotal(),
                })
                .collect();
            let total: i64 = items.iter().map(|i| i.subtotal).sum();
            if items.is_empty() {
                window.set_message("Keranjang masih kosong.".into());
                return;
            }
            if bayar < total {
                window.set_message("Uang bayar kurang dari total.".into());
                return;
            }
            let mut conn = state.conn.borrow_mut();
            match db::save_transaction(&mut conn, &items, total, bayar) {
                Ok((no_struk, kembalian)) => {
                    state.cart.borrow_mut().clear();
                    window.set_bayar_text("".into());
                    window.set_kembalian_text(
                        format!("Kembali: Rp {}", format_rupiah(kembalian)).into(),
                    );
                    window.set_message(format!("Tersimpan: {no_struk}").into());
                    drop(conn);
                    refresh_products(&window, &state);
                    refresh_cart(&window, &state);
                }
                Err(e) => window.set_message(format!("Gagal menyimpan: {e}").into()),
            }
        });
    }

    // Muat ulang daftar (ganti tampilan Kasir/Stok).
    {
        let weak = window.as_weak();
        let state = state.clone();
        window.on_refresh_products(move || {
            let window = weak.unwrap();
            refresh_products(&window, &state);
        });
    }

    // Tambah barang baru (Stok).
    {
        let weak = window.as_weak();
        let state = state.clone();
        window.on_add_product(
            move |nama: SharedString,
                  satuan: SharedString,
                  harga_beli_text: SharedString,
                  harga_jual_text: SharedString,
                  stok_awal_text: SharedString| {
                let window = weak.unwrap();
                let nama = nama.trim().to_string();
                if nama.is_empty() {
                    window.set_message("Nama barang wajib diisi.".into());
                    return;
                }
                let satuan = {
                    let s = satuan.trim().to_string();
                    if s.is_empty() {
                        "pcs".to_string()
                    } else {
                        s
                    }
                };
                let harga_beli = parse_rupiah(&harga_beli_text);
                let harga_jual = parse_rupiah(&harga_jual_text);
                let stok_awal = parse_rupiah(&stok_awal_text);
                if harga_jual <= 0 {
                    window.set_message("Harga jual harus lebih dari 0.".into());
                    return;
                }
                let mut conn = state.conn.borrow_mut();
                match db::add_new_product(
                    &mut conn, "", &nama, &satuan, harga_beli, harga_jual, stok_awal,
                ) {
                    Ok(barcode) => {
                        window.set_stok_nama("".into());
                        window.set_stok_harga_beli("".into());
                        window.set_stok_harga_jual("".into());
                        window.set_stok_awal("".into());
                        window.set_message(format!("Barang ditambahkan (barcode {barcode}).").into());
                        drop(conn);
                        refresh_products(&window, &state);
                    }
                    Err(e) => window.set_message(format!("Gagal menambah barang: {e}").into()),
                }
            },
        );
    }

    // Tambah stok barang terpilih (Stok).
    {
        let weak = window.as_weak();
        let state = state.clone();
        window.on_add_stock(
            move |product_id: i32, jumlah_text: SharedString, harga_beli_text: SharedString| {
                let window = weak.unwrap();
                if product_id < 0 {
                    window.set_message("Pilih dulu barangnya (ketuk baris barang).".into());
                    return;
                }
                let jumlah = parse_rupiah(&jumlah_text);
                let harga_beli_baru = parse_rupiah(&harga_beli_text);
                if jumlah <= 0 {
                    window.set_message("Jumlah harus lebih dari 0.".into());
                    return;
                }
                let mut conn = state.conn.borrow_mut();
                match db::add_existing_stock(&mut conn, product_id as i64, jumlah, harga_beli_baru) {
                    Ok(()) => {
                        window.set_stok_tambah_jumlah("".into());
                        window.set_stok_tambah_harga_beli("".into());
                        window.set_message("Stok ditambahkan.".into());
                        drop(conn);
                        refresh_products(&window, &state);
                    }
                    Err(e) => window.set_message(format!("Gagal menambah stok: {e}").into()),
                }
            },
        );
    }

    window.run().unwrap();
}

/// Titik masuk desktop. Di Android, yang dipakai adalah `android_main`
/// di bawah; `main` tidak dikompilasi untuk target Android supaya build
/// cdylib tidak membawa dua titik masuk.
#[cfg(not(target_os = "android"))]
fn main() {
    let conn = db::open_and_init(&db::default_db_path()).expect("gagal membuka database");
    run(conn);
}

/// Titik masuk Android (Slint). Database dibuka di folder data internal
/// aplikasi — lokasi yang sama dipakai aplikasi Flet (`toserba.db`).
#[cfg(target_os = "android")]
#[no_mangle]
fn android_main(app: slint::android::AndroidApp) {
    slint::android::init(app.clone()).unwrap();
    let path = app
        .internal_data_path()
        .map(|p| p.join(db::DB_NAME))
        .unwrap_or_else(db::default_db_path);
    let conn = db::open_and_init(&path).expect("gagal membuka database");
    run(conn);
}
