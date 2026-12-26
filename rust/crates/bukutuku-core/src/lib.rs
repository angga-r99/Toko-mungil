//! `bukutuku-core` — lapisan database SQLite, model domain, dan logika bisnis BukuTuku.
//!
//! Ini adalah Tahap 1 migrasi bertahap dari Python (`database.py` & `utils.py`) ke Rust.
//! Skema SQLite (`toserba.db`) dan aturan bisnis dijaga 100% kompatibel dengan versi Python/Flet.

pub mod db;
pub mod error;
pub mod format;
pub mod models;
pub mod receipt;
pub mod report;

/// Satu-satunya sumber kebenaran versi aplikasi di workspace Rust.
pub const APP_VERSION: &str = "0.1.2";

/// Nama default file database SQLite (sama dengan versi Python).
pub const DEFAULT_DB_NAME: &str = "toserba.db";

/// URL API GitHub Releases terbaru untuk cek pembaruan.
pub const LATEST_RELEASE_API_URL: &str =
    "https://api.github.com/repos/angga-r99/bukutuku/releases/latest";

/// URL halaman unduhan resmi BukuTuku.
pub const DOWNLOAD_PAGE_URL: &str = "https://angga-r99.github.io/bukutuku/";

pub use db::Database;
pub use error::{BukutukuError, Result};
pub use models::*;
