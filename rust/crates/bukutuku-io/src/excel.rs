//! Ekspor laporan BukuTuku ke format Microsoft Excel (`.xlsx`) via `rust_xlsxwriter`.
//! Tata letak kolom, judul, warna header `#1F538D`, dan nama file disamakan dengan versi Python.

use std::fs;
use std::path::Path;

use bukutuku_core::report::ProfitReport;
use bukutuku_core::{CashFlowLog, StockMovementItem, TransactionRecord};
use chrono::Local;
use rust_xlsxwriter::{Color, Format, FormatAlign, Workbook, Worksheet};

use crate::error::Result;

const BRAND_BLUE_RGB: u32 = 0x1F538D;

/// Metadata header yang ditampilkan pada setiap laporan Excel dan PDF.
#[derive(Debug, Clone)]
pub struct ReportMeta {
    pub store_name: String,
    pub period_label: String,
    pub start_date: String,
    pub end_date: String,
    pub printed_at: String,
}

impl ReportMeta {
    pub fn new(
        store_name: impl Into<String>,
        period_label: impl Into<String>,
        start_date: impl Into<String>,
        end_date: impl Into<String>,
    ) -> Self {
        Self {
            store_name: store_name.into(),
            period_label: period_label.into(),
            start_date: start_date.into(),
            end_date: end_date.into(),
            printed_at: Local::now().format("%Y-%m-%d %H:%M:%S").to_string(),
        }
    }
}

fn ensure_parent_dir(path: &Path) -> Result<()> {
    if let Some(parent) = path.parent() {
        if !parent.as_os_str().is_empty() {
            fs::create_dir_all(parent)?;
        }
    }
    Ok(())
}

fn header_format() -> Format {
    Format::new()
        .set_bold()
        .set_font_color(Color::White)
        .set_background_color(Color::RGB(BRAND_BLUE_RGB))
        .set_align(FormatAlign::Center)
}

fn bold_format() -> Format {
    Format::new().set_bold()
}

fn money_format() -> Format {
    Format::new().set_num_format("#,##0")
}

fn bold_money_format() -> Format {
    Format::new().set_bold().set_num_format("#,##0")
}

fn write_title_block(
    ws: &mut Worksheet,
    meta: &ReportMeta,
    title: &str,
    extra_line: Option<&str>,
) -> Result<u32> {
    let bold = bold_format();
    ws.write_string_with_format(0, 0, &meta.store_name, &bold)?;
    ws.write_string_with_format(1, 0, title, &bold)?;
    ws.write_string(2, 0, format!("Periode: {}", meta.period_label))?;
    ws.write_string(3, 0, format!("Dicetak: {}", meta.printed_at))?;
    let mut next_row = 4;
    if let Some(line) = extra_line {
        ws.write_string(next_row, 0, line)?;
        next_row += 1;
    }
    // Baris kosong sebelum header tabel
    Ok(next_row + 1)
}

fn write_table_headers(ws: &mut Worksheet, row: u32, headers: &[&str], widths: &mut [usize]) -> Result<()> {
    let hfmt = header_format();
    for (idx, &h) in headers.iter().enumerate() {
        ws.write_string_with_format(row, idx as u16, h, &hfmt)?;
        widths[idx] = widths[idx].max(h.chars().count());
    }
    Ok(())
}

fn apply_column_widths(ws: &mut Worksheet, widths: &[usize]) -> Result<()> {
    for (idx, &w) in widths.iter().enumerate() {
        ws.set_column_width(idx as u16, (w + 3).max(12) as f64)?;
    }
    Ok(())
}

fn track_width(widths: &mut [usize], col: usize, value: &str) {
    widths[col] = widths[col].max(value.chars().count());
}

/// 1. Ekspor **Laporan Penjualan, Laba Kotor & Laba Bersih** (`.xlsx`).
pub fn export_sales_report_xlsx(
    path: impl AsRef<Path>,
    meta: &ReportMeta,
    report: &ProfitReport,
) -> Result<()> {
    let path = path.as_ref();
    ensure_parent_dir(path)?;

    let mut wb = Workbook::new();
    let ws = wb.add_worksheet();
    ws.set_name("Laporan Penjualan")?;

    let extra = format!("Jumlah Transaksi Selesai: {}", report.jumlah_transaksi);
    let header_row = write_title_block(
        ws,
        meta,
        "LAPORAN PENJUALAN, LABA KOTOR & LABA BERSIH",
        Some(&extra),
    )?;

    let headers = [
        "Nama Barang",
        "Satuan",
        "Harga Beli (Rp)",
        "Harga Jual (Rp)",
        "Qty Terjual",
        "Total Beli / HPP (Rp)",
        "Subtotal Jual (Rp)",
        "Laba Kotor (Rp)",
    ];
    let mut widths = vec![0usize; headers.len()];
    write_table_headers(ws, header_row, &headers, &mut widths)?;

    let mfmt = money_format();
    let bfmt = bold_format();
    let bmfmt = bold_money_format();

    let mut row = header_row + 1;
    for it in &report.items {
        ws.write_string(row, 0, &it.nama_tampil)?;
        track_width(&mut widths, 0, &it.nama_tampil);
        ws.write_string(row, 1, &it.satuan)?;
        track_width(&mut widths, 1, &it.satuan);
        ws.write_number_with_format(row, 2, it.harga_beli as f64, &mfmt)?;
        ws.write_number_with_format(row, 3, it.harga_jual as f64, &mfmt)?;
        ws.write_number(row, 4, it.qty as f64)?;
        ws.write_number_with_format(row, 5, it.hpp as f64, &mfmt)?;
        ws.write_number_with_format(row, 6, it.subtotal as f64, &mfmt)?;
        ws.write_number_with_format(row, 7, it.laba_kotor as f64, &mfmt)?;
        row += 1;
    }

    // Baris total penjualan
    ws.write_string_with_format(row, 0, "TOTAL PENJUALAN", &bfmt)?;
    track_width(&mut widths, 0, "TOTAL PENJUALAN");
    ws.write_number_with_format(row, 4, report.total_qty as f64, &bfmt)?;
    ws.write_number_with_format(row, 5, report.total_hpp as f64, &bmfmt)?;
    ws.write_number_with_format(row, 6, report.total_penjualan as f64, &bmfmt)?;
    ws.write_number_with_format(row, 7, report.laba_kotor as f64, &bmfmt)?;
    row += 2;

    // Pengurang laba bersih
    let deductions = [
        ("Pengeluaran Kas (Operasional)", -report.biaya_operasional),
        ("Nilai Barang Rusak / Write-Off", -report.nilai_write_off),
        ("LABA BERSIH", report.laba_bersih),
    ];
    for (label, val) in deductions {
        ws.write_string_with_format(row, 0, label, &bfmt)?;
        track_width(&mut widths, 0, label);
        ws.write_number_with_format(row, 7, val as f64, &bmfmt)?;
        row += 1;
    }

    apply_column_widths(ws, &widths)?;
    wb.save(path)?;
    Ok(())
}

/// 2 & 3. Ekspor **Laporan Detail Stok & Pergerakan Barang** (reguler maupun ecer).
pub fn export_stock_movement_xlsx(
    path: impl AsRef<Path>,
    meta: &ReportMeta,
    rows: &[StockMovementItem],
    only_ecer: bool,
) -> Result<()> {
    let path = path.as_ref();
    ensure_parent_dir(path)?;

    let mut wb = Workbook::new();
    let ws = wb.add_worksheet();
    let (sheet_name, title, headers) = if only_ecer {
        (
            "Detail Stok Ecer",
            "LAPORAN DETAIL STOK & PERGERAKAN BARANG ECER",
            [
                "Barcode",
                "Nama Barang Ecer",
                "Satuan",
                "Modal/HPP",
                "Harga Jual",
                "Stok Akhir",
                "Masuk (+)",
                "Keluar (-)",
                "Selisih Bersih",
            ],
        )
    } else {
        (
            "Detail Stok",
            "LAPORAN DETAIL STOK & PERGERAKAN BARANG",
            [
                "Barcode",
                "Nama Barang",
                "Satuan",
                "Harga Beli",
                "Harga Jual",
                "Stok Akhir",
                "Masuk (+)",
                "Keluar (-)",
                "Selisih Bersih",
            ],
        )
    };
    ws.set_name(sheet_name)?;

    let header_row = write_title_block(ws, meta, title, None)?;
    let mut widths = vec![0usize; headers.len()];
    write_table_headers(ws, header_row, &headers, &mut widths)?;

    let mfmt = money_format();
    let bfmt = bold_format();

    let mut row = header_row + 1;
    let mut t_masuk = 0_i64;
    let mut t_keluar = 0_i64;

    for it in rows {
        t_masuk += it.total_masuk;
        t_keluar += it.total_keluar;
        let nama_tampil = if only_ecer {
            format!("[ECER] {}", it.nama_barang)
        } else {
            it.nama_barang.clone()
        };

        ws.write_string(row, 0, &it.barcode)?;
        track_width(&mut widths, 0, &it.barcode);
        ws.write_string(row, 1, &nama_tampil)?;
        track_width(&mut widths, 1, &nama_tampil);
        ws.write_string(row, 2, &it.satuan)?;
        track_width(&mut widths, 2, &it.satuan);
        ws.write_number_with_format(row, 3, it.harga_beli as f64, &mfmt)?;
        ws.write_number_with_format(row, 4, it.harga_jual as f64, &mfmt)?;
        ws.write_number(row, 5, it.stok as f64)?;
        ws.write_number(row, 6, it.total_masuk as f64)?;
        ws.write_number(row, 7, it.total_keluar as f64)?;
        ws.write_number(row, 8, (it.total_masuk + it.total_keluar) as f64)?;
        row += 1;
    }

    ws.write_string_with_format(row, 1, "TOTAL", &bfmt)?;
    ws.write_number_with_format(row, 6, t_masuk as f64, &bfmt)?;
    ws.write_number_with_format(row, 7, t_keluar as f64, &bfmt)?;
    ws.write_number_with_format(row, 8, (t_masuk + t_keluar) as f64, &bfmt)?;

    apply_column_widths(ws, &widths)?;
    wb.save(path)?;
    Ok(())
}

/// 4. Ekspor **Laporan Arus Kas** (`.xlsx`).
pub fn export_cash_flow_xlsx(
    path: impl AsRef<Path>,
    meta: &ReportMeta,
    logs: &[CashFlowLog],
) -> Result<()> {
    let path = path.as_ref();
    ensure_parent_dir(path)?;

    let mut wb = Workbook::new();
    let ws = wb.add_worksheet();
    ws.set_name("Arus Kas")?;

    let header_row = write_title_block(ws, meta, "LAPORAN ARUS KAS", None)?;
    let headers = [
        "Tanggal",
        "Tipe",
        "Kategori",
        "Keterangan",
        "Masuk (Rp)",
        "Keluar (Rp)",
    ];
    let mut widths = vec![0usize; headers.len()];
    write_table_headers(ws, header_row, &headers, &mut widths)?;

    let mfmt = money_format();
    let bfmt = bold_format();
    let bmfmt = bold_money_format();

    let mut row = header_row + 1;
    let mut total_masuk = 0_i64;
    let mut total_keluar = 0_i64;

    for log in logs {
        let masuk_val = if log.tipe == "masuk" { log.nominal } else { 0 };
        let keluar_val = if log.tipe == "keluar" { log.nominal } else { 0 };
        total_masuk += masuk_val;
        total_keluar += keluar_val;

        let tipe_upper = log.tipe.to_uppercase();
        let ket = if log.keterangan.is_empty() {
            "-"
        } else {
            &log.keterangan
        };

        ws.write_string(row, 0, &log.tanggal)?;
        track_width(&mut widths, 0, &log.tanggal);
        ws.write_string(row, 1, &tipe_upper)?;
        track_width(&mut widths, 1, &tipe_upper);
        ws.write_string(row, 2, &log.kategori)?;
        track_width(&mut widths, 2, &log.kategori);
        ws.write_string(row, 3, ket)?;
        track_width(&mut widths, 3, ket);
        ws.write_number_with_format(row, 4, masuk_val as f64, &mfmt)?;
        ws.write_number_with_format(row, 5, keluar_val as f64, &mfmt)?;
        row += 1;
    }

    ws.write_string_with_format(row, 3, "TOTAL", &bfmt)?;
    ws.write_number_with_format(row, 4, total_masuk as f64, &bmfmt)?;
    ws.write_number_with_format(row, 5, total_keluar as f64, &bmfmt)?;
    row += 1;

    ws.write_string_with_format(row, 3, "SALDO / SELISIH PERIODE", &bfmt)?;
    track_width(&mut widths, 3, "SALDO / SELISIH PERIODE");
    ws.write_number_with_format(row, 4, (total_masuk - total_keluar) as f64, &bmfmt)?;

    apply_column_widths(ws, &widths)?;
    wb.save(path)?;
    Ok(())
}

/// 5. Ekspor **Laporan Riwayat Transaksi** (`.xlsx`).
pub fn export_transactions_xlsx(
    path: impl AsRef<Path>,
    meta: &ReportMeta,
    records: &[TransactionRecord],
) -> Result<()> {
    let path = path.as_ref();
    ensure_parent_dir(path)?;

    let mut wb = Workbook::new();
    let ws = wb.add_worksheet();
    ws.set_name("Riwayat Transaksi")?;

    let header_row = write_title_block(ws, meta, "LAPORAN RIWAYAT TRANSAKSI", None)?;
    let headers = [
        "No. Struk",
        "Tanggal",
        "Total (Rp)",
        "Bayar (Rp)",
        "Kembalian (Rp)",
        "Status",
        "Ket. Batal",
    ];
    let mut widths = vec![0usize; headers.len()];
    write_table_headers(ws, header_row, &headers, &mut widths)?;

    let mfmt = money_format();
    let bfmt = bold_format();
    let bmfmt = bold_money_format();

    let mut row = header_row + 1;
    let mut total_selesai = 0_i64;
    let mut jml_selesai = 0_i64;
    let mut jml_batal = 0_i64;

    for trx in records {
        if trx.status == "SELESAI" {
            total_selesai += trx.total_belanja;
            jml_selesai += 1;
        } else {
            jml_batal += 1;
        }

        ws.write_string(row, 0, &trx.no_struk)?;
        track_width(&mut widths, 0, &trx.no_struk);
        ws.write_string(row, 1, &trx.tanggal)?;
        track_width(&mut widths, 1, &trx.tanggal);
        ws.write_number_with_format(row, 2, trx.total_belanja as f64, &mfmt)?;
        ws.write_number_with_format(row, 3, trx.bayar as f64, &mfmt)?;
        ws.write_number_with_format(row, 4, trx.kembalian as f64, &mfmt)?;
        ws.write_string(row, 5, &trx.status)?;
        track_width(&mut widths, 5, &trx.status);
        ws.write_string(row, 6, &trx.keterangan_batal)?;
        track_width(&mut widths, 6, &trx.keterangan_batal);
        row += 1;
    }

    ws.write_string_with_format(row, 1, "TOTAL (SELESAI)", &bfmt)?;
    track_width(&mut widths, 1, "TOTAL (SELESAI)");
    ws.write_number_with_format(row, 2, total_selesai as f64, &bmfmt)?;
    ws.write_string(row, 5, format!("{jml_selesai} trx"))?;
    ws.write_string(row, 6, format!("Batal: {jml_batal}"))?;

    apply_column_widths(ws, &widths)?;
    wb.save(path)?;
    Ok(())
}

/// Menghasilkan nama file standar laporan sesuai konvensi BukuTuku.
pub fn report_filename(prefix: &str, start_date: &str, end_date: &str, ext: &str) -> String {
    format!("{prefix}_{start_date}_sd_{end_date}.{ext}")
}
