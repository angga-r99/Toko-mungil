use bukutuku_core::BukutukuError;
use thiserror::Error;

/// Error utama pada operasi ekspor, pencetakan TCP, dan cek pembaruan.
#[derive(Debug, Error)]
pub enum IoError {
    #[error(transparent)]
    Core(#[from] BukutukuError),

    #[error("Kesalahan I/O: {0}")]
    Io(#[from] std::io::Error),

    #[error("Kesalahan ekspor Excel: {0}")]
    Excel(#[from] rust_xlsxwriter::XlsxError),

    #[error("Kesalahan JSON: {0}")]
    Json(#[from] serde_json::Error),

    #[error("Kesalahan jaringan/HTTP: {0}")]
    Http(String),

    #[error("Alamat printer tidak valid: {0}")]
    InvalidAddress(String),
}

pub type Result<T> = std::result::Result<T, IoError>;
