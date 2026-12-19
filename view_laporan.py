import calendar
import os
from datetime import datetime
import flet as ft
import database
from utils import show_snack, buka_dialog, tutup_dialog


def build_view_laporan(page: ft.Page):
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
        "0 transaksi  |  0 item  |  Rp 0",
        weight=ft.FontWeight.BOLD,
        color="#1F538D",
    )
    list_laporan = ft.ListView(expand=True, spacing=6)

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

        hasil_list = ft.ListView(height=250, spacing=6)
        lbl_prev_ringkasan = ft.Text(
            "Pilih periode lalu tekan 'Tampilkan Preview'.",
            size=12,
            color="#495057",
            italic=True,
        )
        lbl_status = ft.Text("", size=11, color="#198754", weight=ft.FontWeight.BOLD)

        state = {
            "items": [],
            "jml_trx": 0,
            "total_qty": 0,
            "total_rp": 0,
            "s_date": today_s,
            "e_date": today_s,
            "label_periode": f"Harian ({today_s})",
            "nama_toko": database.get_setting("store_name", "TOKO SERBA ADA"),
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

            jml_trx, total_qty, total_rp, items = database.get_sales_report(s_date, e_date)
            state["items"] = items
            state["jml_trx"] = jml_trx
            state["total_qty"] = total_qty
            state["total_rp"] = total_rp
            state["s_date"] = s_date
            state["e_date"] = e_date
            state["label_periode"] = label_periode
            state["nama_toko"] = database.get_setting("store_name", "TOKO SERBA ADA")

            hasil_list.controls.clear()
            if not items:
                hasil_list.controls.append(
                    ft.Text("Tidak ada penjualan pada periode ini.", italic=True, color="#6c757d")
                )
            else:
                for _pid, nama, satuan, harga, qty, sub in items:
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
                                            ft.Text(f"{qty:,} {satuan} x Rp {harga:,}", size=11, color="#6c757d"),
                                        ],
                                    ),
                                    ft.Text(f"Rp {sub:,}", weight=ft.FontWeight.BOLD, size=12, color="#198754"),
                                ],
                            ),
                        )
                    )

            lbl_prev_ringkasan.value = (
                f"{jml_trx:,} transaksi  |  {total_qty:,} item terjual  |  Total: Rp {total_rp:,}"
            )
            dlg.update()
            return True

        def export_xlsx(ev):
            if not state["items"] and lbl_prev_ringkasan.value.startswith("Pilih periode"):
                if not tampilkan_laporan():
                    return
            try:
                from openpyxl import Workbook
                from openpyxl.styles import Font, PatternFill, Alignment

                folder = os.path.abspath("Laporan")
                os.makedirs(folder, exist_ok=True)
                filename = f"Laporan_Penjualan_{state['s_date']}_sd_{state['e_date']}.xlsx"
                filepath = os.path.join(folder, filename)

                wb = Workbook()
                ws = wb.active
                ws.title = "Laporan Penjualan"

                ws.append([state["nama_toko"]])
                ws.append(["LAPORAN PENJUALAN BARANG"])
                ws.append([f"Periode: {state['label_periode']}"])
                ws.append([f"Dicetak: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
                ws.append([f"Jumlah Transaksi Selesai: {state['jml_trx']}"])
                ws.append([])

                headers = ["Nama Barang", "Satuan", "Harga Satuan (Rp)", "Qty Terjual", "Subtotal (Rp)"]
                ws.append(headers)
                header_row = ws.max_row
                fill = PatternFill(start_color="1F538D", end_color="1F538D", fill_type="solid")
                for col_idx in range(1, len(headers) + 1):
                    cell = ws.cell(row=header_row, column=col_idx)
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = fill
                    cell.alignment = Alignment(horizontal="center")

                for _pid, nama, satuan, harga, qty, sub in state["items"]:
                    ws.append([nama, satuan, harga, qty, sub])

                ws.append(["TOTAL", "", "", state["total_qty"], state["total_rp"]])
                ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
                ws.cell(row=ws.max_row, column=4).font = Font(bold=True)
                ws.cell(row=ws.max_row, column=5).font = Font(bold=True)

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
            try:
                from reportlab.lib.pagesizes import A4, landscape
                from reportlab.lib import colors
                from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
                from reportlab.lib.styles import getSampleStyleSheet

                folder = os.path.abspath("Laporan")
                os.makedirs(folder, exist_ok=True)
                filename = f"Laporan_Penjualan_{state['s_date']}_sd_{state['e_date']}.pdf"
                filepath = os.path.join(folder, filename)

                doc = SimpleDocTemplate(filepath, pagesize=landscape(A4))
                styles = getSampleStyleSheet()
                elements = [
                    Paragraph(f"<b>{state['nama_toko']}</b>", styles["Title"]),
                    Paragraph(
                        f"LAPORAN PENJUALAN BARANG<br/>"
                        f"Periode: {state['label_periode']} | Transaksi: {state['jml_trx']} | "
                        f"Dicetak: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
                        styles["Normal"],
                    ),
                    Spacer(1, 12),
                ]

                data = [["Nama Barang", "Satuan", "Harga Satuan", "Qty Terjual", "Subtotal"]]
                for _pid, nama, satuan, harga, qty, sub in state["items"]:
                    data.append([
                        str(nama),
                        str(satuan),
                        f"Rp {harga:,}",
                        f"{qty:,}",
                        f"Rp {sub:,}",
                    ])

                data.append([
                    "TOTAL",
                    "",
                    "",
                    f"{state['total_qty']:,}",
                    f"Rp {state['total_rp']:,}",
                ])

                table = Table(data, repeatRows=1)
                table.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F538D")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
                    ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E2E8F0")),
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

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Cetak Laporan Penjualan"),
            content=ft.Column(
                tight=True,
                width=460,
                spacing=8,
                controls=[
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
                    ft.Divider(height=4),
                    hasil_list,
                    lbl_status,
                ],
            ),
            actions=[
                ft.TextButton("Tutup", on_click=lambda ev: tutup_dialog(page, dlg)),
                ft.Button(
                    "Simpan XLSX",
                    bgcolor="#198754",
                    color=ft.Colors.WHITE,
                    icon=ft.Icons.TABLE_VIEW,
                    on_click=export_xlsx,
                ),
                ft.Button(
                    "Simpan PDF",
                    bgcolor="#d9534f",
                    color=ft.Colors.WHITE,
                    icon=ft.Icons.PICTURE_AS_PDF,
                    on_click=export_pdf,
                ),
            ],
        )
        buka_dialog(page, dlg)

    # =========================================================================
    # REFRESH HALAMAN LAPORAN
    # =========================================================================
    def refresh(e=None):
        s_date = lap_mulai.value.strip()
        e_date = lap_akhir.value.strip()
        try:
            datetime.strptime(s_date, "%Y-%m-%d")
            datetime.strptime(e_date, "%Y-%m-%d")
        except ValueError:
            show_snack(page, "Format tanggal harus YYYY-MM-DD.", "#d9534f")
            return
        jml_trx, total_qty, total_rp, items = database.get_sales_report(s_date, e_date)
        lbl_ringkasan.value = f"{jml_trx:,} transaksi  |  {total_qty:,} item  |  Rp {total_rp:,}"
        list_laporan.controls.clear()
        if not items:
            list_laporan.controls.append(
                ft.Text("Belum ada data penjualan pada rentang ini.", italic=True, color="#6c757d")
            )
        else:
            for _pid, nama, satuan, harga, qty, sub in items:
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
                                        ft.Text(f"{qty:,} {satuan} x Rp {harga:,}", size=12, color="#495057"),
                                    ],
                                ),
                                ft.Text(f"Rp {sub:,}", weight=ft.FontWeight.BOLD, color="#198754"),
                            ],
                        ),
                    )
                )
        page.update()

    view = ft.Container(
        padding=12,
        expand=True,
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
                list_laporan,
            ],
        ),
    )

    return view, refresh