//! Klien cetak thermal raw ESC/POS melalui jaringan TCP/Wi-Fi (`IP:Port`).
//! Cerminan `_kirim_raw_tcp_printer` di `view_kasir.py` dan `_test_print_payload` di `view_pengaturan.py`.

use std::io::Write;
use std::net::{TcpStream, ToSocketAddrs};
use std::time::Duration;

use bukutuku_core::receipt::{build_escpos_receipt, build_escpos_test_print};
use bukutuku_core::{CartItem, StoreProfile};

use crate::error::{IoError, Result};

/// Port standar printer thermal ESC/POS jaringan.
pub const DEFAULT_TCP_PRINTER_PORT: u16 = 9100;

/// Timeout koneksi & penulisan default (3 detik, sama dengan Python).
pub const DEFAULT_TCP_TIMEOUT: Duration = Duration::from_secs(3);

/// Mengirim payload ESC/POS mentah ke printer thermal TCP/Wi-Fi.
pub fn send_raw_tcp(ip: &str, port: u16, payload: &[u8], timeout: Duration) -> Result<()> {
    let trimmed_ip = ip.trim();
    if trimmed_ip.is_empty() {
        return Err(IoError::InvalidAddress(
            "IP printer TCP belum diisi.".to_string(),
        ));
    }
    if port == 0 {
        return Err(IoError::InvalidAddress(
            "Port printer TCP harus antara 1 dan 65535.".to_string(),
        ));
    }

    let addr_str = format!("{trimmed_ip}:{port}");
    let addr = addr_str
        .to_socket_addrs()
        .map_err(|e| IoError::InvalidAddress(format!("{addr_str}: {e}")))?
        .next()
        .ok_or_else(|| IoError::InvalidAddress(format!("Tidak bisa resolve {addr_str}")))?;

    let mut stream = TcpStream::connect_timeout(&addr, timeout)?;
    stream.set_write_timeout(Some(timeout))?;
    stream.write_all(payload)?;
    stream.flush()?;
    Ok(())
}

/// Mencetak nota transaksi ke printer TCP/Wi-Fi dan mengembalikan pesan status singkat.
#[allow(clippy::too_many_arguments)]
pub fn print_receipt_tcp(
    ip: &str,
    port: u16,
    profile: &StoreProfile,
    no_struk: &str,
    items: &[CartItem],
    total: i64,
    bayar: i64,
    kembalian: i64,
    waktu_str: &str,
    customer_name: Option<&str>,
    customer_wa: Option<&str>,
) -> Result<String> {
    let payload = build_escpos_receipt(
        profile,
        no_struk,
        items,
        total,
        bayar,
        kembalian,
        waktu_str,
        customer_name,
        customer_wa,
    );
    send_raw_tcp(ip, port, &payload, DEFAULT_TCP_TIMEOUT)?;
    Ok(format!("Nota tercetak ke printer {}:{port}.", ip.trim()))
}

/// Mengirim test print ESC/POS ke printer TCP/Wi-Fi.
pub fn print_test_tcp(store_name: &str, ip: &str, port: u16, paper_mm: u16) -> Result<String> {
    let trimmed_ip = ip.trim();
    let payload = build_escpos_test_print(store_name, paper_mm, "tcp", "", "", trimmed_ip);
    send_raw_tcp(trimmed_ip, port, &payload, DEFAULT_TCP_TIMEOUT)?;
    Ok(format!("Test print terkirim ke {trimmed_ip}:{port}."))
}

/// Mengubah string port (mis. `"9100"`) menjadi `u16`, fallback ke `9100` bila kosong/tidak valid.
pub fn parse_printer_port(raw: &str) -> u16 {
    raw.trim()
        .parse::<u16>()
        .ok()
        .filter(|&p| p > 0)
        .unwrap_or(DEFAULT_TCP_PRINTER_PORT)
}
