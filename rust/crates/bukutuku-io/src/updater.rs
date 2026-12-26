//! Pengecekan pembaruan otomatis mingguan terhadap GitHub Releases API.
//! Cerminan `ambil_tag_rilis_terbaru` di `utils.py` dan `cek_pembaruan_otomatis` di `view_pengaturan.py`.

use std::time::Duration;

use bukutuku_core::format::compare_versions;
use bukutuku_core::{Database, APP_VERSION, DOWNLOAD_PAGE_URL, LATEST_RELEASE_API_URL};
use chrono::{Local, NaiveDate};
use serde::Deserialize;

use crate::error::{IoError, Result};

/// Kunci tabel `settings` untuk menyimpan tanggal cek pembaruan terakhir (`YYYY-MM-DD`).
pub const LAST_UPDATE_CHECK_KEY: &str = "terakhir_cek_pembaruan";

/// Interval cek pembaruan otomatis (hari).
pub const AUTO_CHECK_INTERVAL_DAYS: i64 = 7;

/// Hasil pengecekan pembaruan aplikasi.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct UpdateCheckResult {
    pub current_version: String,
    pub latest_tag: String,
    pub is_update_available: bool,
    pub download_url: String,
}

#[derive(Debug, Deserialize)]
struct GithubRelease {
    #[serde(default)]
    tag_name: String,
}

/// Mengekstrak `tag_name` dari JSON respons `/releases/latest` GitHub.
/// Dipisahkan agar mudah diuji tanpa akses jaringan.
pub fn parse_latest_release_tag(json_body: &str) -> Result<Option<String>> {
    let parsed: GithubRelease = serde_json::from_str(json_body)?;
    let tag = parsed.tag_name.trim().to_string();
    if tag.is_empty() {
        Ok(None)
    } else {
        Ok(Some(tag))
    }
}

/// Mengambil `tag_name` rilis terbaru dari API GitHub Releases (timeout default 8 detik).
pub fn fetch_latest_release_tag(api_url: &str, timeout: Duration) -> Result<Option<String>> {
    let resp = ureq::get(api_url)
        .timeout(timeout)
        .set("User-Agent", "BukuTuku")
        .set("Accept", "application/vnd.github+json")
        .call()
        .map_err(|e| IoError::Http(e.to_string()))?;

    let body = resp
        .into_string()
        .map_err(|e| IoError::Http(e.to_string()))?;
    parse_latest_release_tag(&body)
}

/// Memeriksa pembaruan secara manual (selalu melakukan permintaan HTTP).
pub fn check_for_update_manual(current_version: &str, timeout: Duration) -> Result<Option<UpdateCheckResult>> {
    let Some(latest_tag) = fetch_latest_release_tag(LATEST_RELEASE_API_URL, timeout)? else {
        return Ok(None);
    };
    Ok(Some(build_update_result(current_version, latest_tag)))
}

/// Menentukan apakah pengecekan otomatis mingguan perlu dijalankan pada `today`.
pub fn should_run_auto_check(last_check_date: &str, today: NaiveDate) -> bool {
    let trimmed = last_check_date.trim();
    if trimmed.is_empty() {
        return true;
    }
    match NaiveDate::parse_from_str(trimmed, "%Y-%m-%d") {
        Ok(last) => (today - last).num_days() >= AUTO_CHECK_INTERVAL_DAYS,
        Err(_) => true,
    }
}

/// Memeriksa pembaruan otomatis mingguan.
/// Mengembalikan `Ok(None)` bila belum lewat 7 hari atau tidak ada tag.
/// Hanya memperbarui `terakhir_cek_pembaruan` di database bila permintaan HTTP berhasil.
pub fn check_for_update_if_due(
    db: &Database,
    current_version: &str,
    timeout: Duration,
) -> Result<Option<UpdateCheckResult>> {
    let today = Local::now().date_naive();
    let last = db.get_setting(LAST_UPDATE_CHECK_KEY, "")?;
    if !should_run_auto_check(&last, today) {
        return Ok(None);
    }

    let Some(latest_tag) = fetch_latest_release_tag(LATEST_RELEASE_API_URL, timeout)? else {
        return Ok(None);
    };

    db.set_setting(LAST_UPDATE_CHECK_KEY, &today.format("%Y-%m-%d").to_string())?;
    Ok(Some(build_update_result(current_version, latest_tag)))
}

/// Helper untuk membangun hasil perbandingan terhadap `APP_VERSION`.
pub fn build_update_result(current_version: &str, latest_tag: String) -> UpdateCheckResult {
    let is_update_available = compare_versions(&latest_tag, current_version) > 0;
    UpdateCheckResult {
        current_version: current_version.to_string(),
        latest_tag,
        is_update_available,
        download_url: DOWNLOAD_PAGE_URL.to_string(),
    }
}

/// Versi default BukuTuku untuk pengecekan cepat.
pub fn default_current_version() -> &'static str {
    APP_VERSION
}
