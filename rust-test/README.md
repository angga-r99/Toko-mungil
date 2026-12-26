# Aplikasi tes minimal BukuTuku (Rust/Slint)

Aplikasi ini hanya menampilkan jendela bertuliskan "Hello BukuTuku" — tanpa
database, tanpa fitur kasir/stok. Tujuannya: memastikan aplikasi Slint bisa
dibuka di HP sebelum fitur ditambahkan satu per satu.

- Paket Android: `com.flet.toko_mungil_test` (berbeda dari aplikasi utama,
  jadi bisa terpasang berdampingan tanpa menimpa aplikasi Flet/Rust).
- Ikon: logo BukuTuku (`assets/icon.png` di root repo).
- Build: workflow `.github/workflows/build-test-apk.yml` (hanya jalan saat
  ada perubahan di `rust-test/` atau di workflow itu sendiri).
- APK hasil build: artifact `bukutuku-test-apk` di halaman Actions.

Dibuat 26 Des 2026 karena APK Rust utama crash saat dibuka
("BukuTuku keeps stopping") — aplikasi tes ini memastikan fondasinya
(framework + toolchain Android) beres sebelum fitur ditambahkan.
