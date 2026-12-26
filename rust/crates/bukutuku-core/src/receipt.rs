//! Penyusunan nota thermal (58mm / 80mm), byte ESC/POS, test print, dan pesan WhatsApp.
//! Cerminan logika di `view_kasir.py`, `view_riwayat.py`, dan `view_pengaturan.py`.

use crate::format::{build_whatsapp_url, center_text, format_ribuan};
use crate::models::{CartItem, StoreProfile};

const ESC_INIT: &[u8] = b"\x1b\x40";
const GS_CUT_FULL: &[u8] = b"\x1d\x56\x00";

/// Menghitung lebar karakter baris printer berdasarkan ukuran kertas.
pub fn paper_width_chars(paper_mm: u16) -> usize {
    if paper_mm == 58 {
        32
    } else {
        48
    }
}

/// Menyusun teks nota transaksi polos (siap cetak ke thermal printer).
#[allow(clippy::too_many_arguments)]
pub fn format_receipt_text(
    profile: &StoreProfile,
    no_struk: &str,
    items: &[CartItem],
    total: i64,
    bayar: i64,
    kembalian: i64,
    waktu_str: &str,
    customer_name: Option<&str>,
    customer_wa: Option<&str>,
    status: Option<&str>,
    include_printer: bool,
) -> String {
    let lebar = paper_width_chars(profile.printer_paper_mm);
    let separator = "-".repeat(lebar);
    let nama_cust = customer_name
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("Umum");
    let wa_cust = customer_wa.map(str::trim).unwrap_or("");

    let mut lines = vec![center_text(&profile.store_name, lebar)];
    if !profile.store_address.is_empty() {
        lines.push(center_text(&profile.store_address, lebar));
    }
    if !profile.store_phone.is_empty() {
        lines.push(center_text(&format!("Telp: {}", profile.store_phone), lebar));
    }

    lines.push(separator.clone());
    lines.push(format!("No. Struk : {no_struk}"));
    lines.push(format!("Waktu     : {waktu_str}"));
    if let Some(st) = status {
        lines.push(format!("Status    : {st}"));
    } else {
        lines.push(format!("Pelanggan : {nama_cust}"));
        if !wa_cust.is_empty() {
            lines.push(format!("WA        : {wa_cust}"));
        }
    }
    if include_printer && !profile.printer_name.is_empty() {
        lines.push(format!("Printer   : {}", profile.printer_name));
    }
    lines.push(separator.clone());

    for it in items {
        lines.push(it.nama.clone());
        let kiri = format!("  {} x {}", it.qty, format_ribuan(it.harga));
        let kanan = format_ribuan(it.subtotal);
        let spasi = lebar
            .saturating_sub(kiri.chars().count() + kanan.chars().count())
            .max(1);
        lines.push(format!("{kiri}{}{kanan}", " ".repeat(spasi)));
    }

    lines.push(separator.clone());
    for (label, val) in [("TOTAL", total), ("BAYAR", bayar), ("KEMBALI", kembalian)] {
        let kanan = format!("Rp {}", format_ribuan(val));
        let spasi = lebar
            .saturating_sub(label.len() + kanan.chars().count())
            .max(1);
        lines.push(format!("{label}{}{kanan}", " ".repeat(spasi)));
    }

    lines.push(separator);
    lines.push(center_text("Terima Kasih Atas Kunjungan Anda", lebar));
    lines.push(String::new());
    lines.join("\n")
}

/// Menyusun payload biner ESC/POS untuk dikirim via Bluetooth SPP / TCP port 9100 / spooler.
#[allow(clippy::too_many_arguments)]
pub fn build_escpos_receipt(
    profile: &StoreProfile,
    no_struk: &str,
    items: &[CartItem],
    total: i64,
    bayar: i64,
    kembalian: i64,
    waktu_str: &str,
    customer_name: Option<&str>,
    customer_wa: Option<&str>,
) -> Vec<u8> {
    let text = format_receipt_text(
        profile,
        no_struk,
        items,
        total,
        bayar,
        kembalian,
        waktu_str,
        customer_name,
        customer_wa,
        None,
        true,
    );
    let mut payload = Vec::with_capacity(text.len() + 16);
    payload.extend_from_slice(ESC_INIT);
    payload.extend_from_slice(text.as_bytes());
    payload.extend_from_slice(b"\n\n\n");
    payload.extend_from_slice(GS_CUT_FULL);
    payload
}

/// Menyusun teks dan payload ESC/POS untuk fitur Test Print di Pengaturan.
pub fn format_test_print_text(
    store_name: &str,
    paper_mm: u16,
    mode: &str,
    mac: &str,
    name: &str,
    ip: &str,
) -> String {
    let lebar = paper_width_chars(paper_mm);
    let sep = "-".repeat(lebar);
    let printer = if !name.is_empty() {
        name
    } else if !mac.is_empty() {
        mac
    } else if !ip.is_empty() {
        ip
    } else {
        "-"
    };
    format!(
        "{}\n{}\n{sep}\nMode   : {}\nKertas : {paper_mm} mm\nPrinter: {printer}\n{sep}\n\n\n",
        center_text(store_name, lebar),
        center_text("TEST PRINT", lebar),
        mode.to_uppercase(),
    )
}

pub fn build_escpos_test_print(
    store_name: &str,
    paper_mm: u16,
    mode: &str,
    mac: &str,
    name: &str,
    ip: &str,
) -> Vec<u8> {
    let text = format_test_print_text(store_name, paper_mm, mode, mac, name, ip);
    let mut payload = Vec::with_capacity(text.len() + 8);
    payload.extend_from_slice(ESC_INIT);
    payload.extend_from_slice(text.as_bytes());
    payload.extend_from_slice(GS_CUT_FULL);
    payload
}

/// Menyusun teks nota untuk dikirim melalui WhatsApp.
/// Setara dengan `_susun_pesan_wa` di `view_kasir.py`.
#[allow(clippy::too_many_arguments)]
pub fn format_whatsapp_receipt(
    profile: &StoreProfile,
    no_struk: &str,
    items: &[CartItem],
    total: i64,
    bayar: i64,
    kembalian: i64,
    waktu_str: &str,
    customer_name: Option<&str>,
) -> String {
    let nama_cust = customer_name
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("Pelanggan");

    let mut lines = vec![format!("*{}*", profile.store_name)];
    if !profile.store_address.is_empty() {
        lines.push(profile.store_address.clone());
    }
    if !profile.store_phone.is_empty() {
        lines.push(format!("Telp: {}", profile.store_phone));
    }

    lines.push(String::new());
    lines.push(format!("Halo *{nama_cust}*, berikut nota belanja Anda:"));
    lines.push(format!("No. Struk: `{no_struk}`"));
    lines.push(format!("Waktu: {waktu_str}"));
    lines.push("--------------------------------".to_string());

    for it in items {
        lines.push(format!("• {}", it.nama));
        lines.push(format!(
            "  {} x Rp {} = Rp {}",
            it.qty,
            format_ribuan(it.harga),
            format_ribuan(it.subtotal),
        ));
    }

    lines.push("--------------------------------".to_string());
    lines.push(format!("*TOTAL: Rp {}*", format_ribuan(total)));
    lines.push(format!("Bayar: Rp {}", format_ribuan(bayar)));
    lines.push(format!("Kembali: Rp {}", format_ribuan(kembalian)));
    lines.push(String::new());
    lines.push("Terima kasih atas kunjungan Anda.".to_string());
    lines.join("\n")
}

/// Menyusun tautan `https://wa.me/...` berisi nota belanja lengkap.
#[allow(clippy::too_many_arguments)]
pub fn build_whatsapp_receipt_url(
    profile: &StoreProfile,
    phone_wa: &str,
    no_struk: &str,
    items: &[CartItem],
    total: i64,
    bayar: i64,
    kembalian: i64,
    waktu_str: &str,
    customer_name: Option<&str>,
) -> String {
    let pesan = format_whatsapp_receipt(
        profile,
        no_struk,
        items,
        total,
        bayar,
        kembalian,
        waktu_str,
        customer_name,
    );
    build_whatsapp_url(phone_wa, &pesan)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_receipt_and_escpos_layout() {
        let profile = StoreProfile {
            store_name: "TOKO JAYA".into(),
            store_address: "Jl. Mawar 1".into(),
            store_phone: "08123".into(),
            printer_name: "RPP02N".into(),
            printer_paper_mm: 58,
        };
        let items = vec![CartItem::new(1, "Buku Tulis", 5_000, 3)];
        let payload = build_escpos_receipt(
            &profile,
            "INV-20261226-101500",
            &items,
            15_000,
            20_000,
            5_000,
            "2026-12-26 10:15:00",
            Some("Budi"),
            Some("0812999"),
        );
        assert!(payload.starts_with(ESC_INIT));
        assert!(payload.ends_with(GS_CUT_FULL));

        let body = String::from_utf8_lossy(&payload[2..payload.len() - 6]);
        assert!(body.contains("TOKO JAYA"));
        assert!(body.contains("INV-20261226-101500"));
        assert!(body.contains("  3 x 5,000               15,000"));
        assert!(body.contains("TOTAL                  Rp 15,000"));
        assert!(body.contains("KEMBALI                 Rp 5,000"));
    }

    #[test]
    fn test_whatsapp_receipt() {
        let profile = StoreProfile::default();
        let items = vec![CartItem::new(1, "Pensil", 2_000, 2)];
        let msg = format_whatsapp_receipt(
            &profile,
            "INV-1",
            &items,
            4_000,
            5_000,
            1_000,
            "2026-12-26 12:00:00",
            Some("Sari"),
        );
        assert!(msg.contains("*TOKO SERBA ADA*"));
        assert!(msg.contains("Halo *Sari*"));
        assert!(msg.contains("• Pensil"));
        assert!(msg.contains("*TOTAL: Rp 4,000*"));
    }
}
