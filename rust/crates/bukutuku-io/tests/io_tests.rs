use std::io::Read;
use std::net::TcpListener;
use std::thread;
use std::time::{SystemTime, UNIX_EPOCH};

use bukutuku_core::report::build_profit_report;
use bukutuku_core::{
    CartItem, CashFlowSort, CashFlowTypeFilter, Database, StoreProfile, TransactionSort,
    TransactionStatusFilter,
};
use bukutuku_io::excel::{
    export_cash_flow_xlsx, export_sales_report_xlsx, export_stock_movement_xlsx,
    export_transactions_xlsx, report_filename, ReportMeta,
};
use bukutuku_io::pdf::{
    export_cash_flow_pdf, export_sales_report_pdf, export_stock_movement_pdf,
    export_transactions_pdf,
};
use bukutuku_io::printer::{parse_printer_port, print_receipt_tcp, print_test_tcp};
use bukutuku_io::updater::{
    build_update_result, parse_latest_release_tag, should_run_auto_check,
};
use chrono::NaiveDate;

fn temp_dir(label: &str) -> std::path::PathBuf {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_nanos();
    std::env::temp_dir().join(format!("bukutuku_io_{label}_{nanos}"))
}

#[test]
fn export_all_five_reports_xlsx_and_pdf() {
    let dir = temp_dir("exports");
    let mut db = Database::open_in_memory().unwrap();
    let (p1, _) = db
        .add_new_product("BRG-01", "Buku Tulis (A5)", "pcs", 3_000, 5_000, 10)
        .unwrap();
    let (p2, _) = db
        .add_new_product("KRT-01", "Kertas Rim", "rim", 50_000, 60_000, 3)
        .unwrap();
    let (ecer_id, _) = db
        .process_ecer(p2, 1, 500, 200, Some("Kertas Lembar"), "lembar")
        .unwrap();

    let cart = vec![
        CartItem::new(p1, "Buku Tulis (A5)", 5_000, 2),
        CartItem::new(ecer_id, "Kertas Lembar", 200, 10),
    ];
    db.save_transaction(&cart, 12_000, 20_000, None).unwrap();
    db.add_cash_flow("keluar", "Operasional", "Listrik \\ Air", 1_500)
        .unwrap();
    db.write_off_stock(p1, 1, "Rusak").unwrap();

    let today = chrono::Local::now().format("%Y-%m-%d").to_string();
    let meta = ReportMeta::new("TOKO UJI", format!("{today} s/d {today}"), &today, &today);

    let profit = build_profit_report(&db, &today, &today).unwrap();
    let mov_reg = db.get_stock_movement_report(&today, &today, false).unwrap();
    let mov_ecer = db.get_stock_movement_report(&today, &today, true).unwrap();
    let cash = db
        .get_cash_summary_and_logs(CashFlowTypeFilter::Semua, "", CashFlowSort::Terbaru)
        .unwrap();
    let trx = db
        .get_transactions(
            TransactionStatusFilter::Semua,
            "",
            TransactionSort::Terbaru,
            Some(&today),
            Some(&today),
        )
        .unwrap();

    let xlsx_files = [
        (
            dir.join(report_filename("Laporan_Penjualan", &today, &today, "xlsx")),
            export_sales_report_xlsx(
                dir.join(report_filename("Laporan_Penjualan", &today, &today, "xlsx")),
                &meta,
                &profit,
            ),
        ),
        (
            dir.join(report_filename("Laporan_Stok", &today, &today, "xlsx")),
            export_stock_movement_xlsx(
                dir.join(report_filename("Laporan_Stok", &today, &today, "xlsx")),
                &meta,
                &mov_reg,
                false,
            ),
        ),
        (
            dir.join(report_filename("Laporan_Stok_Ecer", &today, &today, "xlsx")),
            export_stock_movement_xlsx(
                dir.join(report_filename("Laporan_Stok_Ecer", &today, &today, "xlsx")),
                &meta,
                &mov_ecer,
                true,
            ),
        ),
        (
            dir.join(report_filename("Laporan_Kas", &today, &today, "xlsx")),
            export_cash_flow_xlsx(
                dir.join(report_filename("Laporan_Kas", &today, &today, "xlsx")),
                &meta,
                &cash.logs,
            ),
        ),
        (
            dir.join(report_filename("Laporan_Riwayat", &today, &today, "xlsx")),
            export_transactions_xlsx(
                dir.join(report_filename("Laporan_Riwayat", &today, &today, "xlsx")),
                &meta,
                &trx,
            ),
        ),
    ];

    for (path, res) in xlsx_files {
        res.unwrap();
        let bytes = std::fs::read(&path).unwrap();
        // XLSX adalah arsip ZIP yang selalu diawali magic bytes PK\x03\x04
        assert!(bytes.starts_with(b"PK\x03\x04"), "Invalid XLSX: {path:?}");
        assert!(bytes.len() > 1_000, "XLSX unexpectedly small: {path:?}");
    }

    let pdf_files = [
        (
            dir.join(report_filename("Laporan_Penjualan", &today, &today, "pdf")),
            export_sales_report_pdf(
                dir.join(report_filename("Laporan_Penjualan", &today, &today, "pdf")),
                &meta,
                &profit,
            ),
        ),
        (
            dir.join(report_filename("Laporan_Stok", &today, &today, "pdf")),
            export_stock_movement_pdf(
                dir.join(report_filename("Laporan_Stok", &today, &today, "pdf")),
                &meta,
                &mov_reg,
                false,
            ),
        ),
        (
            dir.join(report_filename("Laporan_Stok_Ecer", &today, &today, "pdf")),
            export_stock_movement_pdf(
                dir.join(report_filename("Laporan_Stok_Ecer", &today, &today, "pdf")),
                &meta,
                &mov_ecer,
                true,
            ),
        ),
        (
            dir.join(report_filename("Laporan_Kas", &today, &today, "pdf")),
            export_cash_flow_pdf(
                dir.join(report_filename("Laporan_Kas", &today, &today, "pdf")),
                &meta,
                &cash.logs,
            ),
        ),
        (
            dir.join(report_filename("Laporan_Riwayat", &today, &today, "pdf")),
            export_transactions_pdf(
                dir.join(report_filename("Laporan_Riwayat", &today, &today, "pdf")),
                &meta,
                &trx,
            ),
        ),
    ];

    for (path, res) in pdf_files {
        res.unwrap();
        let bytes = std::fs::read(&path).unwrap();
        assert!(bytes.starts_with(b"%PDF-1.4"), "Invalid PDF header: {path:?}");
        let tail = String::from_utf8_lossy(&bytes[bytes.len() - 16..]);
        assert!(tail.contains("%%EOF"), "Missing PDF EOF: {path:?}");
    }

    let _ = std::fs::remove_dir_all(dir);
}

#[test]
fn pdf_paginates_long_tables() {
    let dir = temp_dir("pdf_pages");
    let meta = ReportMeta::new("TOKO BESAR", "2026-12-01 s/d 2026-12-26", "2026-12-01", "2026-12-26");
    let logs: Vec<_> = (1..=65)
        .map(|i| bukutuku_core::CashFlowLog {
            id: i,
            tanggal: "2026-12-26 10:00:00".into(),
            tipe: if i % 2 == 0 { "masuk".into() } else { "keluar".into() },
            kategori: "Operasional".into(),
            keterangan: format!("Baris transaksi #{i} (uji multi-halaman)"),
            nominal: i * 1_000,
        })
        .collect();

    let path = dir.join("multi.pdf");
    export_cash_flow_pdf(&path, &meta, &logs).unwrap();
    let content = String::from_utf8_lossy(&std::fs::read(&path).unwrap()).into_owned();
    assert!(content.contains("/Count 3"), "Expected 3 pages in PDF");
    assert!(content.contains("Halaman 1 / 3"));
    assert!(content.contains("Halaman 3 / 3"));

    let _ = std::fs::remove_dir_all(dir);
}

#[test]
fn tcp_thermal_printer_loopback() {
    assert_eq!(parse_printer_port(""), 9100);
    assert_eq!(parse_printer_port("abc"), 9100);
    assert_eq!(parse_printer_port("9101"), 9101);

    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let port = listener.local_addr().unwrap().port();

    let handle = thread::spawn(move || {
        let mut received = Vec::new();
        for _ in 0..2 {
            let (mut stream, _) = listener.accept().unwrap();
            let mut buf = Vec::new();
            stream.read_to_end(&mut buf).unwrap();
            received.push(buf);
        }
        received
    });

    let profile = StoreProfile::default();
    let items = vec![CartItem::new(1, "Kopi", 4_000, 2)];
    let msg = print_receipt_tcp(
        "127.0.0.1",
        port,
        &profile,
        "INV-TEST-1",
        &items,
        8_000,
        10_000,
        2_000,
        "2026-12-26 19:00:00",
        Some("Budi"),
        None,
    )
    .unwrap();
    assert!(msg.contains("127.0.0.1"));

    let test_msg = print_test_tcp("TOKO SERBA ADA", "127.0.0.1", port, 58).unwrap();
    assert!(test_msg.contains("Test print terkirim"));

    let received = handle.join().unwrap();
    assert!(received[0].starts_with(b"\x1b\x40"));
    assert!(received[0].ends_with(b"\x1d\x56\x00"));
    assert!(String::from_utf8_lossy(&received[0]).contains("INV-TEST-1"));
    assert!(String::from_utf8_lossy(&received[1]).contains("TEST PRINT"));
}

#[test]
fn updater_parse_and_weekly_schedule() {
    let tag = parse_latest_release_tag(r#"{"tag_name": " v0.2.0 ", "draft": false}"#)
        .unwrap()
        .unwrap();
    assert_eq!(tag, "v0.2.0");

    let empty = parse_latest_release_tag(r#"{"tag_name": ""}"#).unwrap();
    assert_eq!(empty, None);

    let res_newer = build_update_result("0.1.2", "v0.2.0".into());
    assert!(res_newer.is_update_available);

    let res_same = build_update_result("0.1.2", "v0.1.2".into());
    assert!(!res_same.is_update_available);

    let today = NaiveDate::from_ymd_opt(2026, 12, 26).unwrap();
    assert!(should_run_auto_check("", today));
    assert!(should_run_auto_check("invalid-date", today));
    assert!(!should_run_auto_check("2026-12-25", today));
    assert!(!should_run_auto_check("2026-12-20", today));
    assert!(should_run_auto_check("2026-12-19", today));
}
