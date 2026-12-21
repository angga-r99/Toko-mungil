import calendar
import os
from datetime import datetime
import flet as ft
import database
from utils import make_money_field, parse_nominal, show_snack, buka_dialog, tutup_dialog, tampilkan_peringatan, get_storage_dir


def build_view_ecer(page: ft.Page, on_data_changed=None):
    ecer_cari = ft.TextField(
        label="Cari stok ecer...",
        prefix_icon=ft.Icons.SEARCH,
        border_radius=10,
        bgcolor=ft.Colors.WHITE,
    )
    list_ecer = ft.Column(spacing=8)  # bukan ListView: scroll menyatu dengan halaman

    def notify_changed():
        refresh()
        if on_data_changed:
            on_data_changed()

    # =========================================================================
    # 0. POP-UP CETAK DETAIL STOK ECER (Pilihan XLSX / PDF)
    # =========================================================================
    def buka_popup_cetak_ecer(e):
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

            rows = database.get_stock_movement_report(s_date, e_date, only_ecer=True)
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
                                ft.Text(f"[ECER] {nama} ({barcode})", weight=ft.FontWeight.BOLD, size=13),
                                ft.Text(
                                    f"Stok: {stok} {satuan}  |  Modal: Rp {h_beli:,}  |  Jual: Rp {h_jual:,}",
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
                f"{len(rows)} barang ecer  |  Masuk: +{total_masuk_all}  |  Keluar: {total_keluar_all}  |  Bersih: {tanda_net}"
            )
            dlg.update()
            return True

        def export_xlsx(ev):
            if not state["rows"]:
                if not tampilkan_laporan():
                    return
            try:
                from openpyxl import Workbook
                from openpyxl.styles import Font, PatternFill, Alignment

                folder = get_storage_dir("Laporan")
                os.makedirs(folder, exist_ok=True)
                filename = f"Laporan_Stok_Ecer_{state['s_date']}_sd_{state['e_date']}.xlsx"
                filepath = os.path.join(folder, filename)

                wb = Workbook()
                ws = wb.active
                ws.title = "Detail Stok Ecer"

                ws.append([state["nama_toko"]])
                ws.append(["LAPORAN DETAIL STOK & PERGERAKAN BARANG ECER"])
                ws.append([f"Periode: {state['label_periode']}"])
                ws.append([f"Dicetak: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
                ws.append([])

                headers = [
                    "Barcode",
                    "Nama Barang Ecer",
                    "Satuan",
                    "Modal/HPP",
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
                    ws.append([barcode, f"[ECER] {nama}", satuan, h_beli, h_jual, stok, masuk, keluar, masuk + keluar])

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
            try:
                from reportlab.lib.pagesizes import A4, landscape
                from reportlab.lib import colors
                from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
                from reportlab.lib.styles import getSampleStyleSheet

                folder = get_storage_dir("Laporan")
                os.makedirs(folder, exist_ok=True)
                filename = f"Laporan_Stok_Ecer_{state['s_date']}_sd_{state['e_date']}.pdf"
                filepath = os.path.join(folder, filename)

                doc = SimpleDocTemplate(filepath, pagesize=landscape(A4))
                styles = getSampleStyleSheet()
                elements = [
                    Paragraph(f"<b>{state['nama_toko']}</b>", styles["Title"]),
                    Paragraph(
                        f"LAPORAN DETAIL STOK &amp; PERGERAKAN BARANG ECER<br/>"
                        f"Periode: {state['label_periode']} | Dicetak: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
                        styles["Normal"],
                    ),
                    Spacer(1, 12),
                ]

                data = [["Barcode", "Nama Barang Ecer", "Satuan", "Modal", "H. Jual", "Stok", "Masuk (+)", "Keluar (-)", "Bersih"]]
                t_masuk = t_keluar = 0
                for _pid, barcode, nama, satuan, h_beli, h_jual, stok, masuk, keluar in state["rows"]:
                    t_masuk += masuk
                    t_keluar += keluar
                    selisih = masuk + keluar
                    t_selisih = f"+{selisih}" if selisih > 0 else str(selisih)
                    data.append([
                        str(barcode),
                        f"[ECER] {nama}",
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
            title=ft.Text("Cetak Detail Stok Ecer"),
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
    # 1. POP-UP TAMBAH STOK ECER (Pakai database.add_existing_stock)
    # =========================================================================
    def buka_popup_tambah_stok(prod_id, nama, satuan, h_beli_lama, stok_lama):
        f_qty = ft.TextField(
            label=f"Jumlah Tambah ({satuan}) *",
            keyboard_type=ft.KeyboardType.NUMBER,
            autofocus=True,
        )
        f_hbeli = make_money_field(
            "Modal/HPP Baru (Rp)",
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
                show_snack(page, f"Stok ecer '{nama}' bertambah +{qty} {satuan}.")
            except Exception as ex:
                show_snack(page, str(ex), "#d9534f")

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Tambah Stok: [ECER] {nama}"),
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
    # 2. POP-UP WRITE OFF ECER (Pakai database.write_off_stock)
    # =========================================================================
    def buka_popup_write_off(prod_id, nama, satuan, stok_lama):
        if stok_lama <= 0:
            show_snack(page, f"Stok ecer '{nama}' sudah 0, tidak bisa di-write off.", "#f0ad4e")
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
                show_snack(page, f"Write off '[ECER] {nama}' -{qty} {satuan} berhasil.", "#f0ad4e")
            except Exception as ex:
                show_snack(page, str(ex), "#d9534f")

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Write Off: [ECER] {nama}"),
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
    # 3. POP-UP PROSES PECAH ECER (Dengan Pencarian Kata Kunci Produk Induk)
    # =========================================================================
    def buka_popup_pecah_ecer(e):
        induk_map = {}

        f_cari_induk = ft.TextField(
            label="Cari barang induk (nama / barcode)...",
            prefix_icon=ft.Icons.SEARCH,
            border_radius=10,
            autofocus=True,
        )
        dd_induk = ft.Dropdown(
            label="Pilih Barang Induk *",
            options=[],
        )
        lbl_info_induk = ft.Text("", size=11, color="#495057", italic=True)

        def muat_dropdown_induk(ev=None):
            kw = (f_cari_induk.value or "").strip()
            produk_induk = database.get_products_for_dropdown(keyword=kw, only_regular=True)
            induk_map.clear()
            dd_induk.options.clear()

            for pid, nama, h_beli, stok in produk_induk:
                induk_map[str(pid)] = (pid, nama, h_beli, stok)
                dd_induk.options.append(
                    ft.dropdown.Option(
                        key=str(pid),
                        text=f"{nama} (Stok: {stok} | Beli: Rp {h_beli:,})",
                    )
                )

            if produk_induk:
                dd_induk.value = str(produk_induk[0][0])
                lbl_info_induk.value = f"Ditemukan {len(produk_induk)} produk."
            else:
                dd_induk.value = None
                lbl_info_induk.value = "Tidak ada produk yang cocok."

            if ev is not None:
                dd_induk.update()
                lbl_info_induk.update()

        f_cari_induk.on_change = muat_dropdown_induk
        muat_dropdown_induk()

        f_qty_pack = ft.TextField(
            label="Jumlah Pack/Induk yg Dipecah *",
            value="1",
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        f_hasil = ft.TextField(
            label="Jumlah Hasil Ecer *",
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        f_satuan = ft.TextField(
            label="Satuan Ecer *",
            value="lembar",
        )
        f_nama_ecer = ft.TextField(
            label="Nama Produk Ecer (opsional)",
            hint_text="Kosongkan jika sama dengan induk",
        )
        f_harga_ecer = make_money_field("Harga Jual Ecer (Rp) *")

        def simpan(ev):
            if not dd_induk.value or dd_induk.value not in induk_map:
                show_snack(page, "Pilih barang induk terlebih dahulu.", "#d9534f")
                return
            parent_id, nama_induk, _hb, stok_induk = induk_map[dd_induk.value]

            raw_pack = (f_qty_pack.value or "").strip()
            raw_hasil = (f_hasil.value or "").strip()
            harga_ecer = parse_nominal(f_harga_ecer.value)
            satuan_ecer = (f_satuan.value or "").strip() or "lembar"
            nama_ecer = (f_nama_ecer.value or "").strip() or None

            if not raw_pack.isdigit() or int(raw_pack) <= 0:
                show_snack(page, "Jumlah pack harus angka > 0.", "#d9534f")
                return
            if not raw_hasil.isdigit() or int(raw_hasil) <= 0:
                show_snack(page, "Jumlah hasil ecer harus angka > 0.", "#d9534f")
                return
            if harga_ecer <= 0:
                show_snack(page, "Harga jual ecer harus > 0.", "#d9534f")
                return

            qty_pack = int(raw_pack)
            jumlah_hasil = int(raw_hasil)

            if qty_pack > stok_induk:
                tampilkan_peringatan(page, "Stok Induk Tidak Cukup", f"Jumlah pack yang dipecah ({qty_pack}) melebihi stok '{nama_induk}' (sisa {stok_induk}).")
                return

            try:
                hasil_nama = database.process_ecer(
                    parent_id=parent_id,
                    qty_pack=qty_pack,
                    jumlah_hasil=jumlah_hasil,
                    harga_jual_ecer=harga_ecer,
                    nama_ecer=nama_ecer,
                    satuan_ecer=satuan_ecer,
                )
                tutup_dialog(page, dlg)
                notify_changed()
                show_snack(
                    page,
                    f"Berhasil memecah {qty_pack} {nama_induk} -> {jumlah_hasil} {satuan_ecer} '{hasil_nama}'.",
                )
            except Exception as ex:
                show_snack(page, str(ex), "#d9534f")

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Proses Pecah Ecer"),
            content=ft.Column(
                tight=True,
                scroll=ft.ScrollMode.AUTO,
                spacing=8,
                controls=[
                    f_cari_induk,
                    lbl_info_induk,
                    dd_induk,
                    f_qty_pack,
                    f_hasil,
                    f_satuan,
                    f_nama_ecer,
                    f_harga_ecer,
                ],
            ),
            actions=[
                ft.TextButton("Batal", on_click=lambda ev: tutup_dialog(page, dlg)),
                ft.Button("Proses Ecer", bgcolor="#1F538D", color=ft.Colors.WHITE, on_click=simpan),
            ],
        )
        buka_dialog(page, dlg)

    # =========================================================================
    # 4. POP-UP RIWAYAT PRODUK ECER
    # =========================================================================
    def buka_riwayat_ecer(prod_id, barcode, nama, satuan, h_beli, h_jual, stok):
        riwayat_list = ft.Column(spacing=6)  # bukan ListView: scroll menyatu dengan dialog

        try:
            rows = database.get_stock_logs(prod_id)
        except Exception as ex:
            rows = []
            riwayat_list.controls.append(ft.Text(f"Gagal memuat riwayat: {ex}", color="#d9534f"))

        if not rows:
            riwayat_list.controls.append(
                ft.Text("Belum ada riwayat pergerakan stok ecer ini.", italic=True, color="#6c757d")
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
            title=ft.Text(f"[ECER] {nama}"),
            content=ft.Column(
                tight=True,
                width=420,
                spacing=8,
                scroll=ft.ScrollMode.AUTO,
                controls=[
                    ft.Text(
                        f"Barcode: {barcode or '-'}  |  Stok: {stok} {satuan}\n"
                        f"HPP/Modal: Rp {h_beli:,}  |  Harga Jual: Rp {h_jual:,}",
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
                    on_click=lambda ev: (
                        tutup_dialog(page, dlg),
                        buka_popup_tambah_stok(prod_id, nama, satuan, h_beli, stok),
                    ),
                ),
                ft.TextButton("Tutup", on_click=lambda ev: tutup_dialog(page, dlg)),
            ],
        )
        buka_dialog(page, dlg)

    # =========================================================================
    # 5. POP-UP HAPUS BARANG ECER (Wajib Stok = 0 & Konfirmasi 2x)
    # =========================================================================
    def konfirmasi_hapus_ecer(prod_id, nama, stok):
        if stok != 0:
            show_snack(page, f"Tidak bisa dihapus: stok ecer '{nama}' masih {stok}.", "#d9534f")
            return

        def eksekusi_hapus(dlg2):
            tutup_dialog(page, dlg2)
            try:
                database.delete_product(prod_id)
                notify_changed()
                show_snack(page, f"Barang ecer '{nama}' berhasil dihapus.")
            except Exception as ex:
                show_snack(page, str(ex), "#d9534f")

        def buka_konfirmasi_2(dlg1):
            tutup_dialog(page, dlg1)
            dlg2 = ft.AlertDialog(
                modal=True,
                title=ft.Text("Konfirmasi Akhir (2/2)"),
                content=ft.Text(
                    f"Hapus permanen '[ECER] {nama}' dari daftar aktif?\n"
                    f"Riwayat transaksi lama tetap aman."
                ),
                actions=[
                    ft.TextButton("Batal", on_click=lambda ev: tutup_dialog(page, dlg2)),
                    ft.Button(
                        "Ya, Hapus",
                        bgcolor="#d9534f",
                        color=ft.Colors.WHITE,
                        on_click=lambda ev: eksekusi_hapus(dlg2),
                    ),
                ],
            )
            buka_dialog(page, dlg2)

        dlg1 = ft.AlertDialog(
            modal=True,
            title=ft.Text("Konfirmasi Hapus (1/2)"),
            content=ft.Text(f"Yakin ingin menghapus '[ECER] {nama}' (Stok: {stok})?"),
            actions=[
                ft.TextButton("Batal", on_click=lambda ev: tutup_dialog(page, dlg1)),
                ft.Button("Lanjutkan", on_click=lambda ev: buka_konfirmasi_2(dlg1)),
            ],
        )
        buka_dialog(page, dlg1)

    # =========================================================================
    # REFRESH DAFTAR STOK ECER
    # =========================================================================
    # =========================================================================
    # POP-UP EDIT BARANG ECER (Nama, Harga Beli/Modal, Harga Jual + Konfirmasi)
    # Catatan: harga beli ecer adalah modal per satuan ecer yang dihitung
    # saat pecah ecer; bila barang induk dipecah ecer lagi, process_ecer
    # akan menghitung ulang harga beli/jual ecer dari induknya.
    # =========================================================================
    def buka_popup_edit_barang_ecer(prod_id, nama, h_beli, h_jual):
        f_nama = ft.TextField(label="Nama Barang *", value=nama)
        f_hbeli = make_money_field(
            "Harga Beli / Modal (Rp) *",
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
                    show_snack(page, f"Barang ecer '{nama_baru}' berhasil diubah.")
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
            title=ft.Text(f"Edit Barang Ecer: {nama}"),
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

    def refresh(e=None):
        kw = ecer_cari.value.strip()
        rows = database.get_all_products(keyword=kw, only_ecer=True)
        list_ecer.controls.clear()

        if not rows:
            list_ecer.controls.append(
                ft.Text("Belum ada stok ecer. Tekan tombol 'Pecah Ecer' untuk mulai.", italic=True, color="#6c757d")
            )
        else:
            for pid, barcode, nama, satuan, h_beli, h_jual, stok in rows:
                list_ecer.controls.append(
                    ft.Container(
                        bgcolor=ft.Colors.WHITE,
                        border_radius=10,
                        padding=10,
                        border=ft.Border.all(1, "#E2E8F0"),
                        on_click=lambda ev, p=pid, b=barcode, n=nama, st=satuan, hb=h_beli, hj=h_jual, s=stok: (
                            buka_riwayat_ecer(p, b, n, st, hb, hj, s)
                        ),
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Column(
                                    spacing=2,
                                    expand=True,
                                    controls=[
                                        ft.Text(f"[ECER] {nama}", weight=ft.FontWeight.BOLD, size=14),
                                        ft.Text(
                                            f"Stok: {stok} {satuan}  |  Jual: Rp {h_jual:,}  |  Modal: Rp {h_beli:,}",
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
                                            on_click=lambda ev, p=pid, n=nama, hb=h_beli, hj=h_jual: (
                                                buka_popup_edit_barang_ecer(p, n, hb, hj)
                                            ),
                                        ),
                                        ft.IconButton(
                                            icon=ft.Icons.ADD_BOX_OUTLINED,
                                            icon_color="#198754",
                                            tooltip="Tambah Stok",
                                            on_click=lambda ev, p=pid, n=nama, st=satuan, hb=h_beli, s=stok: (
                                                buka_popup_tambah_stok(p, n, st, hb, s)
                                            ),
                                        ),
                                        ft.IconButton(
                                            icon=ft.Icons.REMOVE_CIRCLE_OUTLINE,
                                            icon_color="#f0ad4e",
                                            tooltip="Write Off",
                                            on_click=lambda ev, p=pid, n=nama, st=satuan, s=stok: (
                                                buka_popup_write_off(p, n, st, s)
                                            ),
                                        ),
                                        ft.IconButton(
                                            icon=ft.Icons.DELETE_OUTLINE,
                                            icon_color="#d9534f" if stok == 0 else "#ADB5BD",
                                            tooltip="Hapus (stok harus 0)",
                                            on_click=lambda ev, p=pid, n=nama, s=stok: (
                                                konfirmasi_hapus_ecer(p, n, s)
                                            ),
                                        ),
                                    ],
                                ),
                            ],
                        ),
                    )
                )
        page.update()

    ecer_cari.on_change = refresh

    view = ft.Container(
        padding=12,
        expand=True,
        content=ft.Column(
            spacing=8,
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text("Stok Ecer", size=18, weight=ft.FontWeight.BOLD, color="#1F538D"),
                        ft.Row(
                            spacing=6,
                            controls=[
                                ft.OutlinedButton(
                                    "Cetak",
                                    icon=ft.Icons.PRINT,
                                    on_click=buka_popup_cetak_ecer,
                                ),
                                ft.Button(
                                    "+ Pecah Ecer",
                                    bgcolor="#1F538D",
                                    color=ft.Colors.WHITE,
                                    on_click=buka_popup_pecah_ecer,
                                ),
                            ],
                        ),
                    ],
                ),
                ecer_cari,
                list_ecer,
            ],
        ),
    )

    return view, refresh