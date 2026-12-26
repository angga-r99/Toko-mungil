use thiserror::Error;

/// Error utama yang dapat dikembalikan oleh operasi `bukutuku-core`.
#[derive(Debug, Error)]
pub enum BukutukuError {
    #[error("Kesalahan database: {0}")]
    Database(#[from] rusqlite::Error),

    #[error("Kesalahan I/O: {0}")]
    Io(#[from] std::io::Error),

    #[error("Validasi gagal: {0}")]
    Validation(String),

    #[error("Data tidak ditemukan: {0}")]
    NotFound(String),
}

pub type Result<T> = std::result::Result<T, BukutukuError>;
