/// Aplikasi tes minimal BukuTuku (Slint) — hanya jendela dengan tulisan.
///
/// Tujuan: memastikan aplikasi Slint bisa dibuka di HP sebelum fitur
/// ditambahkan satu per satu (database, lalu view Kasir, lalu view Stok).
/// Tanpa database, tanpa dependensi lain selain Slint.

slint::include_modules!();

#[allow(dead_code)] // di target lib (Android/cdylib) main tidak dipanggil
fn main() {
    MainWindow::new().unwrap().run().unwrap();
}

/// Titik masuk Android (Slint) — sama seperti contoh resmi Slint.
#[cfg(target_os = "android")]
#[no_mangle]
fn android_main(app: slint::android::AndroidApp) {
    slint::android::init(app).unwrap();
    MainWindow::new().unwrap().run().unwrap();
}
