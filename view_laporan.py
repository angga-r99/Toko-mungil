import calendar
import os
from datetime import datetime
import flet as ft
import database
from utils import show_snack, buka_dialog, tutup_dialog, tanya_izin_publik
from view_riwayat import build_view_riwayat


def _get_laporan_dir() -> str:
    """Gunakan get_storage_dir('Laporan') jika tersedia, fallback ke folder Laporan lokal."""
    get_dir = getattr(database, "get_storage_dir", None)
    if callable(get_dir):
        try:
            path = get_dir("Laporan")
            if path:
                return os.path.abspath(path)
        except Exception:
            pass
    try:
        import utils as _utils
        u_fn = getattr(_utils, "get_storage_dir", None)
        if callable(u_fn):
            path = u_fn("Laporan")
            if path:
                return os.path.abspath(path)
    except Exception:
        pass
    return os.path.abspath("Laporan")


def _get_sqlite_conn():
    conn_fn = (
        getattr(database, "get_conn", None)
        or getattr(database, "get_connection", None)
        or getattr(database, "connect", None)
    )
    if callable(conn_fn):
        return conn_fn()
    return None


def _ambil_harga_beli(pid, harga_jual: int = 0) -> int:
    """Ambil harga beli asli dari tabel produk SQLite; kembalikan 0 jika belum tersedia."""
    conn = _get_sqlite_conn()
    if conn is not None:
        try:
            cur = conn.cursor()
            candidate_tables = ("products", "produk", "barang", "items")
            candidate_cols = ("buy_price", "harga_beli", "cost_price", "hpp")

            for table in candidate_tables:
                try:
                    cols_info = cur.execute(f"PRAGMA table_info({table})").fetchall()
                except Exception:
                    continue
                if not cols_info:
                    continue

                existing_cols = {c[1] for c in cols_info if len(c) > 1}
                matched_col = next((c for c in candidate_cols if c in existing_cols), None)
                if not matched_col:
                    continue

                id_col = (
                    "id"
                    if "id" in existing_cols
                    else ("product_id" if "product_id" in existing_cols else None)
                )
                if not id_col:
                    continue

                row = cur.execute(
                    f"SELECT {matched_col} FROM {table} WHERE {id_col} = ?",
                    (pid,),
                ).fetchone()
                if row and row[0] is not None:
                    return int(row[0])
        except Exception:
            pass
        finally:
            try:
                conn.close()
            except Exception:
                pass

    for fn_name in ("get_product_buy_price", "get_harga_beli", "get_buy_price"):
        fn = getattr(database, fn_name, None)
        if callable(fn):
            try:
                val = fn(pid)
                if val is not None:
                    return int(val)
            except Exception:
                pass

    return 0


def _enrich_sales_items(items):
    """Lengkapi setiap baris penjualan dengan harga_beli, total_beli (HPP), dan laba_kotor."""
    enriched = []
    total_beli = 0
    total_laba = 0
    for row in items or []:
        pid, nama, satuan, harga, qty, sub = row
        harga_int = int(harga or 0)
        qty_int = int(qty or 0)
        sub_int = int(sub or 0)
        harga_beli = _ambil_harga_beli(pid, harga_int)
        hpp = harga_beli * qty_int
        laba_kotor = sub_int - hpp
        total_beli += hpp
        total_laba += laba_kotor
        enriched.append(
            (pid, nama, satuan, harga_int, harga_beli, qty_int, sub_int, hpp, laba_kotor)
        )
    return enriched, total_beli, total_laba


def _ambil_pengeluaran_operasional(s_date: str, e_date: str) -> int:
    """Ambil total pengeluaran kas kategori 'Operasional' pada rentang tanggal."""
    for fn_name in ("get_operational_expense", "get_kas_operasional", "sum_kas_operasional"):
        fn = getattr(database, fn_name, None)
        if callable(fn):
            try:
                val = fn(s_date, e_date)
                if val is not None:
                    return int(val)
            except Exception:
                pass

    conn = _get_sqlite_conn()
    if conn is None:
        return 0

    try:
        cur = conn.cursor()
        candidate_tables = ("cash_flow", "kas", "arus_kas", "cash_ledger", "expenses")
        for table in candidate_tables:
            try:
                cols_info = cur.execute(f"PRAGMA table_info({table})").fetchall()
            except Exception:
                continue
            if not cols_info:
                continue

            cols = {c[1]: c[1] for c in cols_info if len(c) > 1}
            amount_col = next(
                (c for c in ("amount", "nominal", "jumlah", "nilai") if c in cols),
                None,
            )
            cat_col = next(
                (c for c in ("category", "kategori", "jenis_kategori", "tipe_kategori") if c in cols),
                None,
            )
            date_col = next(
                (c for c in ("tanggal", "date", "created_at", "waktu") if c in cols),
                None,
            )
            flow_col = next(
                (c for c in ("jenis", "type", "direction", "arus") if c in cols),
                None,
            )

            if not amount_col or not cat_col or not date_col:
                continue

            where = [f"LOWER(TRIM({cat_col})) = 'operasional'"]
            params = []

            if flow_col:
                where.append(f"LOWER(TRIM({flow_col})) IN ('keluar', 'out', 'expense', 'pengeluaran', 'kredit')")

            where.append(f"substr(CAST({date_col} AS TEXT), 1, 10) BETWEEN ? AND ?")
            params.extend([s_date, e_date])

            sql = f"SELECT COALESCE(SUM(ABS({amount_col})), 0) FROM {table} WHERE {' AND '.join(where)}"
            try:
                row = cur.execute(sql, params).fetchone()
                if row and row[0] is not None:
                    return int(row[0])
            except Exception:
                continue
    finally:
        try:
            conn.close()
        except Exception:
            pass

    return 0


def _ambil_nilai_write_off(s_date: str, e_date: str) -> int:
    """Ambil total nilai barang rusak / diputihkan (write-off) pada rentang tanggal."""
    for fn_name in ("get_write_off_value", "get_nilai_write_off", "get_stock_write_off_total"):
        fn = getattr(database, fn_name, None)
        if callable(fn):
            try:
                val = fn(s_date, e_date)
                if val is not None:
                    return int(val)
            except Exception:
                pass

    conn = _get_sqlite_conn()
    if conn is None:
        return 0

    try:
        cur = conn.cursor()

        # 1. Cek tabel khusus write-off / pemutihan stok bila ada
        wo_tables = ("write_off", "write_offs", "stock_write_off", "pemutihan_stok", "barang_rusak")
        for table in wo_tables:
            try:
                cols_info = cur.execute(f"PRAGMA table_info({table})").fetchall()
            except Exception:
                continue
            if not cols_info:
                continue

            cols = {c[1] for c in cols_info if len(c) > 1}
            date_col = next(
                (c for c in ("tanggal", "date", "created_at", "waktu") if c in cols),
                None,
            )
            if not date_col:
                continue

            if "total_nilai" in cols or "total_value" in cols or "nilai" in cols or "amount" in cols:
                val_col = next(
                    c for c in ("total_nilai", "total_value", "nilai", "amount") if c in cols
                )
                sql = (
                    f"SELECT COALESCE(SUM(ABS({val_col})), 0) FROM {table} "
                    f"WHERE substr(CAST({date_col} AS TEXT), 1, 10) BETWEEN ? AND ?"
                )
                try:
                    row = cur.execute(sql, (s_date, e_date)).fetchone()
                    if row and row[0] is not None:
                        return int(row[0])
                except Exception:
                    continue

            qty_col = next((c for c in ("qty", "jumlah", "quantity") if c in cols), None)
            cost_col = next(
                (c for c in ("harga_beli", "buy_price", "cost_price", "hpp") if c in cols),
                None,
            )
            if qty_col and cost_col:
                sql = (
                    f"SELECT COALESCE(SUM(ABS({qty_col}) * ABS({cost_col})), 0) FROM {table} "
                    f"WHERE substr(CAST({date_col} AS TEXT), 1, 10) BETWEEN ? AND ?"
                )
                try:
                    row = cur.execute(sql, (s_date, e_date)).fetchone()
                    if row and row[0] is not None:
                        return int(row[0])
                except Exception:
                    continue

        # 2. Fallback ke tabel mutasi stok / riwayat stok bila write-off dicatat sebagai tipe mutasi
        mut_tables = ("stock_movements", "mutasi_stok", "stok_mutasi", "inventory_logs")
        for table in mut_tables:
            try:
                cols_info = cur.execute(f"PRAGMA table_info({table})").fetchall()
            except Exception:
                continue
            if not cols_info:
                continue

            cols = {c[1] for c in cols_info if len(c) > 1}
            type_col = next((c for c in ("tipe", "jenis", "type", "reason", "alasan") if c in cols), None)
            date_col = next((c for c in ("tanggal", "date", "created_at", "waktu") if c in cols), None)
            qty_col = next((c for c in ("qty", "jumlah", "perubahan", "delta") if c in cols), None)
            if not type_col or not date_col or not qty_col:
                continue

            if "nilai" in cols or "total_nilai" in cols or "amount" in cols:
                val_col = next(c for c in ("total_nilai", "nilai", "amount") if c in cols)
                sql = (
                    f"SELECT COALESCE(SUM(ABS({val_col})), 0) FROM {table} "
                    f"WHERE LOWER(CAST({type_col} AS TEXT)) IN ('write_off', 'write-off', 'writeoff', 'rusak', 'pemutihan', 'afkir') "
                    f"AND substr(CAST({date_col} AS TEXT), 1, 10) BETWEEN ? AND ?"
                )
                try:
                    row = cur.execute(sql, (s_date, e_date)).fetchone()
                    if row and row[0] is not None:
                        return int(row[0])
                except Exception:
                    continue

            prod_table = next(
                (t for t in ("products", "produk", "barang", "items") if cur.execute(f"SELECT name FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone()),
                None,
            )
            pid_col = next((c for c in ("product_id", "produk_id", "barang_id", "item_id") if c in cols), None)
            if prod_table and pid_col:
                p_cols_info = cur.execute(f"PRAGMA table_info({prod_table})").fetchall()
                p_cols = {c[1] for c in p_cols_info if len(c) > 1}
                cost_col = next((c for c in ("buy_price", "harga_beli", "cost_price", "hpp") if c in p_cols), None)
                if cost_col and "id" in p_cols:
                    sql = (
                        f"SELECT COALESCE(SUM(ABS(m.{qty_col}) * COALESCE(p.{cost_col}, 0)), 0) "
                        f"FROM {table} m LEFT JOIN {prod_table} p ON p.id = m.{pid_col} "
                        f"WHERE LOWER(CAST(m.{type_col} AS TEXT)) IN ('write_off', 'write-off', 'writeoff', 'rusak', 'pemutihan', 'afkir') "
                        f"AND substr(CAST(m.{date_col} AS TEXT), 1, 10) BETWEEN ? AND ?"
                    )
                    try:
                        row = cur.execute(sql, (s_date, e_date)).fetchone()
                        if row and row[0] is not None:
                            return int(row[0])
                    except Exception:
                        continue
    finally:
        try:
            conn.close()
        except Exception:
            pass

    return 0


def build_view_laporan(page: ft.Page, on_data_changed=None):
    today_str = datetime.now().strftime("%Y-%m-%d")
    lap_mulai = ft.TextField(
        label="Dari (YYYY-MM-DD)",
        value=today_str,
        expand=True,
        bgcolor=ft.Colors.WHITE,
    )
    lap_akhir = ft.TextField(
        label="Sampai (YYYY-MM-DD)",
        value=today_str,
        expand=True,
        bgcolor=ft.Colors.WHITE,
    )
    lbl_ringkasan = ft.Text(
        "0 trx  |  0 item  |  Omzet: Rp 0  |  HPP: Rp 0",
        weight=ft.FontWeight.BOLD,
        color="#1F538D",
    )
    lbl_total_laba = ft.Text(
        "Laba Kotor: Rp 0",
        size=13,
        weight=ft.FontWeight.BOLD,
        color="#198754",
    )
    lbl_pengurang = ft.Text(
        "Operasional: Rp 0  |  Write-Off: Rp 0",
        size=12,
        color="#92400E",
    )
    lbl_laba_bersih = ft.Text(
        "Laba Bersih: Rp 0",
        size=14,
        weight=ft.FontWeight.BOLD,
        color="#1F538D",
    )
    card_total_laba = ft.Container(
        bgcolor="#F8FAFC",
        border_radius=10,
        padding=ft.Padding.symmetric(horizontal=12, vertical=10),
        border=ft.Border.all(1, "#CBD5E1"),
        content=ft.Column(
            spacing=4,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Row(
                            spacing=6,
                            controls=[
                                ft.Icon(ft.Icons.TRENDING_UP, color="#198754", size=18),
                                lbl_total_laba,
                            ],
                        ),
                        ft.Text("Margin Kotor: 0.0%", size=12, weight=ft.FontWeight.W_600, color="#065F46"),
                    ],
                ),
                lbl_pengurang,
                ft.Divider(height=4),
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Row(
                            spacing=6,
                            controls=[
                                ft.Icon(ft.Icons.ACCOUNT_BALANCE, color="#1F538D", size=18),
                                lbl_laba_bersih,
                            ],
                        ),
                        ft.Text("Margin Bersih: 0.0%", size=12, weight=ft.FontWeight.W_600, color="#1F538D"),
                    ],
                ),
            ],
        ),
    )
    list_laporan = ft.Column(spacing=6)  # bukan ListView: scroll menyatu dengan halaman

    def _update_laba_card(total_rp: int, total_laba: int, op_expense: int, write_off: int):
        laba_bersih = total_laba - op_expense - write_off
        margin_kotor = (total_laba / total_rp * 100.0) if total_rp > 0 else 0.0
        margin_bersih = (laba_bersih / total_rp * 100.0) if total_rp > 0 else 0.0

        lbl_total_laba.value = f"Laba Kotor: Rp {total_laba:,}"
        lbl_total_laba.color = "#198754" if total_laba >= 0 else "#d9534f"
        lbl_pengurang.value = f"Pengurang — Operasional: Rp {op_expense:,}  |  Write-Off: Rp {write_off:,}"

        lbl_laba_bersih.value = f"Laba Bersih: Rp {laba_bersih:,}"
        lbl_laba_bersih.color = "#1F538D" if laba_bersih >= 0 else "#d9534f"

        top_row = card_total_laba.content.controls[0]
        bottom_row = card_total_laba.content.controls[3]
        top_row.controls[0].controls[0].color = "#198754" if total_laba >= 0 else "#d9534f"
        top_row.controls[1].value = f"Margin Kotor: {margin_kotor:.1f}%"

        bottom_row.controls[0].controls[0].color = "#1F538D" if laba_bersih >= 0 else "#d9534f"
        bottom_row.controls[1].value = f"Margin Bersih: {margin_bersih:.1f}%"
        bottom_row.controls[1].color = "#1F538D" if laba_bersih >= 0 else "#d9534f"

        card_total_laba.bgcolor = "#ECFDF5" if laba_bersih >= 0 else "#FEF2F2"
        card_total_laba.border = ft.Border.all(1, "#A7F3D0" if laba_bersih >= 0 else "#FECACA")

    # =========================================================================
    # 0. POP-UP CETAK LAPORAN PENJUALAN (Harian / Bulanan / Rentang -> XLSX/PDF)
    # =========================================================================
    def buka_popup_cetak_laporan(e):
        now = datetime.now()
        today_s = now.strftime("%Y-%m-%d")
        month_s = now.strftime("%Y-%m")

        dd_mode = ft.Dropdown(
            label="Pilih Periode Laporan",
            value="Harian",
            options=[
                ft.dropdown.Option("Harian"),
                ft.dropdown.Option("Bulanan"),
                ft.dropdown.Option("Rentang Waktu"),
            ],
        )
        f_tgl_harian = ft.TextField(
            label="Tanggal (YYYY-MM-DD)",
            value=today_s,
            visible=True,
        )
        f_bulan = ft.TextField(
            label="Bulan (YYYY-MM)",
            value=month_s,
            visible=False,
        )
        f_tgl_mulai = ft.TextField(
            label="Dari (YYYY-MM-DD)",
            value=lap_mulai.value.strip() or today_s,
            expand=True,
        )
        f_tgl_akhir = ft.TextField(
            label="Sampai (YYYY-MM-DD)",
            value=lap_akhir.value.strip() or today_s,
            expand=True,
        )
        row_rentang = ft.Row(
            spacing=8,
            visible=False,
            controls=[f_tgl_mulai, f_tgl_akhir],
        )

        hasil_list = ft.Column(spacing=6)  # bukan ListView: scroll menyatu dengan dialog
        lbl_prev_ringkasan = ft.Text(
            "Pilih periode lalu tekan 'Tampilkan Preview'.",
            size=12,
            color="#495057",
            italic=True,
        )
        lbl_prev_laba = ft.Text(
            "Laba Kotor: Rp 0  |  Operasional: Rp 0  |  Write-Off: Rp 0  |  Laba Bersih: Rp 0",
            size=12,
            weight=ft.FontWeight.BOLD,
            color="#1F538D",
        )
        lbl_status = ft.Text("", size=11, color="#198754", weight=ft.FontWeight.BOLD)

        state = {
            "items": [],
            "jml_trx": 0,
            "total_qty": 0,
            "total_rp": 0,
            "total_beli": 0,
            "total_laba": 0,
            "op_expense": 0,
            "write_off": 0,
            "laba_bersih": 0,
            "s_date": today_s,
            "e_date": today_s,
            "label_periode": f"Harian ({today_s})",
            "nama_toko": database.get_setting("store_name", "BukuTuku"),
        }

        def ubah_mode(ev):
            mode = dd_mode.value
            f_tgl_harian.visible = mode == "Harian"
            f_bulan.visible = mode == "Bulanan"
            row_rentang.visible = mode == "Rentang Waktu"
            dlg.update()

        dd_mode.on_change = ubah_mode

        def hitung_rentang():
            mode = dd_mode.value
            if mode == "Harian":
                d = (f_tgl_harian.value or "").strip()
                datetime.strptime(d, "%Y-%m-%d")
                return d, d, f"Harian ({d})"
            elif mode == "Bulanan":
                m = (f_bulan.value or "").strip()
                dt = datetime.strptime(m, "%Y-%m")
                last_day = calendar.monthrange(dt.year, dt.month)[1]
                return f"{m}-01", f"{m}-{last_day:02d}", f"Bulanan ({m})"
            else:
                s = (f_tgl_mulai.value or "").strip()
                en = (f_tgl_akhir.value or "").strip()
                datetime.strptime(s, "%Y-%m-%d")
                datetime.strptime(en, "%Y-%m-%d")
                if s > en:
                    raise ValueError("Tanggal awal tidak boleh melebihi tanggal akhir.")
                return s, en, f"Rentang ({s} s/d {en})"

        def tampilkan_laporan(ev=None):
            lbl_status.value = ""
            try:
                s_date, e_date, label_periode = hitung_rentang()
            except ValueError as ex:
                lbl_status.color = "#d9534f"
                lbl_status.value = f"Format tanggal salah: {ex}"
                dlg.update()
                return False

            jml_trx, total_qty, total_rp, raw_items = database.get_sales_report(s_date, e_date)
            items, total_beli, total_laba = _enrich_sales_items(raw_items)
            op_expense = _ambil_pengeluaran_operasional(s_date, e_date)
            write_off = _ambil_nilai_write_off(s_date, e_date)
            laba_bersih = total_laba - op_expense - write_off

            state["items"] = items
            state["jml_trx"] = jml_trx
            state["total_qty"] = total_qty
            state["total_rp"] = total_rp
            state["total_beli"] = total_beli
            state["total_laba"] = total_laba
            state["op_expense"] = op_expense
            state["write_off"] = write_off
            state["laba_bersih"] = laba_bersih
            state["s_date"] = s_date
            state["e_date"] = e_date
            state["label_periode"] = label_periode
            state["nama_toko"] = database.get_setting("store_name", "BukuTuku")

            hasil_list.controls.clear()
            if not items:
                hasil_list.controls.append(
                    ft.Text("Tidak ada penjualan pada periode ini.", italic=True, color="#6c757d")
                )
            else:
                for _pid, nama, satuan, harga, harga_beli, qty, sub, _hpp, laba in items:
                    hasil_list.controls.append(
                        ft.Container(
                            bgcolor="#F8FAFC",
                            border_radius=8,
                            padding=8,
                            border=ft.Border.all(1, "#E2E8F0"),
                            content=ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Column(
                                        spacing=1,
                                        expand=True,
                                        controls=[
                                            ft.Text(nama, weight=ft.FontWeight.BOLD, size=12),
                                            ft.Text(
                                                f"{qty:,} {satuan} x Jual Rp {harga:,} | Beli Rp {harga_beli:,}",
                                                size=11,
                                                color="#6c757d",
                                            ),
                                        ],
                                    ),
                                    ft.Column(
                                        spacing=1,
                                        horizontal_alignment=ft.CrossAxisAlignment.END,
                                        controls=[
                                            ft.Text(f"Rp {sub:,}", weight=ft.FontWeight.BOLD, size=12, color="#198754"),
                                            ft.Text(
                                                f"Laba: Rp {laba:,}",
                                                size=11,
                                                weight=ft.FontWeight.W_600,
                                                color="#1F538D" if laba >= 0 else "#d9534f",
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                        )
                    )

            lbl_prev_ringkasan.value = (
                f"{jml_trx:,} trx  |  {total_qty:,} item  |  Omzet: Rp {total_rp:,}  |  HPP: Rp {total_beli:,}"
            )
            lbl_prev_laba.value = (
                f"Laba Kotor: Rp {total_laba:,}  -  Operasional: Rp {op_expense:,}  "
                f"-  Write-Off: Rp {write_off:,}  =  Laba Bersih: Rp {laba_bersih:,}"
            )
            lbl_prev_laba.color = "#1F538D" if laba_bersih >= 0 else "#d9534f"
            dlg.update()
            return True

        def export_xlsx(ev):
            if not state["items"] and lbl_prev_ringkasan.value.startswith("Pilih periode"):
                if not tampilkan_laporan():
                    return
            tanya_izin_publik(page, _simpan_xlsx)

        def _simpan_xlsx(ke_publik):
            try:
                from openpyxl import Workbook
                from openpyxl.styles import Font, PatternFill, Alignment

                folder = _get_laporan_dir()
                os.makedirs(folder, exist_ok=True)
                filename = f"Laporan_Penjualan_{state['s_date']}_sd_{state['e_date']}.xlsx"
                filepath = os.path.join(folder, filename)

                wb = Workbook()
                ws = wb.active
                ws.title = "Laporan Penjualan"

                ws.append([state["nama_toko"]])
                ws.append(["LAPORAN PENJUALAN, LABA KOTOR & LABA BERSIH"])
                ws.append([f"Periode: {state['label_periode']}"])
                ws.append([f"Dicetak: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
                ws.append([f"Jumlah Transaksi Selesai: {state['jml_trx']}"])
                ws.append([])

                headers = [
                    "Nama Barang",
                    "Satuan",
                    "Harga Beli (Rp)",
                    "Harga Jual (Rp)",
                    "Qty Terjual",
                    "Total Beli / HPP (Rp)",
                    "Subtotal Jual (Rp)",
                    "Laba Kotor (Rp)",
                ]
                ws.append(headers)
                header_row = ws.max_row
                fill = PatternFill(start_color="1F538D", end_color="1F538D", fill_type="solid")
                for col_idx in range(1, len(headers) + 1):
                    cell = ws.cell(row=header_row, column=col_idx)
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = fill
                    cell.alignment = Alignment(horizontal="center")

                for _pid, nama, satuan, harga, harga_beli, qty, sub, hpp, laba in state["items"]:
                    ws.append([nama, satuan, harga_beli, harga, qty, hpp, sub, laba])

                ws.append([
                    "TOTAL PENJUALAN",
                    "",
                    "",
                    "",
                    state["total_qty"],
                    state["total_beli"],
                    state["total_rp"],
                    state["total_laba"],
                ])
                for col_idx in (1, 5, 6, 7, 8):
                    ws.cell(row=ws.max_row, column=col_idx).font = Font(bold=True)

                ws.append([])
                ws.append(["Pengeluaran Kas (Operasional)", "", "", "", "", "", "", -state["op_expense"]])
                ws.append(["Nilai Barang Rusak / Write-Off", "", "", "", "", "", "", -state["write_off"]])
                ws.append(["LABA BERSIH", "", "", "", "", "", "", state["laba_bersih"]])
                for r_idx in range(ws.max_row - 2, ws.max_row + 1):
                    ws.cell(row=r_idx, column=1).font = Font(bold=True)
                    ws.cell(row=r_idx, column=8).font = Font(bold=True)

                for col in ws.columns:
                    max_len = max(len(str(c.value or "")) for c in col)
                    ws.column_dimensions[col[0].column_letter].width = max(max_len + 3, 12)

                wb.save(filepath)
                lbl_status.color = "#198754"
                lbl_status.value = f"Tersimpan: {filepath}"
                dlg.update()
            except ImportError:
                lbl_status.color = "#d9534f"
                lbl_status.value = "Jalankan dulu di PowerShell: pip install openpyxl"
                dlg.update()
            except Exception as ex:
                lbl_status.color = "#d9534f"
                lbl_status.value = f"Gagal simpan XLSX: {ex}"
                dlg.update()

        def export_pdf(ev):
            if not state["items"] and lbl_prev_ringkasan.value.startswith("Pilih periode"):
                if not tampilkan_laporan():
                    return
            tanya_izin_publik(page, _simpan_pdf)

        def _simpan_pdf(ke_publik):
            try:
                from reportlab.lib.pagesizes import A4, landscape
                from reportlab.lib import colors
                from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
                from reportlab.lib.styles import getSampleStyleSheet

                folder = _get_laporan_dir()
                os.makedirs(folder, exist_ok=True)
                filename = f"Laporan_Penjualan_{state['s_date']}_sd_{state['e_date']}.pdf"
                filepath = os.path.join(folder, filename)

                doc = SimpleDocTemplate(filepath, pagesize=landscape(A4))
                styles = getSampleStyleSheet()
                elements = [
                    Paragraph(f"<b>{state['nama_toko']}</b>", styles["Title"]),
                    Paragraph(
                        f"LAPORAN PENJUALAN, LABA KOTOR & LABA BERSIH<br/>"
                        f"Periode: {state['label_periode']} | Transaksi: {state['jml_trx']} | "
                        f"Dicetak: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
                        styles["Normal"],
                    ),
                    Spacer(1, 12),
                ]

                data = [[
                    "Nama Barang",
                    "Satuan",
                    "Harga Beli",
                    "Harga Jual",
                    "Qty",
                    "Total HPP",
                    "Subtotal",
                    "Laba Kotor",
                ]]
                for _pid, nama, satuan, harga, harga_beli, qty, sub, hpp, laba in state["items"]:
                    data.append([
                        str(nama),
                        str(satuan),
                        f"Rp {harga_beli:,}",
                        f"Rp {harga:,}",
                        f"{qty:,}",
                        f"Rp {hpp:,}",
                        f"Rp {sub:,}",
                        f"Rp {laba:,}",
                    ])

                data.append([
                    "TOTAL PENJUALAN",
                    "",
                    "",
                    "",
                    f"{state['total_qty']:,}",
                    f"Rp {state['total_beli']:,}",
                    f"Rp {state['total_rp']:,}",
                    f"Rp {state['total_laba']:,}",
                ])
                data.append(["Pengeluaran Kas (Operasional)", "", "", "", "", "", "", f"-Rp {state['op_expense']:,}"])
                data.append(["Nilai Barang Rusak / Write-Off", "", "", "", "", "", "", f"-Rp {state['write_off']:,}"])
                data.append(["LABA BERSIH", "", "", "", "", "", "", f"Rp {state['laba_bersih']:,}"])

                table = Table(data, repeatRows=1)
                table.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F538D")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
                    ("BACKGROUND", (0, -4), (-1, -4), colors.HexColor("#E2E8F0")),
                    ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#DBEAFE")),
                    ("FONTNAME", (0, -4), (-1, -4), "Helvetica-Bold"),
                    ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                ]))
                elements.append(table)
                doc.build(elements)

                lbl_status.color = "#198754"
                lbl_status.value = f"Tersimpan: {filepath}"
                dlg.update()
            except ImportError:
                lbl_status.color = "#d9534f"
                lbl_status.value = "Jalankan dulu di PowerShell: pip install reportlab"
                dlg.update()
            except Exception as ex:
                lbl_status.color = "#d9534f"
                lbl_status.value = f"Gagal simpan PDF: {ex}"
                dlg.update()

        # Tombol simpan diletakkan di dalam konten (bersebelahan dalam satu
        # Row) agar tidak menutupi teks status "Tersimpan: ..." — teks status
        # berada DI ATAS baris tombol sehingga selalu terbaca penuh.
        btn_xlsx = ft.Button(
            "Simpan",
            bgcolor="#198754",
            color=ft.Colors.WHITE,
            icon=ft.Icons.TABLE_VIEW,
            expand=True,
            on_click=export_xlsx,
        )
        btn_pdf = ft.Button(
            "Simpan",
            bgcolor="#d9534f",
            color=ft.Colors.WHITE,
            icon=ft.Icons.PICTURE_AS_PDF,
            expand=True,
            on_click=export_pdf,
        )
        btn_tutup = ft.Button(
            "Tutup",
            bgcolor=ft.Colors.WHITE,
            color="#1F538D",
            style=ft.ButtonStyle(side=ft.BorderSide(1, "#1F538D")),
            expand=True,
            on_click=lambda ev: tutup_dialog(page, dlg),
        )

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Cetak Laporan Penjualan"),
            content=ft.Column(
                tight=True,
                width=460,
                spacing=8,
                scroll=ft.ScrollMode.AUTO,
                controls=[
                    ft.Container(height=12),
                    dd_mode,
                    f_tgl_harian,
                    f_bulan,
                    row_rentang,
                    ft.Button(
                        "Tampilkan Preview",
                        bgcolor="#1F538D",
                        color=ft.Colors.WHITE,
                        on_click=tampilkan_laporan,
                    ),
                    lbl_prev_ringkasan,
                    lbl_prev_laba,
                    ft.Divider(height=4),
                    hasil_list,
                    lbl_status,
                    ft.Row(
                        spacing=8,
                        controls=[btn_xlsx, btn_pdf],
                    ),
                    ft.Row(
                        controls=[btn_tutup],
                    ),
                ],
            ),
        )
        buka_dialog(page, dlg)

    # =========================================================================
    # REFRESH HALAMAN LAPORAN
    # =========================================================================
    def refresh(e=None, refresh_riwayat_too=False):
        s_date = lap_mulai.value.strip()
        e_date = lap_akhir.value.strip()
        try:
            datetime.strptime(s_date, "%Y-%m-%d")
            datetime.strptime(e_date, "%Y-%m-%d")
        except ValueError:
            show_snack(page, "Format tanggal harus YYYY-MM-DD.", "#d9534f")
            return
        jml_trx, total_qty, total_rp, raw_items = database.get_sales_report(s_date, e_date)
        items, total_beli, total_laba = _enrich_sales_items(raw_items)
        op_expense = _ambil_pengeluaran_operasional(s_date, e_date)
        write_off = _ambil_nilai_write_off(s_date, e_date)

        lbl_ringkasan.value = (
            f"{jml_trx:,} trx  |  {total_qty:,} item  |  Omzet: Rp {total_rp:,}  |  HPP: Rp {total_beli:,}"
        )
        _update_laba_card(total_rp, total_laba, op_expense, write_off)

        list_laporan.controls.clear()
        if not items:
            list_laporan.controls.append(
                ft.Text("Belum ada data penjualan pada rentang ini.", italic=True, color="#6c757d")
            )
        else:
            for _pid, nama, satuan, harga, harga_beli, qty, sub, _hpp, laba in items:
                list_laporan.controls.append(
                    ft.Container(
                        bgcolor=ft.Colors.WHITE,
                        border_radius=10,
                        padding=10,
                        border=ft.Border.all(1, "#E2E8F0"),
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Column(
                                    spacing=2,
                                    expand=True,
                                    controls=[
                                        ft.Text(nama, weight=ft.FontWeight.BOLD, size=14),
                                        ft.Text(
                                            f"{qty:,} {satuan} x Jual Rp {harga:,}  |  Beli Rp {harga_beli:,}",
                                            size=12,
                                            color="#495057",
                                        ),
                                    ],
                                ),
                                ft.Column(
                                    spacing=2,
                                    horizontal_alignment=ft.CrossAxisAlignment.END,
                                    controls=[
                                        ft.Text(f"Rp {sub:,}", weight=ft.FontWeight.BOLD, color="#198754"),
                                        ft.Text(
                                            f"Laba: Rp {laba:,}",
                                            size=12,
                                            weight=ft.FontWeight.W_600,
                                            color="#1F538D" if laba >= 0 else "#d9534f",
                                        ),
                                    ],
                                ),
                            ],
                        ),
                    )
                )
        page.update()
        if refresh_riwayat_too and callable(refresh_riwayat):
            refresh_riwayat()

    def _on_riwayat_changed():
        refresh()
        if callable(on_data_changed):
            on_data_changed()

    view_riwayat_panel, refresh_riwayat = build_view_riwayat(
        page, on_data_changed=_on_riwayat_changed
    )
    panel_riwayat = ft.Container(
        visible=True,
        content=view_riwayat_panel,
    )
    panel_rekap = ft.Container(
        visible=False,
        content=ft.Column(
            spacing=8,
            expand=True,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text("Laporan Penjualan", size=18, weight=ft.FontWeight.BOLD, color="#1F538D"),
                        ft.OutlinedButton(
                            "Cetak",
                            icon=ft.Icons.PRINT,
                            on_click=buka_popup_cetak_laporan,
                        ),
                    ],
                ),
                ft.Row(spacing=8, controls=[lap_mulai, lap_akhir]),
                ft.Button("Tampilkan Laporan", bgcolor="#1F538D", color=ft.Colors.WHITE, on_click=refresh),
                lbl_ringkasan,
                card_total_laba,
                list_laporan,
            ],
        ),
    )

    btn_tab_riwayat = ft.Button(
        "Riwayat",
        icon=ft.Icons.RECEIPT_LONG,
        bgcolor="#1F538D",
        color=ft.Colors.WHITE,
        expand=True,
    )
    btn_tab_rekap = ft.Button(
        "Rekap",
        icon=ft.Icons.BAR_CHART,
        bgcolor="#E2E8F0",
        color="#1E293B",
        expand=True,
    )

    def pilih_subtab(tab_name: str):
        is_rekap = tab_name == "rekap"
        panel_riwayat.visible = not is_rekap
        panel_rekap.visible = is_rekap

        if is_rekap:
            btn_tab_rekap.bgcolor = "#1F538D"
            btn_tab_rekap.color = ft.Colors.WHITE
            btn_tab_riwayat.bgcolor = "#E2E8F0"
            btn_tab_riwayat.color = "#1E293B"
            refresh()
        else:
            btn_tab_riwayat.bgcolor = "#1F538D"
            btn_tab_riwayat.color = ft.Colors.WHITE
            btn_tab_rekap.bgcolor = "#E2E8F0"
            btn_tab_rekap.color = "#1E293B"
            if callable(refresh_riwayat):
                refresh_riwayat()
        page.update()

    btn_tab_riwayat.on_click = lambda e: pilih_subtab("riwayat")
    btn_tab_rekap.on_click = lambda e: pilih_subtab("rekap")

    view = ft.Container(
        padding=12,
        expand=True,
        content=ft.Column(
            spacing=8,
            scroll=ft.ScrollMode.AUTO,
            controls=[
                ft.Row(spacing=8, controls=[btn_tab_riwayat, btn_tab_rekap]),
                panel_riwayat,
                panel_rekap,
            ],
        ),
    )

    return view, refresh