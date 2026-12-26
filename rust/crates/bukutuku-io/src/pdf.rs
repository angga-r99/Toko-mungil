//! Generator PDF 1.4 murni Rust (A4 landscape) tanpa dependensi C atau font eksternal.
//! Menggunakan font standar PDF Type1 (`Helvetica` & `Helvetica-Bold`) sehingga ringan
//! dan langsung siap dipakai di desktop maupun Android.

use std::fs;
use std::path::Path;

use bukutuku_core::format::format_ribuan;
use bukutuku_core::report::ProfitReport;
use bukutuku_core::{CashFlowLog, StockMovementItem, TransactionRecord};

use crate::error::Result;
use crate::excel::ReportMeta;

// A4 Landscape dalam satuan point (1 inch = 72 pt)
const PAGE_WIDTH: f64 = 841.89;
const PAGE_HEIGHT: f64 = 595.28;
const MARGIN_X: f64 = 28.0;
const MARGIN_TOP: f64 = 32.0;
const MARGIN_BOTTOM: f64 = 34.0;
const ROW_HEIGHT: f64 = 18.0;
const HEADER_HEIGHT: f64 = 22.0;

#[derive(Clone, Copy)]
enum Align {
    Left,
    Center,
    Right,
}

#[derive(Clone)]
struct PdfRow {
    cells: Vec<String>,
    bold: bool,
    shaded: bool,
}

struct PdfTable<'a> {
    title: &'a str,
    meta: &'a ReportMeta,
    extra_line: Option<String>,
    headers: &'a [&'a str],
    col_weights: &'a [f64],
    col_aligns: &'a [Align],
    rows: Vec<PdfRow>,
}

/// Menyelamatkan karakter khusus PDF (`\`, `(`, `)`) dan mengganti karakter non-ASCII
/// agar teks tetap aman dirender dengan font Type1 Helvetica standar.
fn escape_pdf_text(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    for ch in text.chars() {
        let safe = if ch.is_ascii() { ch } else { '?' };
        match safe {
            '\\' => out.push_str("\\\\"),
            '(' => out.push_str("\\("),
            ')' => out.push_str("\\)"),
            '\r' | '\n' => out.push(' '),
            c if c.is_ascii_control() => {}
            c => out.push(c),
        }
    }
    out
}

fn truncate_to_width(text: &str, col_width: f64, font_size: f64) -> String {
    // Perkiraan lebar rata-rata karakter Helvetica ~ 0.52 * font_size
    let max_chars = ((col_width - 8.0) / (font_size * 0.52)).floor().max(3.0) as usize;
    let count = text.chars().count();
    if count <= max_chars {
        return text.to_string();
    }
    let keep = max_chars.saturating_sub(3);
    let mut out: String = text.chars().take(keep).collect();
    out.push_str("...");
    out
}

fn estimate_text_width(text: &str, font_size: f64) -> f64 {
    text.chars().count() as f64 * font_size * 0.5
}

#[allow(clippy::too_many_arguments)]
fn draw_text(buf: &mut String, font: &str, size: f64, x: f64, y: f64, r: f64, g: f64, b: f64, text: &str) {
    buf.push_str(&format!(
        "BT /{font} {size:.2} Tf {r:.3} {g:.3} {b:.3} rg {x:.2} {y:.2} Td ({}) Tj ET\n",
        escape_pdf_text(text)
    ));
}

fn draw_rect(buf: &mut String, x: f64, y: f64, w: f64, h: f64, fill: Option<(f64, f64, f64)>, stroke: Option<(f64, f64, f64)>) {
    if let Some((r, g, b)) = fill {
        buf.push_str(&format!("{r:.3} {g:.3} {b:.3} rg "));
    }
    if let Some((r, g, b)) = stroke {
        buf.push_str(&format!("{r:.3} {g:.3} {b:.3} RG 0.5 w "));
    }
    let op = match (fill, stroke) {
        (Some(_), Some(_)) => "B",
        (Some(_), None) => "f",
        (None, Some(_)) => "S",
        (None, None) => "n",
    };
    buf.push_str(&format!("{x:.2} {y:.2} {w:.2} {h:.2} re {op}\n"));
}

fn render_table_pdf(table: &PdfTable<'_>) -> Vec<u8> {
    let usable_width = PAGE_WIDTH - (MARGIN_X * 2.0);
    let weight_sum: f64 = table.col_weights.iter().sum();
    let col_widths: Vec<f64> = table
        .col_weights
        .iter()
        .map(|w| usable_width * (w / weight_sum))
        .collect();

    // Bagi baris ke beberapa halaman
    let mut pages_content: Vec<String> = Vec::new();
    let first_page_start_y = PAGE_HEIGHT - MARGIN_TOP - if table.extra_line.is_some() { 68.0 } else { 54.0 };
    let next_page_start_y = PAGE_HEIGHT - MARGIN_TOP - 22.0;

    let mut row_idx = 0usize;
    let mut page_num = 0usize;

    loop {
        let mut s = String::new();
        let mut y = if page_num == 0 {
            draw_text(
                &mut s,
                "F2",
                14.0,
                MARGIN_X,
                PAGE_HEIGHT - MARGIN_TOP - 10.0,
                0.122,
                0.325,
                0.553,
                &table.meta.store_name,
            );
            draw_text(
                &mut s,
                "F2",
                11.0,
                MARGIN_X,
                PAGE_HEIGHT - MARGIN_TOP - 26.0,
                0.122,
                0.325,
                0.553,
                table.title,
            );
            let info = format!(
                "Periode: {}   |   Dicetak: {}",
                table.meta.period_label, table.meta.printed_at
            );
            draw_text(
                &mut s,
                "F1",
                8.5,
                MARGIN_X,
                PAGE_HEIGHT - MARGIN_TOP - 40.0,
                0.286,
                0.314,
                0.341,
                &info,
            );
            if let Some(extra) = &table.extra_line {
                draw_text(
                    &mut s,
                    "F1",
                    8.5,
                    MARGIN_X,
                    PAGE_HEIGHT - MARGIN_TOP - 53.0,
                    0.286,
                    0.314,
                    0.341,
                    extra,
                );
            }
            first_page_start_y
        } else {
            draw_text(
                &mut s,
                "F2",
                9.5,
                MARGIN_X,
                PAGE_HEIGHT - MARGIN_TOP - 8.0,
                0.122,
                0.325,
                0.553,
                &format!("{} (lanjutan)", table.title),
            );
            next_page_start_y
        };

        // Header tabel
        let hy = y - HEADER_HEIGHT;
        draw_rect(
            &mut s,
            MARGIN_X,
            hy,
            usable_width,
            HEADER_HEIGHT,
            Some((0.122, 0.325, 0.553)),
            Some((0.122, 0.325, 0.553)),
        );
        let mut x = MARGIN_X;
        for (c, &hdr) in table.headers.iter().enumerate() {
            let cw = col_widths[c];
            let label = truncate_to_width(hdr, cw, 8.0);
            let tw = estimate_text_width(&label, 8.0);
            let tx = x + ((cw - tw) / 2.0).max(4.0);
            draw_text(&mut s, "F2", 8.0, tx, hy + 7.5, 1.0, 1.0, 1.0, &label);
            x += cw;
        }
        y = hy;

        // Baris data
        while row_idx < table.rows.len() {
            if y - ROW_HEIGHT < MARGIN_BOTTOM {
                break;
            }
            let r = &table.rows[row_idx];
            let ry = y - ROW_HEIGHT;
            let fill = if r.shaded {
                Some((0.933, 0.949, 0.969))
            } else if row_idx % 2 == 1 {
                Some((0.973, 0.980, 0.988))
            } else {
                None
            };
            draw_rect(
                &mut s,
                MARGIN_X,
                ry,
                usable_width,
                ROW_HEIGHT,
                fill,
                Some((0.886, 0.910, 0.941)),
            );
            let font = if r.bold { "F2" } else { "F1" };
            let mut cx = MARGIN_X;
            for (c, val) in r.cells.iter().enumerate() {
                let cw = col_widths[c];
                let shown = truncate_to_width(val, cw, 8.0);
                let tw = estimate_text_width(&shown, 8.0);
                let tx = match table.col_aligns[c] {
                    Align::Left => cx + 4.0,
                    Align::Center => cx + ((cw - tw) / 2.0).max(3.0),
                    Align::Right => cx + (cw - tw - 4.0).max(3.0),
                };
                draw_text(&mut s, font, 8.0, tx, ry + 5.5, 0.118, 0.161, 0.231, &shown);
                cx += cw;
            }
            y = ry;
            row_idx += 1;
        }

        pages_content.push(s);
        page_num += 1;
        if row_idx >= table.rows.len() {
            break;
        }
    }

    // Tambahkan nomor halaman di footer setiap halaman
    let total_pages = pages_content.len();
    for (i, content) in pages_content.iter_mut().enumerate() {
        let footer = format!("Halaman {} / {}  -  BukuTuku", i + 1, total_pages);
        let tw = estimate_text_width(&footer, 7.5);
        draw_text(
            content,
            "F1",
            7.5,
            (PAGE_WIDTH - tw) / 2.0,
            16.0,
            0.424,
            0.459,
            0.490,
            &footer,
        );
    }

    assemble_pdf_document(&pages_content)
}

fn assemble_pdf_document(pages_content: &[String]) -> Vec<u8> {
    // Susunan objek PDF:
    // 1: Catalog
    // 2: Pages
    // 3: Font Helvetica (/F1)
    // 4: Font Helvetica-Bold (/F2)
    // 5..: Pasangan (Page object, Content stream object) per halaman
    let mut out: Vec<u8> = Vec::new();
    let mut offsets: Vec<usize> = vec![0]; // index 0 tidak terpakai

    out.extend_from_slice(b"%PDF-1.4\n%\xE2\xE3\xCF\xD3\n");

    let push_obj = |buf: &mut Vec<u8>, offs: &mut Vec<usize>, id: usize, body: &[u8]| {
        offs.push(buf.len());
        buf.extend_from_slice(format!("{id} 0 obj\n").as_bytes());
        buf.extend_from_slice(body);
        buf.extend_from_slice(b"\nendobj\n");
    };

    let page_ids: Vec<usize> = (0..pages_content.len()).map(|i| 5 + i * 2).collect();
    let kids = page_ids
        .iter()
        .map(|id| format!("{id} 0 R"))
        .collect::<Vec<_>>()
        .join(" ");

    push_obj(
        &mut out,
        &mut offsets,
        1,
        b"<< /Type /Catalog /Pages 2 0 R >>",
    );
    push_obj(
        &mut out,
        &mut offsets,
        2,
        format!("<< /Type /Pages /Kids [ {kids} ] /Count {} >>", page_ids.len()).as_bytes(),
    );
    push_obj(
        &mut out,
        &mut offsets,
        3,
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    );
    push_obj(
        &mut out,
        &mut offsets,
        4,
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    );

    for (i, content) in pages_content.iter().enumerate() {
        let page_id = 5 + i * 2;
        let stream_id = page_id + 1;
        let page_body = format!(
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_WIDTH:.2} {PAGE_HEIGHT:.2}] \
             /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {stream_id} 0 R >>"
        );
        push_obj(&mut out, &mut offsets, page_id, page_body.as_bytes());

        let bytes = content.as_bytes();
        let mut stream_body = format!("<< /Length {} >>\nstream\n", bytes.len()).into_bytes();
        stream_body.extend_from_slice(bytes);
        stream_body.extend_from_slice(b"endstream");
        push_obj(&mut out, &mut offsets, stream_id, &stream_body);
    }

    let xref_offset = out.len();
    out.extend_from_slice(format!("xref\n0 {}\n", offsets.len()).as_bytes());
    out.extend_from_slice(b"0000000000 65535 f \n");
    for off in offsets.iter().skip(1) {
        out.extend_from_slice(format!("{off:010} 00000 n \n").as_bytes());
    }
    out.extend_from_slice(
        format!(
            "trailer\n<< /Size {} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n",
            offsets.len()
        )
        .as_bytes(),
    );
    out
}

fn write_pdf_file(path: &Path, bytes: &[u8]) -> Result<()> {
    if let Some(parent) = path.parent() {
        if !parent.as_os_str().is_empty() {
            fs::create_dir_all(parent)?;
        }
    }
    fs::write(path, bytes)?;
    Ok(())
}

/// 1. Ekspor **Laporan Penjualan, Laba Kotor & Laba Bersih** (`.pdf`).
pub fn export_sales_report_pdf(
    path: impl AsRef<Path>,
    meta: &ReportMeta,
    report: &ProfitReport,
) -> Result<()> {
    let mut rows: Vec<PdfRow> = report
        .items
        .iter()
        .map(|it| PdfRow {
            cells: vec![
                it.nama_tampil.clone(),
                it.satuan.clone(),
                format_ribuan(it.harga_beli),
                format_ribuan(it.harga_jual),
                format_ribuan(it.qty),
                format_ribuan(it.hpp),
                format_ribuan(it.subtotal),
                format_ribuan(it.laba_kotor),
            ],
            bold: false,
            shaded: false,
        })
        .collect();

    rows.push(PdfRow {
        cells: vec![
            "TOTAL PENJUALAN".into(),
            String::new(),
            String::new(),
            String::new(),
            format_ribuan(report.total_qty),
            format_ribuan(report.total_hpp),
            format_ribuan(report.total_penjualan),
            format_ribuan(report.laba_kotor),
        ],
        bold: true,
        shaded: true,
    });
    rows.push(PdfRow {
        cells: vec![
            "Pengeluaran Kas (Operasional)".into(),
            String::new(),
            String::new(),
            String::new(),
            String::new(),
            String::new(),
            String::new(),
            format_ribuan(-report.biaya_operasional),
        ],
        bold: true,
        shaded: false,
    });
    rows.push(PdfRow {
        cells: vec![
            "Nilai Barang Rusak / Write-Off".into(),
            String::new(),
            String::new(),
            String::new(),
            String::new(),
            String::new(),
            String::new(),
            format_ribuan(-report.nilai_write_off),
        ],
        bold: true,
        shaded: false,
    });
    rows.push(PdfRow {
        cells: vec![
            "LABA BERSIH".into(),
            String::new(),
            String::new(),
            String::new(),
            String::new(),
            String::new(),
            format!("Margin: {:.1}%", report.margin_bersih_persen),
            format_ribuan(report.laba_bersih),
        ],
        bold: true,
        shaded: true,
    });

    let bytes = render_table_pdf(&PdfTable {
        title: "LAPORAN PENJUALAN, LABA KOTOR & LABA BERSIH",
        meta,
        extra_line: Some(format!("Jumlah Transaksi Selesai: {}", report.jumlah_transaksi)),
        headers: &[
            "Nama Barang",
            "Satuan",
            "Harga Beli",
            "Harga Jual",
            "Qty",
            "Total HPP",
            "Subtotal",
            "Laba Kotor",
        ],
        col_weights: &[2.8, 0.9, 1.1, 1.1, 0.7, 1.3, 1.3, 1.3],
        col_aligns: &[
            Align::Left,
            Align::Center,
            Align::Right,
            Align::Right,
            Align::Right,
            Align::Right,
            Align::Right,
            Align::Right,
        ],
        rows,
    });
    write_pdf_file(path.as_ref(), &bytes)
}

/// 2 & 3. Ekspor **Laporan Detail Stok & Pergerakan Barang** (reguler maupun ecer) ke `.pdf`.
pub fn export_stock_movement_pdf(
    path: impl AsRef<Path>,
    meta: &ReportMeta,
    items: &[StockMovementItem],
    only_ecer: bool,
) -> Result<()> {
    let mut t_masuk = 0_i64;
    let mut t_keluar = 0_i64;
    let mut rows: Vec<PdfRow> = items
        .iter()
        .map(|it| {
            t_masuk += it.total_masuk;
            t_keluar += it.total_keluar;
            let nama = if only_ecer {
                format!("[ECER] {}", it.nama_barang)
            } else {
                it.nama_barang.clone()
            };
            PdfRow {
                cells: vec![
                    it.barcode.clone(),
                    nama,
                    it.satuan.clone(),
                    format_ribuan(it.harga_beli),
                    format_ribuan(it.harga_jual),
                    format_ribuan(it.stok),
                    format_ribuan(it.total_masuk),
                    format_ribuan(it.total_keluar),
                    format_ribuan(it.total_masuk + it.total_keluar),
                ],
                bold: false,
                shaded: false,
            }
        })
        .collect();

    rows.push(PdfRow {
        cells: vec![
            String::new(),
            "TOTAL".into(),
            String::new(),
            String::new(),
            String::new(),
            String::new(),
            format_ribuan(t_masuk),
            format_ribuan(t_keluar),
            format_ribuan(t_masuk + t_keluar),
        ],
        bold: true,
        shaded: true,
    });

    let title = if only_ecer {
        "LAPORAN DETAIL STOK & PERGERAKAN BARANG ECER"
    } else {
        "LAPORAN DETAIL STOK & PERGERAKAN BARANG"
    };
    let nama_hdr = if only_ecer {
        "Nama Barang Ecer"
    } else {
        "Nama Barang"
    };
    let beli_hdr = if only_ecer { "Modal/HPP" } else { "Harga Beli" };

    let bytes = render_table_pdf(&PdfTable {
        title,
        meta,
        extra_line: None,
        headers: &[
            "Barcode",
            nama_hdr,
            "Satuan",
            beli_hdr,
            "Harga Jual",
            "Stok Akhir",
            "Masuk (+)",
            "Keluar (-)",
            "Selisih",
        ],
        col_weights: &[1.4, 2.8, 0.8, 1.1, 1.1, 0.9, 0.9, 0.9, 0.9],
        col_aligns: &[
            Align::Left,
            Align::Left,
            Align::Center,
            Align::Right,
            Align::Right,
            Align::Right,
            Align::Right,
            Align::Right,
            Align::Right,
        ],
        rows,
    });
    write_pdf_file(path.as_ref(), &bytes)
}

/// 4. Ekspor **Laporan Arus Kas** (`.pdf`).
pub fn export_cash_flow_pdf(
    path: impl AsRef<Path>,
    meta: &ReportMeta,
    logs: &[CashFlowLog],
) -> Result<()> {
    let mut total_masuk = 0_i64;
    let mut total_keluar = 0_i64;
    let mut rows: Vec<PdfRow> = logs
        .iter()
        .map(|log| {
            let m = if log.tipe == "masuk" { log.nominal } else { 0 };
            let k = if log.tipe == "keluar" { log.nominal } else { 0 };
            total_masuk += m;
            total_keluar += k;
            let ket = if log.keterangan.is_empty() {
                "-".to_string()
            } else {
                log.keterangan.clone()
            };
            PdfRow {
                cells: vec![
                    log.tanggal.clone(),
                    log.tipe.to_uppercase(),
                    log.kategori.clone(),
                    ket,
                    format_ribuan(m),
                    format_ribuan(k),
                ],
                bold: false,
                shaded: false,
            }
        })
        .collect();

    rows.push(PdfRow {
        cells: vec![
            String::new(),
            String::new(),
            String::new(),
            "TOTAL".into(),
            format_ribuan(total_masuk),
            format_ribuan(total_keluar),
        ],
        bold: true,
        shaded: true,
    });
    rows.push(PdfRow {
        cells: vec![
            String::new(),
            String::new(),
            String::new(),
            "SALDO / SELISIH PERIODE".into(),
            format_ribuan(total_masuk - total_keluar),
            String::new(),
        ],
        bold: true,
        shaded: false,
    });

    let bytes = render_table_pdf(&PdfTable {
        title: "LAPORAN ARUS KAS",
        meta,
        extra_line: None,
        headers: &["Tanggal", "Tipe", "Kategori", "Keterangan", "Masuk (Rp)", "Keluar (Rp)"],
        col_weights: &[1.6, 0.8, 1.4, 2.8, 1.2, 1.2],
        col_aligns: &[
            Align::Left,
            Align::Center,
            Align::Left,
            Align::Left,
            Align::Right,
            Align::Right,
        ],
        rows,
    });
    write_pdf_file(path.as_ref(), &bytes)
}

/// 5. Ekspor **Laporan Riwayat Transaksi** (`.pdf`).
pub fn export_transactions_pdf(
    path: impl AsRef<Path>,
    meta: &ReportMeta,
    records: &[TransactionRecord],
) -> Result<()> {
    let mut total_selesai = 0_i64;
    let mut jml_selesai = 0_i64;
    let mut jml_batal = 0_i64;
    let mut rows: Vec<PdfRow> = records
        .iter()
        .map(|t| {
            if t.status == "SELESAI" {
                total_selesai += t.total_belanja;
                jml_selesai += 1;
            } else {
                jml_batal += 1;
            }
            PdfRow {
                cells: vec![
                    t.no_struk.clone(),
                    t.tanggal.clone(),
                    format_ribuan(t.total_belanja),
                    format_ribuan(t.bayar),
                    format_ribuan(t.kembalian),
                    t.status.clone(),
                    t.keterangan_batal.clone(),
                ],
                bold: false,
                shaded: false,
            }
        })
        .collect();

    rows.push(PdfRow {
        cells: vec![
            String::new(),
            "TOTAL (SELESAI)".into(),
            format_ribuan(total_selesai),
            String::new(),
            String::new(),
            format!("{jml_selesai} trx"),
            format!("Batal: {jml_batal}"),
        ],
        bold: true,
        shaded: true,
    });

    let bytes = render_table_pdf(&PdfTable {
        title: "LAPORAN RIWAYAT TRANSAKSI",
        meta,
        extra_line: None,
        headers: &[
            "No. Struk",
            "Tanggal",
            "Total (Rp)",
            "Bayar (Rp)",
            "Kembalian (Rp)",
            "Status",
            "Ket. Batal",
        ],
        col_weights: &[1.7, 1.5, 1.1, 1.1, 1.1, 1.0, 2.0],
        col_aligns: &[
            Align::Left,
            Align::Left,
            Align::Right,
            Align::Right,
            Align::Right,
            Align::Center,
            Align::Left,
        ],
        rows,
    });
    write_pdf_file(path.as_ref(), &bytes)
}
