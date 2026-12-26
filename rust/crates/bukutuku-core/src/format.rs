//! Utilitas pemformatan nominal, nomor WhatsApp, dan perbandingan versi.
//! Cerminan fungsi murni di `utils.py` dan `view_kasir.py`.

/// Memformat angka integer dengan pemisah ribuan koma (`,`), misalnya `50000` -> `"50,000"`.
/// Menangani angka negatif dengan tanda `-` di depan (`-50000` -> `"-50,000"`).
pub fn format_ribuan(value: i64) -> String {
    let negative = value < 0;
    let digits = value.unsigned_abs().to_string();
    let len = digits.len();
    let mut out = String::with_capacity(len + len / 3 + usize::from(negative));
    if negative {
        out.push('-');
    }
    for (i, ch) in digits.chars().enumerate() {
        if i > 0 && (len - i) % 3 == 0 {
            out.push(',');
        }
        out.push(ch);
    }
    out
}

/// Memformat nominal ke gaya BukuTuku: `"Rp 50,000"`.
pub fn format_rupiah(value: i64) -> String {
    format!("Rp {}", format_ribuan(value))
}

/// Memformat input teks uang secara otomatis dengan tanda koma ribuan.
/// Setara dengan `format_ribuan_on_change` di `utils.py`.
pub fn format_ribuan_input(raw: &str) -> String {
    let digits: String = raw.chars().filter(|c| c.is_ascii_digit()).collect();
    if digits.is_empty() {
        return String::new();
    }
    match digits.parse::<u64>() {
        Ok(n) => format_ribuan_u64(n),
        Err(_) => {
            // Untuk input sangat panjang yang melewati u64, tetap kelompokkan digit
            let trimmed = digits.trim_start_matches('0');
            if trimmed.is_empty() {
                return "0".to_string();
            }
            let len = trimmed.len();
            let mut out = String::with_capacity(len + len / 3);
            for (i, ch) in trimmed.chars().enumerate() {
                if i > 0 && (len - i) % 3 == 0 {
                    out.push(',');
                }
                out.push(ch);
            }
            out
        }
    }
}

fn format_ribuan_u64(value: u64) -> String {
    let digits = value.to_string();
    let len = digits.len();
    let mut out = String::with_capacity(len + len / 3);
    for (i, ch) in digits.chars().enumerate() {
        if i > 0 && (len - i) % 3 == 0 {
            out.push(',');
        }
        out.push(ch);
    }
    out
}

/// Mengubah teks berformat `'50,000'` atau `'Rp 50.000'` menjadi integer `50000`.
/// Setara dengan `parse_nominal` di `utils.py`.
pub fn parse_nominal(text: &str) -> i64 {
    let digits: String = text.chars().filter(|c| c.is_ascii_digit()).collect();
    if digits.is_empty() {
        return 0;
    }
    digits.parse::<i64>().unwrap_or(0)
}

/// Menormalkan nomor WhatsApp Indonesia: buang non-digit, ubah awalan `0` menjadi `62`.
/// Setara dengan `_bersihkan_wa` di `view_kasir.py`.
pub fn normalize_wa(nomor: &str) -> String {
    let digits: String = nomor.chars().filter(|c| c.is_ascii_digit()).collect();
    if let Some(rest) = digits.strip_prefix('0') {
        format!("62{rest}")
    } else {
        digits
    }
}

/// Encode teks untuk query URL (mirip `urllib.parse.quote` untuk teks UTF-8).
pub fn percent_encode_utf8(input: &str) -> String {
    let mut out = String::with_capacity(input.len() * 2);
    for b in input.bytes() {
        match b {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => {
                out.push(b as char);
            }
            _ => {
                out.push('%');
                out.push(hex_upper(b >> 4));
                out.push(hex_upper(b & 0x0F));
            }
        }
    }
    out
}

fn hex_upper(n: u8) -> char {
    match n {
        0..=9 => (b'0' + n) as char,
        10..=15 => (b'A' + (n - 10)) as char,
        _ => unreachable!(),
    }
}

/// Menyusun tautan `https://wa.me/{nomor}?text=...`.
pub fn build_whatsapp_url(nomor: &str, pesan: &str) -> String {
    let clean = normalize_wa(nomor);
    let encoded = percent_encode_utf8(pesan);
    format!("https://wa.me/{clean}?text={encoded}")
}

/// Membandingkan dua nomor versi (boleh berawalan `'v'` atau `'V'`).
/// Mengembalikan `1` bila `a > b`, `-1` bila `a < b`, `0` bila sama.
/// Setara dengan `bandingkan_versi` di `utils.py`.
pub fn compare_versions(a: &str, b: &str) -> i8 {
    let mut sa = parse_version_segments(a);
    let mut sb = parse_version_segments(b);
    let max_len = sa.len().max(sb.len());
    sa.resize(max_len, 0);
    sb.resize(max_len, 0);
    match sa.cmp(&sb) {
        std::cmp::Ordering::Greater => 1,
        std::cmp::Ordering::Less => -1,
        std::cmp::Ordering::Equal => 0,
    }
}

fn parse_version_segments(v: &str) -> Vec<u64> {
    let cleaned = v.trim().trim_start_matches(['v', 'V']);
    cleaned
        .split('.')
        .map(|part| {
            let digits: String = part.chars().filter(|c| c.is_ascii_digit()).collect();
            if digits.is_empty() {
                0
            } else {
                digits.parse::<u64>().unwrap_or(0)
            }
        })
        .collect()
}

/// Meratakan teks ke tengah dengan lebar tertentu (setara `str.center(width)` di Python).
pub(crate) fn center_text(text: &str, width: usize) -> String {
    let len = text.chars().count();
    if len >= width {
        return text.to_string();
    }
    let total_pad = width - len;
    // Aturan str.center() CPython: marg = n - len; left = marg // 2 + (marg & n & 1)
    let py_left = (total_pad / 2) + (total_pad & width & 1);
    let py_right = total_pad - py_left;
    let mut out = String::with_capacity(text.len() + total_pad);
    for _ in 0..py_left {
        out.push(' ');
    }
    out.push_str(text);
    for _ in 0..py_right {
        out.push(' ');
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_format_ribuan() {
        assert_eq!(format_ribuan(0), "0");
        assert_eq!(format_ribuan(999), "999");
        assert_eq!(format_ribuan(1_000), "1,000");
        assert_eq!(format_ribuan(50_000), "50,000");
        assert_eq!(format_ribuan(1_234_567), "1,234,567");
        assert_eq!(format_ribuan(-25_000), "-25,000");
        assert_eq!(format_rupiah(15_000), "Rp 15,000");
    }

    #[test]
    fn test_format_ribuan_input_and_parse() {
        assert_eq!(format_ribuan_input(""), "");
        assert_eq!(format_ribuan_input("abc"), "");
        assert_eq!(format_ribuan_input("50000"), "50,000");
        assert_eq!(format_ribuan_input("Rp 12.500"), "12,500");
        assert_eq!(parse_nominal("50,000"), 50_000);
        assert_eq!(parse_nominal("Rp 1.250"), 1_250);
        assert_eq!(parse_nominal(""), 0);
    }

    #[test]
    fn test_normalize_wa_and_url() {
        assert_eq!(normalize_wa("0812-3456-7890"), "6281234567890");
        assert_eq!(normalize_wa("+62 812 3456"), "628123456");
        assert_eq!(normalize_wa("81234"), "81234");
        let url = build_whatsapp_url("08123456789", "Halo Budi!");
        assert_eq!(url, "https://wa.me/628123456789?text=Halo%20Budi%21");
    }

    #[test]
    fn test_compare_versions() {
        assert_eq!(compare_versions("v0.1.2", "0.1.1"), 1);
        assert_eq!(compare_versions("0.1.2", "v0.1.2"), 0);
        assert_eq!(compare_versions("0.1.1", "0.1.2"), -1);
        assert_eq!(compare_versions("1.0", "1.0.0"), 0);
        assert_eq!(compare_versions("0.2.0-beta", "0.1.9"), 1);
    }
}
