import calendar
import os
import sys
from datetime import datetime, timedelta
import flet as ft
import database
from utils import show_snack, buka_dialog, tutup_dialog, get_storage_dir, tanya_izin_publik, tampilkan_peringatan


def build_view_riwayat(page: ft.Page, on_data_changed=None):
    riwayat_cari = ft.TextField(
        label="Cari no. struk / tanggal...",
        prefix_icon=ft.Icons.SEARCH,
        border_radius=10,
        bgcolor=ft.Colors.WHITE,
        expand=True,
    )
    dd_filter_status = ft.Dropdown(
        label="Status",
        value="Semua",
        width=130,
        options=[
            ft.dropdown.Option("Semua"),
            ft.dropdown.Option("SELESAI"),
            ft.dropdown.Option("DIBATALKAN"),
        ],
    )
    # Filter rentang tanggal: default kemarin s/d hari ini.
    _hari_ini = datetime.now().date()
    _kemarin = _hari_ini - timedelta(days=1)
    TGL_AWAL_DEFAULT = _kemarin.strftime("%Y-%m-%d")
    TGL_AKHIR_DEFAULT = _hari_ini.strftime("%Y-%m-%d")
    f_tgl_awal = ft.TextField(
        label="Dari (YYYY-MM-DD)",
        value=TGL_AWAL_DEFAULT,
        border_radius=10,
        bgcolor=ft.Colors.WHITE,
        expand=True,
    )
    f_tgl_akhir = ft.TextField(
        label="Sampai (YYYY-MM-DD)",
        value=TGL_AKHIR_DEFAULT,
        border_radius=10,
        bgcolor=ft.Colors.WHITE,
        expand=True,
    )
    filter_tanggal = {"aktif": True}
    list_riwayat = ft.ListView(expand=True, spacing=8)

    def notify_changed():
        refresh()
        if on_data_changed:
            on_data_changed()

    # =========================================================================
    # FUNGSI CETAK NOTA (Sama seperti di view_kasir.py)
    # =========================================================================
    def cetak_nota_transaksi(no_struk, items_snapshot, total, bayar, kembalian, waktu_str, status="SELESAI"):
        nama_toko = database.get_setting("store_name", "TOKO SERBA ADA")
        alamat_toko = database.get_setting("store_address", "")
        telp_toko = database.get_setting("store_phone", "")
        printer_name = database.get_setting("printer_name", "Default Printer (System)")

        lebar = 32
        lines = [
            nama_toko.center(lebar),
        ]
        if alamat_toko:
            lines.append(alamat_toko.center(lebar))
        if telp_toko:
            lines.append(f"Telp: {telp_toko}".center(lebar))

        lines.extend([
            "-" * lebar,
            f"No. Struk : {no_struk}",
            f"Waktu     : {waktu_str}",
            f"Status    : {status}",
            f"Printer   : {printer_name}",
            "-" * lebar,
        ])

        for it in items_snapshot:
            lines.append(str(it["nama"]))
            kiri = f"  {it['qty']} x {it['harga']:,}"
            kanan = f"{it['subtotal']:,}"
            spasi = max(1, lebar - len(kiri) - len(kanan))
            lines.append(f"{kiri}{' ' * spasi}{kanan}")

        lines.append("-" * lebar)
        for label, val in [("TOTAL", total), ("BAYAR", bayar), ("KEMBALI", kembalian)]:
            kanan = f"Rp {val:,}"
            spasi = max(1, lebar - len(label) - len(kanan))
            lines.append(f"{label}{' ' * spasi}{kanan}")

        lines.extend([
            "-" * lebar,
            "Terima Kasih Atas Kunjungan Anda".center(lebar),
            "",
        ])

        nota_text = "\n".join(lines)
        folder = os.path.abspath("Nota")
        os.makedirs(folder, exist_ok=True)
        filepath = os.path.join(folder, f"{no_struk}.txt")

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(nota_text)

        if sys.platform == "win32":
            try:
                os.startfile(filepath, "print")
                return True, f"Nota dikirim ke printer ({printer_name}). File: {filepath}"
            except Exception as ex:
                return False, f"Nota tersimpan di {filepath}, tapi gagal cetak: {ex}"
        else:
            return True, f"Nota tersimpan di: {filepath}"

    # =========================================================================
    # 0. POP-UP CETAK RIWAYAT TRANSAKSI (Harian / Bulanan / Rentang -> XLSX/PDF)
    # =========================================================================
    def buka_popup_cetak_riwayat(e):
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
            "total_selesai": 0,
            "jml_selesai": 0,
            "jml_batal": 0,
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

            all_rows = database.get_transactions(
                status_filter="Semua", keyword="", sort_by="Terlama"
            )
            rows = [
                r for r in all_rows
                if s_date <= str(r[2])[:10] <= e_date
            ]

            jml_selesai = sum(1 for r in rows if r[6] == "SELESAI")
            jml_batal = sum(1 for r in rows if r[6] == "DIBATALKAN")
            total_selesai = sum(r[3] for r in rows if r[6] == "SELESAI")

            state["rows"] = rows
            state["s_date"] = s_date
            state["e_date"] = e_date
            state["label_periode"] = label_periode
            state["nama_toko"] = database.get_setting("store_name", "TOKO SERBA ADA")
            state["total_selesai"] = total_selesai
            state["jml_selesai"] = jml_selesai
            state["jml_batal"] = jml_batal

            hasil_list.controls.clear()
            if not rows:
                hasil_list.controls.append(
                    ft.Text("Tidak ada transaksi pada periode ini.", italic=True, color="#6c757d")
                )
            else:
                for _tid, no_struk, tgl, total, bayar, kemb, status, ket_batal in rows:
                    is_batal = status == "DIBATALKAN"
                    warna = "#d9534f" if is_batal else "#198754"
                    hasil_list.controls.append(
                        ft.Container(
                            bgcolor="#FDE8E8" if is_batal else "#F8FAFC",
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
                                            ft.Text(f"{no_struk} [{status}]", weight=ft.FontWeight.BOLD, size=12, color=warna),
                                            ft.Text(f"{tgl} | Bayar: Rp {bayar:,} | Kemb: Rp {kemb:,}", size=11, color="#6c757d"),
                                        ],
                                    ),
                                    ft.Text(f"Rp {total:,}", weight=ft.FontWeight.BOLD, size=12, color=warna),
                                ],
                            ),
                        )
                    )

            lbl_ringkasan.value = (
                f"Selesai: {jml_selesai} (Rp {total_selesai:,})  |  Batal: {jml_batal}"
            )
            dlg.update()
            return True

        def export_xlsx(ev):
            if not state["rows"] and lbl_ringkasan.value.startswith("Pilih periode"):
                if not tampilkan_laporan():
                    return
            tanya_izin_publik(page, _simpan_xlsx)

        def _simpan_xlsx(ke_publik):
            try:
                from openpyxl import Workbook
                from openpyxl.styles import Font, PatternFill, Alignment

                folder = get_storage_dir("Riwayat")
                os.makedirs(folder, exist_ok=True)
                filename = f"Laporan_Riwayat_{state['s_date']}_sd_{state['e_date']}.xlsx"
                filepath = os.path.join(folder, filename)

                wb = Workbook()
                ws = wb.active
                ws.title = "Riwayat Transaksi"

                ws.append([state["nama_toko"]])
                ws.append(["LAPORAN RIWAYAT TRANSAKSI"])
                ws.append([f"Periode: {state['label_periode']}"])
                ws.append([f"Dicetak: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
                ws.append([])

                headers = ["No. Struk", "Tanggal", "Total (Rp)", "Bayar (Rp)", "Kembalian (Rp)", "Status", "Ket. Batal"]
                ws.append(headers)
                header_row = ws.max_row
                fill = PatternFill(start_color="1F538D", end_color="1F538D", fill_type="solid")
                for col_idx in range(1, len(headers) + 1):
                    cell = ws.cell(row=header_row, column=col_idx)
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = fill
                    cell.alignment = Alignment(horizontal="center")

                for _tid, no_struk, tgl, total, bayar, kemb, status, ket_batal in state["rows"]:
                    ws.append([no_struk, tgl, total, bayar, kemb, status, ket_batal])

                ws.append(["", "TOTAL (SELESAI)", state["total_selesai"], "", "", f"{state['jml_selesai']} trx", f"Batal: {state['jml_batal']}"])
                ws.cell(row=ws.max_row, column=2).font = Font(bold=True)
                ws.cell(row=ws.max_row, column=3).font = Font(bold=True)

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
            tanya_izin_publik(page, _simpan_pdf)

        def _simpan_pdf(ke_publik):
            try:
                from reportlab.lib.pagesizes import A4, landscape
                from reportlab.lib import colors
                from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
                from reportlab.lib.styles import getSampleStyleSheet

                folder = get_storage_dir("Riwayat")
                os.makedirs(folder, exist_ok=True)
                filename = f"Laporan_Riwayat_{state['s_date']}_sd_{state['e_date']}.pdf"
                filepath = os.path.join(folder, filename)

                doc = SimpleDocTemplate(filepath, pagesize=landscape(A4))
                styles = getSampleStyleSheet()
                elements = [
                    Paragraph(f"<b>{state['nama_toko']}</b>", styles["Title"]),
                    Paragraph(
                        f"LAPORAN RIWAYAT TRANSAKSI<br/>"
                        f"Periode: {state['label_periode']} | Dicetak: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
                        styles["Normal"],
                    ),
                    Spacer(1, 12),
                ]

                data = [["No. Struk", "Tanggal", "Total", "Bayar", "Kembalian", "Status", "Ket. Batal"]]
                for _tid, no_struk, tgl, total, bayar, kemb, status, ket_batal in state["rows"]:
                    data.append([
                        str(no_struk),
                        str(tgl),
                        f"Rp {total:,}",
                        f"Rp {bayar:,}",
                        f"Rp {kemb:,}",
                        str(status),
                        str(ket_batal or "-"),
                    ])

                data.append([
                    "",
                    "TOTAL (SELESAI)",
                    f"Rp {state['total_selesai']:,}",
                    "",
                    "",
                    f"{state['jml_selesai']} trx",
                    f"Batal: {state['jml_batal']}",
                ])

                table = Table(data, repeatRows=1)
                table.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F538D")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("ALIGN", (2, 1), (4, -1), "RIGHT"),
                    ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E2E8F0")),
                    ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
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
            title=ft.Text("Cetak Riwayat Transaksi"),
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
    # 1. POP-UP DETAIL TRANSAKSI (Dengan Tombol Cetak Nota)
    # =========================================================================
    def buka_detail_transaksi(trx_id, no_struk, tgl, total, bayar, kemb, status, ket_batal):
        is_batal = status == "DIBATALKAN"
        warna_status = "#d9534f" if is_batal else "#198754"

        items_list = ft.ListView(height=200, spacing=6)
        items_snapshot = []
        lbl_info_cetak = ft.Text("", size=11, italic=True)

        try:
            items = database.get_transaction_items(trx_id)
        except Exception as ex:
            items = []
            items_list.controls.append(ft.Text(f"Gagal memuat item: {ex}", color="#d9534f"))

        if not items:
            items_list.controls.append(
                ft.Text("Tidak ada detail item.", italic=True, color="#6c757d")
            )
        else:
            for nama_barang, harga_satuan, qty, subtotal in items:
                items_snapshot.append({
                    "nama": nama_barang,
                    "harga": harga_satuan,
                    "qty": qty,
                    "subtotal": subtotal,
                })
                items_list.controls.append(
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Column(
                                spacing=0,
                                expand=True,
                                controls=[
                                    ft.Text(nama_barang, size=13, weight=ft.FontWeight.W_600),
                                    ft.Text(f"{qty} x Rp {harga_satuan:,}", size=11, color="#6c757d"),
                                ],
                            ),
                            ft.Text(f"Rp {subtotal:,}", size=13, weight=ft.FontWeight.BOLD),
                        ],
                    )
                )

        def cetak_nota_ulang(ev):
            if not items_snapshot:
                lbl_info_cetak.color = "#d9534f"
                lbl_info_cetak.value = "Tidak ada item untuk dicetak."
                dlg.update()
                return
            ok, msg = cetak_nota_transaksi(no_struk, items_snapshot, total, bayar, kemb, tgl, status=status)
            lbl_info_cetak.color = "#198754" if ok else "#d9534f"
            lbl_info_cetak.value = msg
            dlg.update()

        info_controls = [
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Text(f"No. Struk: {no_struk}", size=12, weight=ft.FontWeight.BOLD),
                    ft.Text(status, size=12, weight=ft.FontWeight.BOLD, color=warna_status),
                ],
            ),
            ft.Text(f"Tanggal: {tgl}", size=12, color="#495057"),
        ]
        if is_batal:
            info_controls.append(
                ft.Text(f"Alasan Batal: {ket_batal}", size=12, color="#d9534f", italic=True)
            )

        actions = [
            ft.TextButton("Tutup", on_click=lambda ev: tutup_dialog(page, dlg)),
            ft.OutlinedButton(
                "Cetak Nota",
                icon=ft.Icons.PRINT,
                on_click=cetak_nota_ulang,
            ),
        ]
        if not is_batal:
            actions.append(
                ft.Button(
                    "Batalkan Transaksi",
                    bgcolor="#d9534f",
                    color=ft.Colors.WHITE,
                    on_click=lambda ev: (
                        tutup_dialog(page, dlg),
                        batal_transaksi_dlg(trx_id, no_struk, total),
                    ),
                )
            )

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Detail Transaksi"),
            content=ft.Column(
                tight=True,
                width=380,
                spacing=6,
                controls=[
                    *info_controls,
                    ft.Divider(height=6),
                    ft.Text("Daftar Barang", size=12, weight=ft.FontWeight.BOLD),
                    items_list,
                    ft.Divider(height=6),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[ft.Text("Total Belanja", size=13), ft.Text(f"Rp {total:,}", weight=ft.FontWeight.BOLD)],
                    ),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[ft.Text("Uang Bayar", size=13), ft.Text(f"Rp {bayar:,}")],
                    ),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text("Kembalian", size=13, weight=ft.FontWeight.BOLD, color="#198754"),
                            ft.Text(f"Rp {kemb:,}", size=13, weight=ft.FontWeight.BOLD, color="#198754"),
                        ],
                    ),
                    lbl_info_cetak,
                ],
            ),
            actions=actions,
        )
        buka_dialog(page, dlg)

    # =========================================================================
    # 2. POP-UP BATAL TRANSAKSI
    # =========================================================================
    def batal_transaksi_dlg(trx_id, no_struk, total):
        f_ket = ft.TextField(label="Alasan pembatalan *", autofocus=True)

        def konfirmasi(e):
            if not (f_ket.value or "").strip():
                show_snack(page, "Alasan pembatalan wajib diisi.", "#d9534f")
                return
            try:
                database.cancel_transaction(trx_id, f_ket.value.strip())
                tutup_dialog(page, dlg)
                notify_changed()
                show_snack(page, f"Transaksi {no_struk} dibatalkan.")
            except Exception as ex:
                show_snack(page, str(ex), "#d9534f")

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Batal {no_struk}"),
            content=ft.Column(tight=True, controls=[ft.Text(f"Total: Rp {total:,}"), f_ket]),
            actions=[
                ft.TextButton("Kembali", on_click=lambda e: tutup_dialog(page, dlg)),
                ft.Button("Batalkan", bgcolor="#d9534f", color=ft.Colors.WHITE, on_click=konfirmasi),
            ],
        )
        buka_dialog(page, dlg)

    # =========================================================================
    # REFRESH DAFTAR RIWAYAT
    # =========================================================================
    def refresh(e=None):
        kw = (riwayat_cari.value or "").strip()
        sf = dd_filter_status.value or "Semua"
        if filter_tanggal["aktif"]:
            s = (f_tgl_awal.value or "").strip()
            en = (f_tgl_akhir.value or "").strip()
            # Validasi hanya saat kedua field sudah terisi lengkap (10 karakter):
            # saat pengguna masih mengetik, jangan munculkan popup.
            if len(s) == 10 and len(en) == 10:
                try:
                    datetime.strptime(s, "%Y-%m-%d")
                    datetime.strptime(en, "%Y-%m-%d")
                    if s > en:
                        raise ValueError("Tanggal awal tidak boleh melebihi tanggal akhir.")
                except ValueError as ex:
                    tampilkan_peringatan(
                        page,
                        "Tanggal tidak valid",
                        f"Format tanggal salah: {ex}\nRentang dikembalikan ke kemarin s/d hari ini.",
                    )
                    f_tgl_awal.value = TGL_AWAL_DEFAULT
                    f_tgl_akhir.value = TGL_AKHIR_DEFAULT
                    s, en = TGL_AWAL_DEFAULT, TGL_AKHIR_DEFAULT
            elif not s or not en:
                # Field masih kosong (mis. sedang dihapus pengguna): pakai
                # rentang default, jangan diam-diam menampilkan semua riwayat.
                s, en = TGL_AWAL_DEFAULT, TGL_AKHIR_DEFAULT
            else:
                # Masih mengetik (kurang dari 10 karakter): jangan ubah daftar.
                return
            rows = database.get_transactions(
                status_filter=sf, keyword=kw, sort_by="Terbaru", tgl_awal=s, tgl_akhir=en
            )
        else:
            rows = database.get_transactions(status_filter=sf, keyword=kw, sort_by="Terbaru")
        list_riwayat.controls.clear()

        if not rows:
            list_riwayat.controls.append(
                ft.Text("Belum ada riwayat transaksi.", italic=True, color="#6c757d")
            )
        else:
            for tid, no_struk, tgl, total, bayar, kemb, status, ket_batal in rows:
                is_batal = status == "DIBATALKAN"
                list_riwayat.controls.append(
                    ft.Container(
                        bgcolor="#FDE8E8" if is_batal else ft.Colors.WHITE,
                        border_radius=10,
                        padding=10,
                        border=ft.Border.all(1, "#E2E8F0"),
                        on_click=lambda ev, i=tid, n=no_struk, tg=tgl, t=total, b=bayar, k=kemb, s=status, kb=ket_batal: (
                            buka_detail_transaksi(i, n, tg, t, b, k, s, kb)
                        ),
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Column(
                                    spacing=2,
                                    expand=True,
                                    controls=[
                                        ft.Text(f"{no_struk} [{status}]", weight=ft.FontWeight.BOLD, size=14),
                                        ft.Text(f"{tgl}  |  Rp {total:,}", size=12, color="#495057"),
                                        ft.Text("Ketuk untuk lihat detail", size=10, color="#94A3B8", italic=True),
                                    ],
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.CANCEL_OUTLINED,
                                    icon_color="#d9534f",
                                    visible=not is_batal,
                                    tooltip="Batalkan transaksi",
                                    on_click=lambda ev, i=tid, n=no_struk, t=total: batal_transaksi_dlg(i, n, t),
                                ),
                            ],
                        ),
                    )
                )
        page.update()

    def hapus_filter_tanggal(e):
        filter_tanggal["aktif"] = False
        refresh()

    def ubah_tanggal(e):
        filter_tanggal["aktif"] = True
        refresh()

    riwayat_cari.on_change = refresh
    dd_filter_status.on_change = refresh
    f_tgl_awal.on_change = ubah_tanggal
    f_tgl_akhir.on_change = ubah_tanggal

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
                        ft.Text("Riwayat Transaksi", size=18, weight=ft.FontWeight.BOLD, color="#1F538D"),
                        ft.OutlinedButton(
                            "Cetak",
                            icon=ft.Icons.PRINT,
                            on_click=buka_popup_cetak_riwayat,
                        ),
                    ],
                ),
                ft.Row(
                    spacing=8,
                    controls=[riwayat_cari, dd_filter_status],
                ),
                ft.Row(
                    spacing=8,
                    controls=[
                        f_tgl_awal,
                        f_tgl_akhir,
                        ft.OutlinedButton(
                            "Semua",
                            tooltip="Tampilkan seluruh riwayat tanpa filter tanggal",
                            on_click=hapus_filter_tanggal,
                        ),
                    ],
                ),
                list_riwayat,
            ],
        ),
    )

    return view, refresh