import calendar
import os
from datetime import datetime
import flet as ft
import database
from utils import (
    make_money_field,
    parse_nominal,
    show_snack,
    buka_dialog,
    tutup_dialog,
    tampilkan_peringatan,
    get_storage_dir,
    tanya_izin_publik,
)
from view_ecer import build_view_ecer


def build_view_stok(page: ft.Page, on_data_changed=None):
    stok_cari = ft.TextField(
        label="Cari stok barang...",
        prefix_icon=ft.Icons.SEARCH,
        border_radius=10,
        bgcolor=ft.Colors.WHITE,
    )
    list_stok = ft.Column(spacing=8)  # bukan ListView: scroll menyatu dengan halaman

    def notify_changed(refresh_ecer_too=False):
        refresh(refresh_ecer_too=refresh_ecer_too)
        if on_data_changed:
            on_data_changed()

    # =========================================================================
    # 0. POP-UP CETAK DETAIL STOK BARANG (Pilihan XLSX / PDF)
    # =========================================================================
    def buka_popup_cetak_stok(e):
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

            rows = database.get_stock_movement_report(s_date, e_date, only_ecer=False)
            state["rows"] = rows
            state["s_date"] = s_date
            state["e_date"] = e_date
            state["label_periode"] = label_periode
            state["nama_toko"] = database.get_setting("store_name", "TOKO SERBA ADA")

            hasil_list.controls.clear()
            total_masuk_all = 0
            total_keluar_all = 0

            for _pid, barcode, nama, satuan, h_beli, h_jual, stok, masuk, keluar in rows:
                total_masuk_all += masuk
                total_keluar_all += keluar
                selisih = masuk + keluar
                tanda_selisih = f"+{selisih}" if selisih > 0 else str(selisih)

                hasil_list.controls.append(
                    ft.Container(
                        bgcolor="#F8FAFC",
                        border_radius=8,
                        padding=8,
                        border=ft.Border.all(1, "#E2E8F0"),
                        content=ft.Column(
                            spacing=2,
                            controls=[
                                ft.Text(f"{nama} ({barcode})", weight=ft.FontWeight.BOLD, size=13),
                                ft.Text(
                                    f"Stok: {stok} {satuan}  |  Beli: Rp {h_beli:,}  |  Jual: Rp {h_jual:,}",
                                    size=11,
                                    color="#495057",
                                ),
                                ft.Row(
                                    spacing=12,
                                    controls=[
                                        ft.Text(f"Masuk: +{masuk}", size=11, weight=ft.FontWeight.BOLD, color="#198754"),
                                        ft.Text(f"Keluar: {keluar}", size=11, weight=ft.FontWeight.BOLD, color="#d9534f"),
                                        ft.Text(f"Bersih: {tanda_selisih}", size=11, weight=ft.FontWeight.BOLD, color="#1F538D"),
                                    ],
                                ),
                            ],
                        ),
                    )
                )

            net_all = total_masuk_all + total_keluar_all
            tanda_net = f"+{net_all}" if net_all > 0 else str(net_all)
            lbl_ringkasan.value = (
                f"{len(rows)} barang  |  Masuk: +{total_masuk_all}  |  Keluar: {total_keluar_all}  |  Bersih: {tanda_net}"
            )
            dlg.update()
            return True

        def export_xlsx(ev):
            if not state["rows"]:
                if not tampilkan_laporan():
                    return
            tanya_izin_publik(page, _simpan_xlsx)

        def _simpan_xlsx(ke_publik):
            try:
                from openpyxl import Workbook
                from openpyxl.styles import Font, PatternFill, Alignment

                folder = get_storage_dir("Laporan")
                filename = f"Laporan_Stok_{state['s_date']}_sd_{state['e_date']}.xlsx"
                filepath = os.path.join(folder, filename)

                wb = Workbook()
                ws = wb.active
                ws.title = "Detail Stok"

                ws.append([state["nama_toko"]])
                ws.append(["LAPORAN DETAIL STOK & PERGERAKAN BARANG"])
                ws.append([f"Periode: {state['label_periode']}"])
                ws.append([f"Dicetak: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
                ws.append([])

                headers = [
                    "Barcode",
                    "Nama Barang",
                    "Satuan",
                    "Harga Beli",
                    "Harga Jual",
                    "Stok Akhir",
                    "Masuk (+)",
                    "Keluar (-)",
                    "Selisih Bersih",
                ]
                ws.append(headers)
                header_row = ws.max_row
                fill = PatternFill(start_color="1F538D", end_color="1F538D", fill_type="solid")
                for col_idx in range(1, len(headers) + 1):
                    cell = ws.cell(row=header_row, column=col_idx)
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = fill
                    cell.alignment = Alignment(horizontal="center")

                t_masuk = t_keluar = 0
                for _pid, barcode, nama, satuan, h_beli, h_jual, stok, masuk, keluar in state["rows"]:
                    t_masuk += masuk
                    t_keluar += keluar
                    ws.append([barcode, nama, satuan, h_beli, h_jual, stok, masuk, keluar, masuk + keluar])

                ws.append(["", "TOTAL", "", "", "", "", t_masuk, t_keluar, t_masuk + t_keluar])
                ws.cell(row=ws.max_row, column=2).font = Font(bold=True)
                ws.cell(row=ws.max_row, column=7).font = Font(bold=True)
                ws.cell(row=ws.max_row, column=8).font = Font(bold=True)
                ws.cell(row=ws.max_row, column=9).font = Font(bold=True)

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
            if not state["rows"]:
                if not tampilkan_laporan():
                    return
            tanya_izin_publik(page, _simpan_pdf)

        def _simpan_pdf(ke_publik):
            try:
                from reportlab.lib.pagesizes import A4, landscape
                from reportlab.lib import colors
                from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
                from reportlab.lib.styles import getSampleStyleSheet

                folder = get_storage_dir("Laporan")
                filename = f"Laporan_Stok_{state['s_date']}_sd_{state['e_date']}.pdf"
                filepath = os.path.join(folder, filename)

                doc = SimpleDocTemplate(filepath, pagesize=landscape(A4))
                styles = getSampleStyleSheet()
                elements = [
                    Paragraph(f"<b>{state['nama_toko']}</b>", styles["Title"]),
                    Paragraph(
                        f"LAPORAN DETAIL STOK &amp; PERGERAKAN BARANG<br/>"
                        f"Periode: {state['label_periode']} | Dicetak: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
                        styles["Normal"],
                    ),
                    Spacer(1, 12),
                ]

                data = [["Barcode", "Nama Barang", "Satuan", "H. Beli", "H. Jual", "Stok", "Masuk (+)", "Keluar (-)", "Bersih"]]
                t_masuk = t_keluar = 0
                for _pid, barcode, nama, satuan, h_beli, h_jual, stok, masuk, keluar in state["rows"]:
                    t_masuk += masuk
                    t_keluar += keluar
                    selisih = masuk + keluar
                    t_selisih = f"+{selisih}" if selisih > 0 else str(selisih)
                    data.append([
                        str(barcode),
                        str(nama),
                        str(satuan),
                        f"Rp {h_beli:,}",
                        f"Rp {h_jual:,}",
                        str(stok),
                        f"+{masuk}",
                        str(keluar),
                        t_selisih,
                    ])

                net = t_masuk + t_keluar
                t_net = f"+{net}" if net > 0 else str(net)
                data.append(["", "TOTAL", "", "", "", "", f"+{t_masuk}", str(t_keluar), t_net])

                table = Table(data, repeatRows=1)
                table.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F538D")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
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
            title=ft.Text("Cetak Detail Stok Barang"),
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
    # 1. POP-UP HAPUS BARANG (Wajib Stok = 0 & Konfirmasi 2x)
    # =========================================================================
    def konfirmasi_hapus_barang(prod_id, nama, stok):
        if stok != 0:
            show_snack(page, f"Tidak bisa dihapus: stok '{nama}' masih {stok}.", "#d9534f")
            return

        def eksekusi_hapus(dlg2):
            tutup_dialog(page, dlg2)
            try:
                database.delete_product(prod_id)
                notify_changed()
                show_snack(page, f"Barang '{nama}' berhasil dihapus.")
            except Exception as ex:
                show_snack(page, str(ex), "#d9534f")

        def buka_konfirmasi_2(dlg1):
            tutup_dialog(page, dlg1)
            dlg2 = ft.AlertDialog(
                modal=True,
                title=ft.Text("Konfirmasi Akhir (2/2)"),
                content=ft.Text(
                    f"Hapus permanen '{nama}' dari daftar aktif?\n"
                    f"Riwayat transaksi lama tetap aman."
                ),
                actions=[
                    ft.TextButton("Batal", on_click=lambda e: tutup_dialog(page, dlg2)),
                    ft.Button(
                        "Ya, Hapus",
                        bgcolor="#d9534f",
                        color=ft.Colors.WHITE,
                        on_click=lambda e: eksekusi_hapus(dlg2),
                    ),
                ],
            )
            buka_dialog(page, dlg2)

        dlg1 = ft.AlertDialog(
            modal=True,
            title=ft.Text("Konfirmasi Hapus (1/2)"),
            content=ft.Text(f"Yakin ingin menghapus '{nama}' (Stok: {stok})?"),
            actions=[
                ft.TextButton("Batal", on_click=lambda e: tutup_dialog(page, dlg1)),
                ft.Button("Lanjutkan", on_click=lambda e: buka_konfirmasi_2(dlg1)),
            ],
        )
        buka_dialog(page, dlg1)

    # =========================================================================
    # 2. POP-UP TAMBAH STOK (Pakai database.add_existing_stock)
    # =========================================================================
    def buka_popup_tambah_stok(prod_id, nama, satuan, h_beli_lama, stok_lama):
        f_qty = ft.TextField(
            label=f"Jumlah Tambah ({satuan}) *",
            keyboard_type=ft.KeyboardType.NUMBER,
            autofocus=True,
        )
        f_hbeli = make_money_field(
            "Harga Beli Baru (Rp)",
            value=f"{h_beli_lama:,}" if h_beli_lama else "",
        )

        def simpan(e):
            raw_qty = (f_qty.value or "").strip()
            if not raw_qty.isdigit() or int(raw_qty) <= 0:
                show_snack(page, "Jumlah tambah stok harus berupa angka > 0.", "#d9534f")
                return
            qty = int(raw_qty)
            h_beli = parse_nominal(f_hbeli.value) or h_beli_lama

            try:
                database.add_existing_stock(prod_id, qty, h_beli)
                tutup_dialog(page, dlg)
                notify_changed()
                show_snack(page, f"Stok '{nama}' bertambah +{qty} {satuan}.")
            except Exception as ex:
                show_snack(page, str(ex), "#d9534f")

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Tambah Stok: {nama}"),
            content=ft.Column(
                tight=True,
                controls=[
                    ft.Text(f"Stok saat ini: {stok_lama} {satuan}", color="#495057", size=12),
                    f_qty,
                    f_hbeli,
                ],
            ),
            actions=[
                ft.TextButton("Batal", on_click=lambda e: tutup_dialog(page, dlg)),
                ft.Button("Simpan", bgcolor="#198754", color=ft.Colors.WHITE, on_click=simpan),
            ],
        )
        buka_dialog(page, dlg)

    # =========================================================================
    # 3. POP-UP WRITE OFF (Pakai database.write_off_stock)
    # =========================================================================
    def buka_popup_write_off(prod_id, nama, satuan, stok_lama):
        if stok_lama <= 0:
            show_snack(page, f"Stok '{nama}' sudah 0, tidak bisa di-write off.", "#f0ad4e")
            return

        f_qty = ft.TextField(
            label=f"Jumlah Write Off ({satuan}) *",
            keyboard_type=ft.KeyboardType.NUMBER,
            autofocus=True,
        )
        f_alasan = ft.TextField(label="Alasan (rusak / hilang / expired) *")

        def simpan(e):
            raw_qty = (f_qty.value or "").strip()
            alasan = f_alasan.value.strip()
            if not raw_qty.isdigit() or int(raw_qty) <= 0:
                show_snack(page, "Jumlah write off harus berupa angka > 0.", "#d9534f")
                return
            qty = int(raw_qty)
            if qty > stok_lama:
                tampilkan_peringatan(page, "Jumlah Melebihi Stok", f"Jumlah write off ({qty} {satuan}) melebihi stok saat ini ({stok_lama} {satuan}).")
                return
            if not alasan:
                show_snack(page, "Alasan write off wajib diisi.", "#d9534f")
                return

            try:
                database.write_off_stock(prod_id, qty, alasan)
                tutup_dialog(page, dlg)
                notify_changed()
                show_snack(page, f"Write off '{nama}' -{qty} {satuan} berhasil.", "#f0ad4e")
            except Exception as ex:
                show_snack(page, str(ex), "#d9534f")

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Write Off: {nama}"),
            content=ft.Column(
                tight=True,
                controls=[
                    ft.Text(f"Stok saat ini: {stok_lama} {satuan}", color="#495057", size=12),
                    f_qty,
                    f_alasan,
                ],
            ),
            actions=[
                ft.TextButton("Batal", on_click=lambda e: tutup_dialog(page, dlg)),
                ft.Button("Proses", bgcolor="#f0ad4e", color=ft.Colors.WHITE, on_click=simpan),
            ],
        )
        buka_dialog(page, dlg)

    # =========================================================================
    # 4. POP-UP RIWAYAT PRODUK (Pakai database.get_stock_logs)
    # =========================================================================
    def buka_riwayat_produk(prod_id, barcode, nama, satuan, h_beli, h_jual, stok):
        riwayat_list = ft.Column(spacing=6)  # bukan ListView: scroll menyatu dengan dialog

        try:
            rows = database.get_stock_logs(prod_id)
        except Exception as ex:
            rows = []
            riwayat_list.controls.append(ft.Text(f"Gagal memuat riwayat: {ex}", color="#d9534f"))

        if not rows:
            riwayat_list.controls.append(
                ft.Text("Belum ada riwayat pergerakan stok untuk produk ini.", italic=True, color="#6c757d")
            )
        else:
            for tgl, tipe, qty_perubahan, ket in rows:
                tipe_str = str(tipe or "").upper().replace("_", " ")
                is_positif = qty_perubahan > 0
                warna = "#198754" if is_positif else ("#d9534f" if qty_perubahan < 0 else "#6c757d")
                tanda_qty = f"+{qty_perubahan}" if is_positif else str(qty_perubahan)

                riwayat_list.controls.append(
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
                                        ft.Text(tipe_str, weight=ft.FontWeight.BOLD, size=12, color=warna),
                                        ft.Text(f"{ket or '-'} | {tgl}", size=11, color="#6c757d"),
                                    ],
                                ),
                                ft.Text(tanda_qty, weight=ft.FontWeight.BOLD, size=13, color=warna),
                            ],
                        ),
                    )
                )

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(nama),
            content=ft.Column(
                tight=True,
                width=420,
                spacing=8,
                scroll=ft.ScrollMode.AUTO,
                controls=[
                    ft.Text(
                        f"Barcode: {barcode or '-'}  |  Stok: {stok} {satuan}\n"
                        f"Harga Beli: Rp {h_beli:,}  |  Harga Jual: Rp {h_jual:,}",
                        size=12,
                        color="#495057",
                    ),
                    ft.Divider(height=6),
                    ft.Text("Riwayat Pergerakan Stok", weight=ft.FontWeight.BOLD, size=13),
                    riwayat_list,
                ],
            ),
            actions=[
                ft.Button(
                    "Tambah Stok",
                    bgcolor="#198754",
                    color=ft.Colors.WHITE,
                    on_click=lambda e: (
                        tutup_dialog(page, dlg),
                        buka_popup_tambah_stok(prod_id, nama, satuan, h_beli, stok),
                    ),
                ),
                ft.TextButton("Tutup", on_click=lambda e: tutup_dialog(page, dlg)),
            ],
        )
        buka_dialog(page, dlg)

    # =========================================================================
    # 5. POP-UP PRODUK BARU (Pakai database.add_new_product)
    # =========================================================================
    def buka_popup_produk_baru(e):
        f_barcode = ft.TextField(label="Barcode (opsional)")
        f_nama = ft.TextField(label="Nama Barang *")
        f_satuan = ft.TextField(label="Satuan", value="pcs")
        f_hbeli = make_money_field("Harga Beli (Rp) *")
        f_hjual = make_money_field("Harga Jual (Rp) *")
        f_stok = ft.TextField(label="Stok Awal", value="0", keyboard_type=ft.KeyboardType.NUMBER)

        def simpan(e):
            hbeli = parse_nominal(f_hbeli.value)
            hjual = parse_nominal(f_hjual.value)
            if not f_nama.value.strip() or hbeli <= 0 or hjual <= 0:
                show_snack(page, "Lengkapi Nama, Harga Beli, dan Harga Jual.", "#d9534f")
                return
            try:
                database.add_new_product(
                    f_barcode.value.strip(),
                    f_nama.value.strip(),
                    f_satuan.value.strip() or "pcs",
                    hbeli,
                    hjual,
                    int(f_stok.value or "0"),
                )
                tutup_dialog(page, dlg)
                notify_changed()
                show_snack(page, "Produk baru berhasil ditambahkan.")
            except Exception as ex:
                show_snack(page, str(ex), "#d9534f")

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Tambah Produk Baru"),
            content=ft.Column(
                tight=True,
                scroll=ft.ScrollMode.AUTO,
                controls=[f_barcode, f_nama, f_satuan, f_hbeli, f_hjual, f_stok],
            ),
            actions=[
                ft.TextButton("Batal", on_click=lambda e: tutup_dialog(page, dlg)),
                ft.Button("Simpan", bgcolor="#198754", color=ft.Colors.WHITE, on_click=simpan),
            ],
        )
        buka_dialog(page, dlg)

    # =========================================================================
    # 6. POP-UP EDIT BARANG (Nama, Harga Beli, Harga Jual + Konfirmasi)
    # =========================================================================
    def buka_popup_edit_barang(prod_id, nama, h_beli, h_jual):
        f_nama = ft.TextField(label="Nama Barang *", value=nama)
        f_hbeli = make_money_field(
            "Harga Beli (Rp) *",
            value=f"{h_beli:,}" if h_beli else "",
        )
        f_hjual = make_money_field(
            "Harga Jual (Rp) *",
            value=f"{h_jual:,}" if h_jual else "",
        )

        def buka_konfirmasi_simpan(nama_baru, hbeli, hjual):
            def eksekusi(dlg2):
                try:
                    database.update_product(prod_id, nama_baru, hbeli, hjual)
                    tutup_dialog(page, dlg2)
                    notify_changed()
                    show_snack(page, f"Barang '{nama_baru}' berhasil diubah.")
                except Exception as ex:
                    show_snack(page, str(ex), "#d9534f")

            dlg2 = ft.AlertDialog(
                modal=True,
                title=ft.Text("Simpan perubahan?"),
                content=ft.Text(
                    f"Nama: {nama} -> {nama_baru}\n"
                    f"Harga Beli: Rp {h_beli:,} -> Rp {hbeli:,}\n"
                    f"Harga Jual: Rp {h_jual:,} -> Rp {hjual:,}"
                ),
                actions=[
                    ft.TextButton("Batal", on_click=lambda e: tutup_dialog(page, dlg2)),
                    ft.Button(
                        "Ya, Simpan",
                        bgcolor="#198754",
                        color=ft.Colors.WHITE,
                        on_click=lambda e: eksekusi(dlg2),
                    ),
                ],
            )
            tutup_dialog(page, dlg)
            buka_dialog(page, dlg2)

        def simpan(e):
            nama_baru = (f_nama.value or "").strip()
            hbeli = parse_nominal(f_hbeli.value)
            hjual = parse_nominal(f_hjual.value)
            if not nama_baru or hbeli <= 0 or hjual <= 0:
                show_snack(page, "Lengkapi Nama, Harga Beli, dan Harga Jual.", "#d9534f")
                return
            buka_konfirmasi_simpan(nama_baru, hbeli, hjual)

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Edit Barang: {nama}"),
            content=ft.Column(
                tight=True,
                controls=[f_nama, f_hbeli, f_hjual],
            ),
            actions=[
                ft.TextButton("Batal", on_click=lambda e: tutup_dialog(page, dlg)),
                ft.Button("Simpan", bgcolor="#198754", color=ft.Colors.WHITE, on_click=simpan),
            ],
        )
        buka_dialog(page, dlg)

    panel_daftar_stok = ft.Column(
        spacing=8,
        controls=[
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Text("Stok Barang", size=18, weight=ft.FontWeight.BOLD, color="#1F538D"),
                    ft.Row(
                        spacing=6,
                        controls=[
                            ft.OutlinedButton(
                                "Cetak",
                                icon=ft.Icons.PRINT,
                                on_click=buka_popup_cetak_stok,
                            ),
                            ft.Button(
                                "+ Produk Baru",
                                bgcolor="#1F538D",
                                color=ft.Colors.WHITE,
                                on_click=buka_popup_produk_baru,
                            ),
                        ],
                    ),
                ],
            ),
            stok_cari,
            list_stok,
        ],
    )

    # =========================================================================
    # SUB-TAB 2: STOK ECER (CABANG DARI MENU STOK)
    # =========================================================================
    def _on_ecer_changed():
        muat_stok()
        if on_data_changed:
            on_data_changed()

    view_ecer_panel, refresh_ecer = build_view_ecer(page, on_data_changed=_on_ecer_changed)
    panel_stok_ecer = ft.Container(
        visible=False,
        content=view_ecer_panel,
    )

    btn_tab_stok = ft.Button(
        "Daftar Stok",
        icon=ft.Icons.INVENTORY_2,
        bgcolor="#1F538D",
        color=ft.Colors.WHITE,
        expand=True,
    )
    btn_tab_ecer = ft.Button(
        "Stok Ecer",
        icon=ft.Icons.CONTENT_CUT,
        bgcolor="#E2E8F0",
        color="#1E293B",
        expand=True,
    )

    def pilih_subtab(tab_name: str):
        is_ecer = tab_name == "ecer"
        panel_daftar_stok.visible = not is_ecer
        panel_stok_ecer.visible = is_ecer

        if is_ecer:
            btn_tab_ecer.bgcolor = "#1F538D"
            btn_tab_ecer.color = ft.Colors.WHITE
            btn_tab_stok.bgcolor = "#E2E8F0"
            btn_tab_stok.color = "#1E293B"
            if callable(refresh_ecer):
                refresh_ecer()
        else:
            btn_tab_stok.bgcolor = "#1F538D"
            btn_tab_stok.color = ft.Colors.WHITE
            btn_tab_ecer.bgcolor = "#E2E8F0"
            btn_tab_ecer.color = "#1E293B"
            muat_stok()
        page.update()

    btn_tab_stok.on_click = lambda e: pilih_subtab("stok")
    btn_tab_ecer.on_click = lambda e: pilih_subtab("ecer")

    def muat_stok(e=None):
        kw = (stok_cari.value or "").strip()
        rows = database.get_all_products(keyword=kw, only_ecer=False)
        list_stok.controls.clear()
        for pid, barcode, nama, satuan, h_beli, h_jual, stok in rows:
            list_stok.controls.append(
                ft.Container(
                    bgcolor=ft.Colors.WHITE,
                    border_radius=10,
                    padding=10,
                    border=ft.Border.all(1, "#E2E8F0"),
                    on_click=lambda e, p=pid, b=barcode, n=nama, st=satuan, hb=h_beli, hj=h_jual, s=stok: (
                        buka_riwayat_produk(p, b, n, st, hb, hj, s)
                    ),
                    content=ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Column(
                                spacing=2,
                                expand=True,
                                controls=[
                                    ft.Text(nama, weight=ft.FontWeight.BOLD, size=14),
                                    ft.Text(
                                        f"Stok: {stok} {satuan}  |  Jual: Rp {h_jual:,}  |  Beli: Rp {h_beli:,}",
                                        size=12,
                                        color="#495057",
                                    ),
                                    ft.Text("Ketuk untuk lihat riwayat", size=10, color="#94A3B8", italic=True),
                                ],
                            ),
                            ft.Row(
                                spacing=0,
                                controls=[
                                    ft.IconButton(
                                        icon=ft.Icons.EDIT_OUTLINED,
                                        icon_color="#1F538D",
                                        tooltip="Edit Barang",
                                        on_click=lambda e, p=pid, n=nama, hb=h_beli, hj=h_jual: (
                                            buka_popup_edit_barang(p, n, hb, hj)
                                        ),
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.ADD_BOX_OUTLINED,
                                        icon_color="#198754",
                                        tooltip="Tambah Stok",
                                        on_click=lambda e, p=pid, n=nama, st=satuan, hb=h_beli, s=stok: (
                                            buka_popup_tambah_stok(p, n, st, hb, s)
                                        ),
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.REMOVE_CIRCLE_OUTLINE,
                                        icon_color="#f0ad4e",
                                        tooltip="Write Off",
                                        on_click=lambda e, p=pid, n=nama, st=satuan, s=stok: (
                                            buka_popup_write_off(p, n, st, s)
                                        ),
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.DELETE_OUTLINE,
                                        icon_color="#d9534f" if stok == 0 else "#ADB5BD",
                                        tooltip="Hapus (stok harus 0)",
                                        on_click=lambda e, p=pid, n=nama, s=stok: (
                                            konfirmasi_hapus_barang(p, n, s)
                                        ),
                                    ),
                                ],
                            ),
                        ],
                    ),
                )
            )
        page.update()

    stok_cari.on_change = muat_stok

    view = ft.Container(
        padding=12,
        expand=True,
        content=ft.Column(
            spacing=8,
            scroll=ft.ScrollMode.AUTO,
            controls=[
                ft.Row(spacing=8, controls=[btn_tab_stok, btn_tab_ecer]),
                panel_daftar_stok,
                panel_stok_ecer,
            ],
        ),
    )

    def refresh(e=None, refresh_ecer_too=False):
        muat_stok()
        if refresh_ecer_too and callable(refresh_ecer):
            refresh_ecer()

    return view, refresh