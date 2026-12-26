# BukuTuku — versi Rust (Slint)

Penulisan ulang BukuTuku dalam Rust + Slint, di repo yang sama dengan versi
Flet. Cakupan versi pertama (v0.1.0): **Kasir + Stok + SQLite**. Riwayat,
laporan, kas, pelanggan, cetak Bluetooth, dan cek pembaruan menyusul.

## Kenapa Rust

APK Flet v0.1.2 berukuran 156,6 MB (Flutter engine + runtime Python).
Perkiraan APK Rust: ~8–12 MB — jauh di bawah 100 MB, sehingga mudah diunggah
sekaligus ke GitHub Releases.

## Kompatibilitas dengan versi Flet

- **Bundle ID sama**: `com.flet.toko-mungil` (lihat `Cargo.toml`). APK Rust
  menimpa aplikasi Flet yang sudah terpasang — jangan diubah.
- **Database sama**: `toserba.db`, skema disalin persis dari `database.py`
  (lihat `src/db.rs`). Data toko tidak hilang saat pindah versi.
- **Logika sama**: `no_struk` (`INV-YYYYMMDD-HHMMSS`), potong stok +
  `stock_logs` + `cash_flow` saat transaksi, barcode otomatis
  (`AUTO-yymmddHHMMSS`), tambah stok sekaligus update harga beli.

## Struktur

- `Cargo.toml` — dependensi (`slint`, `rusqlite` bundled, `chrono`).
- `build.rs` — mengompilasi `ui/app.slint`.
- `src/main.rs` — titik masuk desktop + Android, penghubung UI dan database.
- `src/db.rs` — skema + query SQLite (cerminan `database.py`).
- `src/models.rs` — tipe keranjang + format rupiah.
- `ui/app.slint` — tampilan Kasir dan Stok.

## Menjalankan di desktop (pengembangan)

```sh
cargo run
```

Database dibuat sebagai `./toserba.db` di folder kerja. Untuk mencoba dengan
data toko yang sebenarnya, salin file `toserba.db` dari HP ke folder ini
sebelum menjalankan (jangan commit file `.db`).

## Membangun APK Android

Build Android jalan di GitHub Actions (`.github/workflows/build-rust-apk.yml`,
otomatis saat ada perubahan di `rust/`). APK rilis yang dihasilkan belum
ditandatangani — penandatanganan dengan keystore yang sama seperti versi Flet
adalah langkah berikutnya sebelum dirilis ke pengguna.

## Yang belum ada (menyusul)

- Riwayat transaksi + filter tanggal, laporan, kas, pelanggan.
- Cetak struk Bluetooth (butuh JNI ke API Bluetooth Android).
- Cek pembaruan (HTTPS ke GitHub Releases API via `reqwest`, sama seperti
  mekanisme versi Flet — memeriksa rilis repo ini).
- Verifikasi build Android pertama di CI (`android_main` belum teruji di
  perangkat; lokasi database Android memakai `internal_data_path()`).
