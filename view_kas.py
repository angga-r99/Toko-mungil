import calendar
import os
from datetime import datetime
import flet as ft
import database
from utils import make_money_field, parse_nominal, show_snack, buka_dialog, tutup_dialog, get_storage_dir


def build_view_kas(page: ft.Page):
    lbl_masuk = ft.Text("Rp 0", size=14, weight=ft.FontWeight.BOLD, color="#198754")
    lbl_keluar = ft.Text("Rp 0", size=14, weight=ft.FontWeight.BOLD, color="#d9534f")
    lbl_saldo = ft.Text("Rp 0", size=16, weight=ft.FontWeight.BOLD, color="#1F538D")

    kas_cari = ft.TextField(
        label="Cari arus kas (kategori / keterangan)...",
        prefix_icon=ft.Icons.SEARCH,
        border_radius=10,
        bgcolor=ft.Colors.WHITE,
        expand=True,
    )
    dd_filter_tipe = ft.Dropdown(
        label="Tipe",
        value="Semua",
        width=110,
        options=[
            ft.dropdown.Option("Semua"),
            ft.dropdown.Option("masuk"),
            ft.dropdown.Option("keluar"),
        ],
    )
    list_kas = ft.Column(spacing=6)  # bukan ListView: scroll menyatu dengan halaman

    # =========================================================================
    # 0. POP-UP CETAK LAPORAN ARUS KAS (Harian / Bulanan / Rentang -> XLSX/PDF)
    # =========================================================================
    def buka_popup_cetak_kas(e):
        now = datetime.now()
        today_str = now.strftime("%Y-%m-%d")
        month_str = now.strftime("%Y-%m")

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
            value=today_str,
            visible=True,
        )
        f_bulan = ft.TextField(
            label="Bulan (YYYY-MM)",
            value=month_str,
            visible=False,
        )
        f_tgl_mulai = ft.TextField(
            label="Dari (YYYY-MM-DD)",
            value=today_str,
            expand=True,
        )
        f_tgl_akhir = ft.TextField(
            label="Sampai (YYYY-MM-DD)",
            value=today_str,
            expand=True,
        )
        row_rentang = ft.Row(
            spacing=8,
            visible=False,
            controls=[f_tgl_mulai, f_tgl_akhir],
        )

        hasil_list = ft.Column(spacing=6)  # bukan ListView: scroll menyatu dengan dialog
        lbl_ringkasan = ft.Text(
            "Pilih periode lalu tekan 'Tampilkan Preview'.",
            size=12,
            color="#495057",
            italic=True,
        )
        lbl_status = ft.Text("", size=11, color="#198754", weight=ft.FontWeight.BOLD)

        state = {
            "rows": [],
            "s_date": today_str,
            "e_date": today_str,
            "label_periode": f"Harian ({today_str})",
            "nama_toko": database.get_setting("store_name", "TOKO SERBA ADA"),
            "total_masuk": 0,
            "total_keluar": 0,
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

            _tm, _tk, _saldo, all_logs = database.get_cash_summary_and_logs(
                tipe_filter="Semua", keyword="", sort_by="Terlama"
            )
            rows = [
                row for row in all_logs
                if s_date <= str(row[1])[:10] <= e_date
            ]

            t_masuk = sum(r[5] for r in rows if r[2] == "masuk")
            t_keluar = sum(r[5] for r in rows if r[2] == "keluar")

            state["rows"] = rows
            state["s_date"] = s_date
            state["e_date"] = e_date
            state["label_periode"] = label_periode
            state["nama_toko"] = database.get_setting("store_name", "TOKO SERBA ADA")
            state["total_masuk"] = t_masuk
            state["total_keluar"] = t_keluar

            hasil_list.controls.clear()
            if not rows:
                hasil_list.controls.append(
                    ft.Text("Tidak ada transaksi kas pada periode ini.", italic=True, color="#6c757d")
                )
            else:
                for _cid, tgl, tipe, kategori, ket, nominal in rows:
                    is_masuk = tipe == "masuk"
                    warna = "#198754" if is_masuk else "#d9534f"
                    tanda = "+" if is_masuk else "-"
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
                                            ft.Text(f"{kategori} ({tipe.upper()})", weight=ft.FontWeight.BOLD, size=12, color=warna),
                                            ft.Text(f"{ket or '-'} | {tgl}", size=11, color="#6c757d"),
                                        ],
                                    ),
                                    ft.Text(f"{tanda} Rp {nominal:,}", weight=ft.FontWeight.BOLD, size=12, color=warna),
                                ],
                            ),
                        )
                    )

            selisih = t_masuk - t_keluar
            lbl_ringkasan.value = (
                f"{len(rows)} data  |  Masuk: Rp {t_masuk:,}  |  Keluar: Rp {t_keluar:,}  |  Selisih: Rp {selisih:,}"
            )
            dlg.update()
            return True

        def export_xlsx(ev):
            if not state["rows"] and lbl_ringkasan.value.startswith("Pilih periode"):
                if not tampilkan_laporan():
                    return
            try:
                from openpyxl import Workbook
                from openpyxl.styles import Font, PatternFill, Alignment

                folder = get_storage_dir("Laporan")
                os.makedirs(folder, exist_ok=True)
                filename = f"Laporan_Kas_{state['s_date']}_sd_{state['e_date']}.xlsx"
                filepath = os.path.join(folder, filename)

                wb = Workbook()
                ws = wb.active
                ws.title = "Arus Kas"

                ws.append([state["nama_toko"]])
                ws.append(["LAPORAN ARUS KAS"])
                ws.append([f"Periode: {state['label_periode']}"])
                ws.append([f"Dicetak: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
                ws.append([])

                headers = ["Tanggal", "Tipe", "Kategori", "Keterangan", "Masuk (Rp)", "Keluar (Rp)"]
                ws.append(headers)
                header_row = ws.max_row
                fill = PatternFill(start_color="1F538D", end_color="1F538D", fill_type="solid")
                for col_idx in range(1, len(headers) + 1):
                    cell = ws.cell(row=header_row, column=col_idx)
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = fill
                    cell.alignment = Alignment(horizontal="center")

                for _cid, tgl, tipe, kategori, ket, nominal in state["rows"]:
                    masuk_val = nominal if tipe == "masuk" else 0
                    keluar_val = nominal if tipe == "keluar" else 0
                    ws.append([tgl, tipe.upper(), kategori, ket or "-", masuk_val, keluar_val])

                t_masuk = state["total_masuk"]
                t_keluar = state["total_keluar"]
                ws.append(["", "", "", "TOTAL", t_masuk, t_keluar])
                ws.append(["", "", "", "SALDO / SELISIH PERIODE", t_masuk - t_keluar, ""])

                for r_idx in (ws.max_row - 1, ws.max_row):
                    ws.cell(row=r_idx, column=4).font = Font(bold=True)
                    ws.cell(row=r_idx, column=5).font = Font(bold=True)
                    ws.cell(row=r_idx, column=6).font = Font(bold=True)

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
            if not state["rows"] and lbl_ringkasan.value.startswith("Pilih periode"):
                if not tampilkan_laporan():
                    return
            try:
                from reportlab.lib.pagesizes import A4, landscape
                from reportlab.lib import colors
                from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
                from reportlab.lib.styles import getSampleStyleSheet

                folder = get_storage_dir("Laporan")
                os.makedirs(folder, exist_ok=True)
                filename = f"Laporan_Kas_{state['s_date']}_sd_{state['e_date']}.pdf"
                filepath = os.path.join(folder, filename)

                doc = SimpleDocTemplate(filepath, pagesize=landscape(A4))
                styles = getSampleStyleSheet()
                elements = [
                    Paragraph(f"<b>{state['nama_toko']}</b>", styles["Title"]),
                    Paragraph(
                        f"LAPORAN ARUS KAS<br/>"
                        f"Periode: {state['label_periode']} | Dicetak: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
                        styles["Normal"],
                    ),
                    Spacer(1, 12),
                ]

                data = [["Tanggal", "Tipe", "Kategori", "Keterangan", "Masuk", "Keluar"]]
                for _cid, tgl, tipe, kategori, ket, nominal in state["rows"]:
                    masuk_str = f"Rp {nominal:,}" if tipe == "masuk" else "-"
                    keluar_str = f"Rp {nominal:,}" if tipe == "keluar" else "-"
                    data.append([str(tgl), tipe.upper(), str(kategori), str(ket or "-"), masuk_str, keluar_str])

                t_masuk = state["total_masuk"]
                t_keluar = state["total_keluar"]
                data.append(["", "", "", "TOTAL", f"Rp {t_masuk:,}", f"Rp {t_keluar:,}"])
                data.append(["", "", "", "SELISIH PERIODE", f"Rp {t_masuk - t_keluar:,}", ""])

                table = Table(data, repeatRows=1)
                table.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F538D")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("ALIGN", (4, 1), (-1, -1), "RIGHT"),
                    ("BACKGROUND", (0, -2), (-1, -1), colors.HexColor("#E2E8F0")),
                    ("FONTNAME", (0, -2), (-1, -1), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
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

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Cetak Laporan Arus Kas"),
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
                    lbl_ringkasan,
                    ft.Divider(height=4),
                    hasil_list,
                    lbl_status,
                    ft.Row(
                        spacing=8,
                        controls=[
                            ft.Button(
                                "Simpan",
                                bgcolor="#198754",
                                color=ft.Colors.WHITE,
                                icon=ft.Icons.TABLE_VIEW,
                                expand=True,
                                on_click=export_xlsx,
                            ),
                            ft.Button(
                                "Simpan",
                                bgcolor="#d9534f",
                                color=ft.Colors.WHITE,
                                icon=ft.Icons.PICTURE_AS_PDF,
                                expand=True,
                                on_click=export_pdf,
                            ),
                        ],
                    ),
                    ft.Row(
                        controls=[
                            ft.Button(
                                "Tutup",
                                bgcolor=ft.Colors.WHITE,
                                color="#1F538D",
                                style=ft.ButtonStyle(side=ft.BorderSide(1, "#1F538D")),
                                expand=True,
                                on_click=lambda ev: tutup_dialog(page, dlg),
                            ),
                        ],
                    ),
                ],
            ),
        )
        buka_dialog(page, dlg)

    # =========================================================================
    # 1. POP-UP CATAT ARUS KAS MANUAL
    # =========================================================================
    def buka_popup_kas(tipe):
        f_kat = ft.TextField(
            label="Kategori *",
            value="Modal" if tipe == "masuk" else "Operasional",
        )
        f_ket = ft.TextField(label="Keterangan")
        f_nom = make_money_field("Nominal (Rp) *")

        def simpan(e):
            nom = parse_nominal(f_nom.value)
            if not f_kat.value.strip() or nom <= 0:
                show_snack(page, "Kategori dan nominal > 0 wajib diisi.", "#d9534f")
                return
            database.add_cash_flow(tipe, f_kat.value.strip(), f_ket.value.strip(), nom)
            tutup_dialog(page, dlg)
            refresh()
            show_snack(page, f"Kas {tipe} berhasil dicatat.")

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Catat Kas {'Masuk' if tipe == 'masuk' else 'Keluar'}"),
            content=ft.Column(tight=True, controls=[f_kat, f_ket, f_nom]),
            actions=[
                ft.TextButton("Batal", on_click=lambda e: tutup_dialog(page, dlg)),
                ft.Button("Simpan", bgcolor="#198754", color=ft.Colors.WHITE, on_click=simpan),
            ],
        )
        buka_dialog(page, dlg)

    # =========================================================================
    # REFRESH DAFTAR KAS
    # =========================================================================
    def refresh(e=None):
        kw = (kas_cari.value or "").strip()
        tf = dd_filter_tipe.value or "Semua"
        t_masuk, t_keluar, saldo, logs = database.get_cash_summary_and_logs(
            tipe_filter=tf, keyword=kw, sort_by="Terbaru"
        )
        lbl_masuk.value = f"Rp {t_masuk:,}"
        lbl_keluar.value = f"Rp {t_keluar:,}"
        lbl_saldo.value = f"Rp {saldo:,}"

        list_kas.controls.clear()
        if not logs:
            list_kas.controls.append(
                ft.Text("Belum ada data arus kas.", italic=True, color="#6c757d")
            )
        else:
            for _cid, tgl, tipe, kat, ket, nom in logs:
                warna = "#198754" if tipe == "masuk" else "#d9534f"
                tanda = "+" if tipe == "masuk" else "-"
                list_kas.controls.append(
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
                                        ft.Text(kat, weight=ft.FontWeight.BOLD, size=14),
                                        ft.Text(f"{ket or '-'}  |  {tgl}", size=11, color="#6c757d"),
                                    ],
                                ),
                                ft.Text(f"{tanda} Rp {nom:,}", weight=ft.FontWeight.BOLD, color=warna),
                            ],
                        ),
                    )
                )
        page.update()

    kas_cari.on_change = refresh
    dd_filter_tipe.on_change = refresh

    view = ft.Container(
        padding=12,
        expand=True,
        content=ft.Column(
            spacing=10,
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text("Manajemen Kas", size=18, weight=ft.FontWeight.BOLD, color="#1F538D"),
                        ft.OutlinedButton(
                            "Cetak",
                            icon=ft.Icons.PRINT,
                            on_click=buka_popup_cetak_kas,
                        ),
                    ],
                ),
                ft.Container(
                    bgcolor=ft.Colors.WHITE,
                    border_radius=12,
                    padding=12,
                    border=ft.Border.all(1, "#CBD5E1"),
                    content=ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Column([ft.Text("Masuk", size=11), lbl_masuk]),
                            ft.Column([ft.Text("Keluar", size=11), lbl_keluar]),
                            ft.Column([ft.Text("Saldo", size=11), lbl_saldo]),
                        ],
                    ),
                ),
                ft.Row(
                    spacing=8,
                    controls=[
                        ft.Button(
                            "+ Kas Masuk",
                            bgcolor="#198754",
                            color=ft.Colors.WHITE,
                            expand=True,
                            on_click=lambda e: buka_popup_kas("masuk"),
                        ),
                        ft.Button(
                            "- Kas Keluar",
                            bgcolor="#d9534f",
                            color=ft.Colors.WHITE,
                            expand=True,
                            on_click=lambda e: buka_popup_kas("keluar"),
                        ),
                    ],
                ),
                ft.Row(
                    spacing=8,
                    controls=[kas_cari, dd_filter_tipe],
                ),
                list_kas,
            ],
        ),
    )

    return view, refresh