# Migrasi Bertahap BukuTuku (Python -> Rust)

Folder ini berisi migrasi bertahap aplikasi **BukuTuku** dari Python/Flet ke Rust,
tanpa mengganggu aplikasi Python yang sudah berjalan di root repository.

## Kenapa Bertahap (`bukutuku-core` dulu)?

Pada percobaan sebelumnya (dihapus di commit `4be0195`), migrasi langsung menuju
UI Android + Skia/`cargo-apk2` menyebabkan build dan crash sulit diisolasi.
Dengan memisahkan logika inti ke crate Rust murni (`bukutuku-core`) terlebih dahulu:

1. Semua query SQLite (`toserba.db`), aturan bisnis, dan format nota bisa diverifikasi
   secara cepat dengan `cargo test` di desktop.
2. Layer UI & Android bisa dipilih dan dipasang belakangan (mis. **Tauri 2**, **Slint
   software/femtovg**, atau **egui**) tanpa menulis ulang database dan logika bisnis.
3. Kompatibilitas data toko (`toserba.db`) dan bundle ID (`com.flet.toko_mungil`) tetap
   terjaga 100%.

## Peta Tahapan

- [x] **Tahap 1 — `bukutuku-core` (Selesai)**
  - `db.rs`: Skema SQLite persis seperti `database.py`, migrasi kolom aman untuk DB lama,
    produk & stok, ecer, write-off, transaksi & pembatalan, arus kas, pelanggan, laporan
    penjualan & pergerakan stok, pengaturan, export/import/reset database.
  - `format.rs`: Format ribuan/rupiah, `parse_nominal`, normalisasi WA, tautan `wa.me`,
    `compare_versions`, perataan teks nota (`center_text`).
  - `receipt.rs`: Penyusunan nota thermal (58mm/80mm), payload biner ESC/POS, test print,
    dan pesan WhatsApp.
  - `report.rs`: Perhitungan laporan laba-rugi (omzet, HPP, laba kotor, biaya operasional,
    write-off, laba bersih, margin kotor/bersih).
  - `tests/parity.rs`: Pengujian integrasi untuk seluruh alur utama & migrasi DB lama.
- [x] **Tahap 2 — `bukutuku-io` (Selesai)**
  - `excel.rs`: Ekspor `.xlsx` (`rust_xlsxwriter`, header `#1F538D`, lebar kolom otomatis) untuk 5 laporan: Penjualan & Laba, Stok Reguler, Stok Ecer, Arus Kas, dan Riwayat Transaksi.
  - `pdf.rs`: Generator PDF 1.4 A4 landscape murni Rust (tanpa dependensi C/font eksternal) dengan pagination otomatis & header tabel berulang untuk kelima laporan yang sama.
  - `printer.rs`: Klien cetak thermal raw ESC/POS via TCP/Wi-Fi (`IP:Port`, default `9100`, timeout 3 detik) + test print.
  - `updater.rs`: Cek pembaruan GitHub Releases API (`ureq` + `rustls`, tanpa OpenSSL) dengan throttle otomatis 7 hari berbasis tabel `settings`.
  - `tests/io_tests.rs`: Pengujian 5 file `.xlsx`, 5 file `.pdf`, pagination multi-halaman, loopback mock thermal printer TCP, dan parser/jadwal updater.
- [ ] **Tahap 3 — Pilihan & Prototipe UI**
  - Menghubungkan `bukutuku-core` ke framework UI pilihan (rekomendasi: **Tauri 2** untuk
    build Android paling mulus, atau **Slint** dengan renderer `software`/`femtovg`).
  - Urutan layar: Kasir -> Stok & Ecer -> Riwayat -> Kas -> Laporan -> Pelanggan -> Pengaturan.
- [ ] **Tahap 4 — Integrasi Android & Rilis**
  - Bridge Bluetooth SPP/RFCOMM (Android JNI / plugin Tauri) & izin `MANAGE_EXTERNAL_STORAGE`.
  - GitHub Actions CI + signing keystore yang sama (`com.flet.toko_mungil`) agar update
    langsung menimpa APK Flet tanpa kehilangan `toserba.db`.

## Pengujian via GitHub Actions (tanpa build lokal)

Workflow `.github/workflows/rust-core-ci.yml` otomatis berjalan di `ubuntu-latest`
saat ada push/PR ke `rust/**` atau `database.py`:

- `cargo fmt --all -- --check` (informasional)
- `cargo clippy --workspace --all-targets -- -D warnings`
- `cargo test --workspace --verbose`
- Uji silang membuka dan menyimpan transaksi dari Rust pada file SQLite yang dibuat oleh `database.py`

Atau secara lokal (bila Rust terpasang):

```sh
cd rust
cargo test
```
