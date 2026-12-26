//! Tipe data aplikasi (dipakai UI Slint dan lapisan database).

/// Satu baris keranjang belanja di Kasir.
#[derive(Debug, Clone, Default)]
pub struct CartItem {
    pub product_id: i64,
    pub nama: String,
    pub harga: i64,
    pub qty: i64,
}

impl CartItem {
    pub fn subtotal(&self) -> i64 {
        self.harga * self.qty
    }
}

/// Format angka rupiah tanpa "Rp" (mis. 15000 -> "15.000").
/// Dipakai untuk label harga di UI.
pub fn format_rupiah(n: i64) -> String {
    let neg = n < 0;
    let s = n.abs().to_string();
    let mut out = String::new();
    for (i, c) in s.chars().rev().enumerate() {
        if i > 0 && i % 3 == 0 {
            out.push('.');
        }
        out.push(c);
    }
    let mut out: String = out.chars().rev().collect();
    if neg {
        out.insert(0, '-');
    }
    out
}

/// Ambil angka dari teks input (huruf dan pemisah diabaikan).
/// "15.000" -> 15000, "" -> 0.
pub fn parse_rupiah(text: &str) -> i64 {
    let digits: String = text.chars().filter(|c| c.is_ascii_digit()).collect();
    digits.parse().unwrap_or(0)
}
