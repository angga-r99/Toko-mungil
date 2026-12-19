import os
import sys
from datetime import datetime
import flet as ft
import database
from utils import make_money_field, parse_nominal, show_snack, buka_dialog, tutup_dialog


def build_view_kasir(page: ft.Page, on_data_changed=None):
    cart = {}

    search_field = ft.TextField(
        label="Cari barang / barcode...",
        prefix_icon=ft.Icons.SEARCH,
        border_radius=10,
        bgcolor=ft.Colors.WHITE,
        expand=True,
    )
    list_hasil = ft.ListView(height=180, spacing=6)
    list_keranjang = ft.Column(spacing=6)
    lbl_total = ft.Text("Rp 0", size=22, weight=ft.FontWeight.BOLD, color="#1F538D")
    bayar_field = make_money_field("Uang Bayar (Rp)")

    def hitung_total():
        return sum(item["subtotal"] for item in cart.values())

    # =========================================================================
    # FUNGSI PEMBUAT & PENCETAK NOTA (TERHUBUNG KE PENGATURAN PRINTER)
    # =========================================================================
    def cetak_nota_transaksi(no_struk, items_snapshot, total, bayar, kembalian, waktu_str):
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

        # Kirim ke perintah cetak sistem jika berjalan di Windows
        if sys.platform == "win32":
            try:
                os.startfile(filepath, "print")
                return True, f"Nota dikirim ke printer ({printer_name}). File: {filepath}"
            except Exception as ex:
                return False, f"Nota tersimpan di {filepath}, tapi gagal auto-print: {ex}"
        else:
            # Di Android / platform lain, file nota disimpan sebagai arsip teks
            return True, f"Nota tersimpan di: {filepath}"

    def refresh_keranjang():
        list_keranjang.controls.clear()
        total = hitung_total()
        lbl_total.value = f"Rp {total:,}"

        if not cart:
            list_keranjang.controls.append(
                ft.Text("Keranjang masih kosong.", color="#6c757d", italic=True)
            )
        else:
            for pid, item in list(cart.items()):
                def buat_ubah_qty(p_id, delta):
                    def handler(e):
                        baru = cart[p_id]["qty"] + delta
                        if baru <= 0:
                            del cart[p_id]
                        else:
                            cart[p_id]["qty"] = baru
                            cart[p_id]["subtotal"] = baru * cart[p_id]["harga"]
                        refresh_keranjang()
                    return handler

                list_keranjang.controls.append(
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
                                        ft.Text(item["nama"], weight=ft.FontWeight.BOLD, size=14),
                                        ft.Text(
                                            f"Rp {item['harga']:,} x {item['qty']} = Rp {item['subtotal']:,}",
                                            size=12,
                                            color="#495057",
                                        ),
                                    ],
                                ),
                                ft.Row(
                                    spacing=2,
                                    controls=[
                                        ft.IconButton(
                                            icon=ft.Icons.REMOVE_CIRCLE_OUTLINE,
                                            icon_color="#d9534f",
                                            on_click=buat_ubah_qty(pid, -1),
                                        ),
                                        ft.Text(str(item["qty"]), weight=ft.FontWeight.BOLD),
                                        ft.IconButton(
                                            icon=ft.Icons.ADD_CIRCLE_OUTLINE,
                                            icon_color="#198754",
                                            on_click=buat_ubah_qty(pid, 1),
                                        ),
                                    ],
                                ),
                            ],
                        ),
                    )
                )
        page.update()

    def tambah_ke_keranjang(row):
        pid, barcode, nama, harga, stok, is_ecer = row
        qty_skr = cart[pid]["qty"] if pid in cart else 0
        if qty_skr + 1 > stok:
            show_snack(page, f"Stok '{nama}' tidak cukup (sisa {stok})", "#d9534f")
            return
        tampil_nama = f"[ECER] {nama}" if is_ecer else nama
        cart[pid] = {
            "id": pid,
            "barcode": barcode,
            "nama": tampil_nama,
            "harga": harga,
            "qty": qty_skr + 1,
            "subtotal": harga * (qty_skr + 1),
        }
        refresh_keranjang()
        show_snack(page, f"Ditambahkan: {tampil_nama}")

    def muat_hasil(e=None):
        kw = search_field.value.strip()
        rows = database.search_products(kw, limit=15)
        list_hasil.controls.clear()
        for row in rows:
            pid, barcode, nama, harga, stok, is_ecer = row
            label_nama = f"[ECER] {nama}" if is_ecer else nama
            list_hasil.controls.append(
                ft.Container(
                    bgcolor=ft.Colors.WHITE,
                    border_radius=8,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                    border=ft.Border.all(1, "#CBD5E1"),
                    on_click=lambda e, r=row: tambah_ke_keranjang(r),
                    content=ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Column(
                                spacing=1,
                                expand=True,
                                controls=[
                                    ft.Text(label_nama, weight=ft.FontWeight.W_600, size=14),
                                    ft.Text(f"Stok: {stok}  |  {barcode}", size=11, color="#6c757d"),
                                ],
                            ),
                            ft.Text(f"Rp {harga:,}", weight=ft.FontWeight.BOLD, color="#198754"),
                        ],
                    ),
                )
            )
        page.update()

    search_field.on_change = muat_hasil

    # =========================================================================
    # DIALOG 2: DETAIL HASIL PENJUALAN (DENGAN TOMBOL CETAK NOTA)
    # =========================================================================
    def tampilkan_hasil_penjualan(no_struk, items_snapshot, total, bayar, kembalian, waktu_skr, status_cetak=""):
        nama_toko = database.get_setting("store_name", "TOKO SERBA ADA")
        lbl_info_cetak = ft.Text(
            status_cetak,
            size=11,
            color="#198754" if "gagal" not in status_cetak.lower() else "#d9534f",
            italic=True,
        )

        item_rows = [
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Column(
                        spacing=0,
                        expand=True,
                        controls=[
                            ft.Text(it["nama"], size=13, weight=ft.FontWeight.W_500),
                            ft.Text(f"{it['qty']} x Rp {it['harga']:,}", size=11, color="#6c757d"),
                        ],
                    ),
                    ft.Text(f"Rp {it['subtotal']:,}", size=13, weight=ft.FontWeight.BOLD),
                ],
            )
            for it in items_snapshot
        ]

        def cetak_ulang(ev):
            ok, msg = cetak_nota_transaksi(no_struk, items_snapshot, total, bayar, kembalian, waktu_skr)
            lbl_info_cetak.color = "#198754" if ok else "#d9534f"
            lbl_info_cetak.value = msg
            dlg_hasil.update()

        dlg_hasil = ft.AlertDialog(
            modal=True,
            title=ft.Row(
                spacing=8,
                controls=[
                    ft.Icon(ft.Icons.CHECK_CIRCLE, color="#198754", size=24),
                    ft.Text("Transaksi Berhasil", size=17, weight=ft.FontWeight.BOLD),
                ],
            ),
            content=ft.Column(
                tight=True,
                scroll=ft.ScrollMode.AUTO,
                width=360,
                spacing=6,
                controls=[
                    ft.Text(nama_toko, weight=ft.FontWeight.BOLD, size=14, text_align=ft.TextAlign.CENTER),
                    ft.Text(f"No. Struk: {no_struk}\nWaktu: {waktu_skr}", size=12, color="#495057"),
                    ft.Divider(height=6),
                    *item_rows,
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
                            ft.Text("Kembalian", size=14, weight=ft.FontWeight.BOLD, color="#198754"),
                            ft.Text(f"Rp {kembalian:,}", size=14, weight=ft.FontWeight.BOLD, color="#198754"),
                        ],
                    ),
                    lbl_info_cetak,
                ],
            ),
            actions=[
                ft.OutlinedButton(
                    "Cetak Nota",
                    icon=ft.Icons.PRINT,
                    on_click=cetak_ulang,
                ),
                ft.Button(
                    "Selesai",
                    bgcolor="#1F538D",
                    color=ft.Colors.WHITE,
                    on_click=lambda e: tutup_dialog(page, dlg_hasil),
                ),
            ],
        )
        buka_dialog(page, dlg_hasil)

    # =========================================================================
    # DIALOG 1: KONFIRMASI SEBELUM BAYAR
    # =========================================================================
    def proses_bayar(e):
        if not cart:
            show_snack(page, "Keranjang masih kosong.", "#f0ad4e")
            return
        total = hitung_total()
        bayar = parse_nominal(bayar_field.value)
        if bayar <= 0:
            show_snack(page, "Masukkan nominal uang bayar berupa angka.", "#d9534f")
            return
        if bayar < total:
            show_snack(page, f"Uang bayar kurang Rp {total - bayar:,}.", "#d9534f")
            return

        kembalian_est = bayar - total
        items_snapshot = [dict(it) for it in cart.values()]

        def konfirmasi_simpan(ev):
            tutup_dialog(page, dlg_konfirmasi)
            try:
                no_struk, kembalian = database.save_transaction(items_snapshot, total, bayar)
                waktu_skr = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cart.clear()
                bayar_field.value = ""
                refresh_keranjang()
                muat_hasil()
                if on_data_changed:
                    on_data_changed()

                # Cek pengaturan auto-print nota
                auto_print = database.get_setting("auto_print_receipt", "0") == "1"
                status_cetak = ""
                if auto_print:
                    _ok, status_cetak = cetak_nota_transaksi(
                        no_struk, items_snapshot, total, bayar, kembalian, waktu_skr
                    )

                tampilkan_hasil_penjualan(
                    no_struk, items_snapshot, total, bayar, kembalian, waktu_skr, status_cetak
                )
            except Exception as ex:
                show_snack(page, f"Gagal menyimpan transaksi: {ex}", "#d9534f")

        preview_items = [
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Text(f"{it['nama']} ({it['qty']}x)", size=12, expand=True),
                    ft.Text(f"Rp {it['subtotal']:,}", size=12, weight=ft.FontWeight.W_600),
                ],
            )
            for it in items_snapshot
        ]

        dlg_konfirmasi = ft.AlertDialog(
            modal=True,
            title=ft.Text("Konfirmasi Pembayaran"),
            content=ft.Column(
                tight=True,
                scroll=ft.ScrollMode.AUTO,
                width=360,
                spacing=6,
                controls=[
                    ft.Text("Pastikan data transaksi sudah benar:", size=12, color="#495057"),
                    ft.Divider(height=4),
                    *preview_items,
                    ft.Divider(height=4),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[ft.Text("Total", size=13), ft.Text(f"Rp {total:,}", weight=ft.FontWeight.BOLD)],
                    ),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[ft.Text("Bayar", size=13), ft.Text(f"Rp {bayar:,}")],
                    ),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text("Kembalian", size=13, weight=ft.FontWeight.BOLD, color="#198754"),
                            ft.Text(f"Rp {kembalian_est:,}", weight=ft.FontWeight.BOLD, color="#198754"),
                        ],
                    ),
                ],
            ),
            actions=[
                ft.TextButton("Batal", on_click=lambda ev: tutup_dialog(page, dlg_konfirmasi)),
                ft.Button(
                    "Ya, Proses",
                    bgcolor="#28a745",
                    color=ft.Colors.WHITE,
                    on_click=konfirmasi_simpan,
                ),
            ],
        )
        buka_dialog(page, dlg_konfirmasi)

    view = ft.Container(
        padding=12,
        expand=True,
        content=ft.Column(
            scroll=ft.ScrollMode.AUTO,
            spacing=10,
            controls=[
                ft.Text("Kasir (POS)", size=18, weight=ft.FontWeight.BOLD, color="#1F538D"),
                search_field,
                list_hasil,
                ft.Divider(height=10),
                ft.Text("Keranjang Belanja", size=15, weight=ft.FontWeight.BOLD),
                list_keranjang,
                ft.Container(
                    bgcolor=ft.Colors.WHITE,
                    border_radius=12,
                    padding=14,
                    border=ft.Border.all(1, "#CBD5E1"),
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text("TOTAL:", size=16, weight=ft.FontWeight.BOLD),
                                    lbl_total,
                                ],
                            ),
                            bayar_field,
                            ft.Row(
                                spacing=8,
                                controls=[
                                    ft.OutlinedButton(
                                        "Batal",
                                        expand=True,
                                        on_click=lambda e: (cart.clear(), refresh_keranjang()),
                                    ),
                                    ft.Button(
                                        "BAYAR",
                                        bgcolor="#28a745",
                                        color=ft.Colors.WHITE,
                                        expand=True,
                                        on_click=proses_bayar,
                                    ),
                                ],
                            ),
                        ],
                    ),
                ),
            ],
        ),
    )

    def refresh():
        muat_hasil()
        refresh_keranjang()

    return view, refresh