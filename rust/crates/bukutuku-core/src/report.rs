//! Perhitungan laporan penjualan diperkaya (HPP, laba kotor, laba bersih, dan margin).
//! Cerminan logika `_enrich_sales_items` dan `_update_laba_card` di `view_laporan.py`.

use crate::db::Database;
use crate::error::Result;

/// Baris laporan penjualan lengkap dengan HPP dan laba kotor.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct EnrichedSalesItem {
    pub product_id: i64,
    pub nama_tampil: String,
    pub satuan: String,
    pub harga_jual: i64,
    pub harga_beli: i64,
    pub qty: i64,
    pub subtotal: i64,
    pub hpp: i64,
    pub laba_kotor: i64,
}

/// Ringkasan laporan penjualan & laba-rugi pada suatu rentang tanggal.
#[derive(Debug, Clone, PartialEq)]
pub struct ProfitReport {
    pub jumlah_transaksi: i64,
    pub total_qty: i64,
    pub total_penjualan: i64,
    pub total_hpp: i64,
    pub laba_kotor: i64,
    pub biaya_operasional: i64,
    pub nilai_write_off: i64,
    pub laba_bersih: i64,
    pub margin_kotor_persen: f64,
    pub margin_bersih_persen: f64,
    pub items: Vec<EnrichedSalesItem>,
}

/// Menghitung laporan penjualan lengkap (omzet, HPP, laba kotor, operasional, write-off, laba bersih).
pub fn build_profit_report(db: &Database, start_date: &str, end_date: &str) -> Result<ProfitReport> {
    let sales = db.get_sales_report(start_date, end_date)?;
    let biaya_operasional = db.get_operational_expense(start_date, end_date)?;
    let nilai_write_off = db.get_write_off_value(start_date, end_date)?;

    let mut total_hpp = 0_i64;
    let mut laba_kotor = 0_i64;
    let mut items = Vec::with_capacity(sales.items.len());

    for row in sales.items {
        let harga_beli = db.get_product_buy_price(row.product_id)?;
        let hpp = harga_beli * row.total_qty;
        let laba = row.total_subtotal - hpp;
        total_hpp += hpp;
        laba_kotor += laba;
        items.push(EnrichedSalesItem {
            product_id: row.product_id,
            nama_tampil: row.nama_tampil,
            satuan: row.satuan,
            harga_jual: row.harga_satuan,
            harga_beli,
            qty: row.total_qty,
            subtotal: row.total_subtotal,
            hpp,
            laba_kotor: laba,
        });
    }

    let laba_bersih = laba_kotor - biaya_operasional - nilai_write_off;
    let margin_kotor_persen = if sales.total_penjualan > 0 {
        (laba_kotor as f64 / sales.total_penjualan as f64) * 100.0
    } else {
        0.0
    };
    let margin_bersih_persen = if sales.total_penjualan > 0 {
        (laba_bersih as f64 / sales.total_penjualan as f64) * 100.0
    } else {
        0.0
    };

    Ok(ProfitReport {
        jumlah_transaksi: sales.jumlah_transaksi,
        total_qty: sales.total_qty,
        total_penjualan: sales.total_penjualan,
        total_hpp,
        laba_kotor,
        biaya_operasional,
        nilai_write_off,
        laba_bersih,
        margin_kotor_persen,
        margin_bersih_persen,
        items,
    })
}
