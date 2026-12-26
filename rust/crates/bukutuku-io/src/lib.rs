//! `bukutuku-io` — lapisan I/O BukuTuku (Tahap 2 migrasi Rust).
//!
//! Mencakup:
//! - Ekspor Excel (`.xlsx`) dan PDF (`.pdf`) A4 landscape untuk 5 laporan utama:
//!   Penjualan & Laba, Stok Reguler, Stok Ecer, Arus Kas, dan Riwayat Transaksi.
//! - Klien cetak thermal jaringan TCP/Wi-Fi (`IP:Port`, default `9100`).
//! - Cek pembaruan rilis otomatis mingguan ke GitHub Releases API.

pub mod error;
pub mod excel;
pub mod pdf;
pub mod printer;
pub mod updater;

pub use error::{IoError, Result};
