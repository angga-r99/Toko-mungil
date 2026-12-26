//! Model domain & enum filter/urutan yang mencerminkan skema SQLite `toserba.db`.

/// Ringkasan produk untuk pencarian cepat Kasir (POS).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PosProduct {
    pub id: i64,
    pub barcode: String,
    pub nama_barang: String,
    pub harga_jual: i64,
    pub stok: i64,
    pub is_ecer: bool,
}

/// Baris produk lengkap untuk daftar Stok / Stok Ecer.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Product {
    pub id: i64,
    pub barcode: String,
    pub nama_barang: String,
    pub satuan: String,
    pub harga_beli: i64,
    pub harga_jual: i64,
    pub stok: i64,
}

/// Ringkasan produk untuk dropdown (mis. pilih barang induk saat pecah ecer).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ProductOption {
    pub id: i64,
    pub nama_barang: String,
    pub harga_beli: i64,
    pub stok: i64,
}

/// Log mutasi stok produk.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StockLog {
    pub tanggal: String,
    pub tipe: String,
    pub qty_perubahan: i64,
    pub keterangan: String,
}

/// Item di keranjang belanja yang siap disimpan ke tabel `transaction_items`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CartItem {
    pub id: i64,
    pub nama: String,
    pub harga: i64,
    pub qty: i64,
    pub subtotal: i64,
}

impl CartItem {
    pub fn new(id: i64, nama: impl Into<String>, harga: i64, qty: i64) -> Self {
        Self {
            id,
            nama: nama.into(),
            harga,
            qty,
            subtotal: harga * qty,
        }
    }
}

/// Hasil penyimpanan transaksi baru.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SavedTransaction {
    pub transaction_id: i64,
    pub no_struk: String,
    pub kembalian: i64,
}

/// Ringkasan transaksi untuk halaman Riwayat.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TransactionRecord {
    pub id: i64,
    pub no_struk: String,
    pub tanggal: String,
    pub total_belanja: i64,
    pub bayar: i64,
    pub kembalian: i64,
    pub status: String,
    pub keterangan_batal: String,
}

/// Baris detail barang pada sebuah transaksi.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TransactionItemDetail {
    pub nama_barang: String,
    pub harga_satuan: i64,
    pub qty: i64,
    pub subtotal: i64,
}

/// Catatan arus kas (masuk / keluar).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CashFlowLog {
    pub id: i64,
    pub tanggal: String,
    pub tipe: String,
    pub kategori: String,
    pub keterangan: String,
    pub nominal: i64,
}

/// Ringkasan saldo & riwayat arus kas.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CashSummary {
    pub total_masuk: i64,
    pub total_keluar: i64,
    pub saldo: i64,
    pub logs: Vec<CashFlowLog>,
}

/// Baris mentah laporan penjualan dari SQLite (`database.get_sales_report`).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SalesReportItem {
    pub product_id: i64,
    pub nama_tampil: String,
    pub satuan: String,
    pub harga_satuan: i64,
    pub total_qty: i64,
    pub total_subtotal: i64,
}

/// Hasil mentah laporan penjualan (`database.get_sales_report`).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SalesReport {
    pub jumlah_transaksi: i64,
    pub total_qty: i64,
    pub total_penjualan: i64,
    pub items: Vec<SalesReportItem>,
}

/// Baris laporan pergerakan stok (`database.get_stock_movement_report`).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StockMovementItem {
    pub id: i64,
    pub barcode: String,
    pub nama_barang: String,
    pub satuan: String,
    pub harga_beli: i64,
    pub harga_jual: i64,
    pub stok: i64,
    pub total_masuk: i64,
    pub total_keluar: i64,
}

/// Data pelanggan dasar.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Customer {
    pub id: i64,
    pub nama: String,
    pub no_wa: String,
}

/// Data pelanggan lengkap dengan statistik belanja.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CustomerWithSales {
    pub id: i64,
    pub nama: String,
    pub no_wa: String,
    pub total_all_time: i64,
    pub trx_all_time: i64,
    pub total_range: i64,
    pub trx_range: i64,
}

/// Data profil toko & printer untuk penyusunan nota.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StoreProfile {
    pub store_name: String,
    pub store_address: String,
    pub store_phone: String,
    pub printer_name: String,
    pub printer_paper_mm: u16,
}

impl Default for StoreProfile {
    fn default() -> Self {
        Self {
            store_name: "TOKO SERBA ADA".to_string(),
            store_address: String::new(),
            store_phone: String::new(),
            printer_name: String::new(),
            printer_paper_mm: 58,
        }
    }
}

/// Filter status stok pada `get_all_products`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum StockFilter {
    #[default]
    Semua,
    Tersedia,
    Menipis,
    Habis,
}

impl StockFilter {
    pub fn from_label(label: &str) -> Self {
        match label {
            "Tersedia (>15)" => Self::Tersedia,
            "Menipis (1-15)" => Self::Menipis,
            "Habis (0)" => Self::Habis,
            _ => Self::Semua,
        }
    }
}

/// Opsi urutan daftar produk pada `get_all_products`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum ProductSort {
    #[default]
    IdTerlama,
    IdTerbaru,
    NamaAsc,
    NamaDesc,
    StokDesc,
    StokAsc,
    HargaJualDesc,
    HargaJualAsc,
    HargaBeliDesc,
    HargaBeliAsc,
}

impl ProductSort {
    pub fn from_label(label: &str) -> Self {
        match label {
            "ID Terbaru" => Self::IdTerbaru,
            "Nama A-Z" => Self::NamaAsc,
            "Nama Z-A" => Self::NamaDesc,
            "Stok Terbanyak" => Self::StokDesc,
            "Stok Paling Sedikit" => Self::StokAsc,
            "Harga Jual Tertinggi" => Self::HargaJualDesc,
            "Harga Jual Terendah" => Self::HargaJualAsc,
            "Harga Beli Tertinggi" => Self::HargaBeliDesc,
            "Harga Beli Terendah" => Self::HargaBeliAsc,
            _ => Self::IdTerlama,
        }
    }

    pub(crate) fn as_sql(self) -> &'static str {
        match self {
            Self::IdTerlama => "id ASC",
            Self::IdTerbaru => "id DESC",
            Self::NamaAsc => "nama_barang ASC",
            Self::NamaDesc => "nama_barang DESC",
            Self::StokDesc => "stok DESC, nama_barang ASC",
            Self::StokAsc => "stok ASC, nama_barang ASC",
            Self::HargaJualDesc => "harga_jual DESC, nama_barang ASC",
            Self::HargaJualAsc => "harga_jual ASC, nama_barang ASC",
            Self::HargaBeliDesc => "harga_beli DESC, nama_barang ASC",
            Self::HargaBeliAsc => "harga_beli ASC, nama_barang ASC",
        }
    }
}

/// Filter status transaksi pada `get_transactions`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum TransactionStatusFilter {
    #[default]
    Semua,
    Selesai,
    Dibatalkan,
}

impl TransactionStatusFilter {
    pub fn from_label(label: &str) -> Self {
        match label {
            "SELESAI" => Self::Selesai,
            "DIBATALKAN" => Self::Dibatalkan,
            _ => Self::Semua,
        }
    }
}

/// Opsi urutan daftar transaksi pada `get_transactions`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum TransactionSort {
    #[default]
    Terbaru,
    Terlama,
    NominalTerbesar,
    NominalTerkecil,
}

impl TransactionSort {
    pub fn from_label(label: &str) -> Self {
        match label {
            "Terlama" => Self::Terlama,
            "Nominal Terbesar" => Self::NominalTerbesar,
            "Nominal Terkecil" => Self::NominalTerkecil,
            _ => Self::Terbaru,
        }
    }

    pub(crate) fn as_sql(self) -> &'static str {
        match self {
            Self::Terbaru => "id DESC",
            Self::Terlama => "id ASC",
            Self::NominalTerbesar => "total_belanja DESC",
            Self::NominalTerkecil => "total_belanja ASC",
        }
    }
}

/// Filter tipe arus kas pada `get_cash_summary_and_logs`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum CashFlowTypeFilter {
    #[default]
    Semua,
    Masuk,
    Keluar,
}

impl CashFlowTypeFilter {
    pub fn from_label(label: &str) -> Self {
        match label {
            "masuk" => Self::Masuk,
            "keluar" => Self::Keluar,
            _ => Self::Semua,
        }
    }
}

/// Opsi urutan arus kas pada `get_cash_summary_and_logs`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum CashFlowSort {
    #[default]
    Terbaru,
    Terlama,
    NominalTerbesar,
    NominalTerkecil,
    KategoriAsc,
    KategoriDesc,
    TipeMasukDulu,
    TipeKeluarDulu,
}

impl CashFlowSort {
    pub fn from_label(label: &str) -> Self {
        match label {
            "Terlama" => Self::Terlama,
            "Nominal Terbesar" => Self::NominalTerbesar,
            "Nominal Terkecil" => Self::NominalTerkecil,
            "Kategori A-Z" => Self::KategoriAsc,
            "Kategori Z-A" => Self::KategoriDesc,
            "Tipe (Masuk dulu)" => Self::TipeMasukDulu,
            "Tipe (Keluar dulu)" => Self::TipeKeluarDulu,
            _ => Self::Terbaru,
        }
    }

    pub(crate) fn as_sql(self) -> &'static str {
        match self {
            Self::Terbaru => "id DESC",
            Self::Terlama => "id ASC",
            Self::NominalTerbesar => "nominal DESC",
            Self::NominalTerkecil => "nominal ASC",
            Self::KategoriAsc => "kategori ASC, id DESC",
            Self::KategoriDesc => "kategori DESC, id DESC",
            Self::TipeMasukDulu => "tipe ASC, id DESC",
            Self::TipeKeluarDulu => "tipe DESC, id DESC",
        }
    }
}
