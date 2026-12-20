import inspect
import os
import socket
import sys
import urllib.parse
from datetime import datetime
import flet as ft
import database
from utils import make_money_field, parse_nominal, show_snack, buka_dialog, tutup_dialog


def build_view_kasir(page: ft.Page, on_data_changed=None):
    cart = {}
    selected_customer = {"id": None, "nama": "", "no_wa": ""}

    search_field = ft.TextField(
        label="Cari barang / barcode...",
        prefix_icon=ft.Icons.SEARCH,
        border_radius=10,
        bgcolor=ft.Colors.WHITE,
        expand=True,
    )
    list_hasil = ft.ListView(height=180, spacing=6)

    # =========================================================================
    # AUTOCOMPLETE PELANGGAN + TOMBOL TAMBAH PELANGGAN
    # =========================================================================
    customer_search_field = ft.TextField(
        label="Pelanggan (ketik nama / WA)",
        hint_text="Kosongkan untuk pembeli umum",
        prefix_icon=ft.Icons.PERSON_SEARCH,
        border_radius=10,
        bgcolor=ft.Colors.WHITE,
        dense=True,
        expand=True,
    )
    customer_dropdown_list = ft.ListView(height=130, spacing=4)
    customer_dropdown_box = ft.Container(
        visible=False,
        bgcolor=ft.Colors.WHITE,
        border_radius=8,
        padding=6,
        border=ft.Border.all(1, "#CBD5E1"),
        content=customer_dropdown_list,
    )
    lbl_pelanggan_aktif = ft.Text(
        "Pelanggan: Umum (Tanpa data)",
        size=12,
        color="#495057",
        weight=ft.FontWeight.W_500,
    )

    def _bersihkan_wa(nomor: str) -> str:
        digits = "".join(ch for ch in (nomor or "") if ch.isdigit())
        if digits.startswith("0"):
            digits = "62" + digits[1:]
        return digits

    def _update_label_pelanggan():
        if selected_customer["id"] is not None:
            wa_part = f" ({selected_customer['no_wa']})" if selected_customer["no_wa"] else ""
            lbl_pelanggan_aktif.value = f"Pelanggan terpilih: {selected_customer['nama']}{wa_part}"
            lbl_pelanggan_aktif.color = "#198754"
        else:
            lbl_pelanggan_aktif.value = "Pelanggan: Umum (Tanpa data)"
            lbl_pelanggan_aktif.color = "#495057"

    def _pilih_pelanggan(cust_row):
        cid, nama, no_wa = cust_row
        selected_customer["id"] = cid
        selected_customer["nama"] = nama
        selected_customer["no_wa"] = no_wa or ""
        customer_search_field.value = f"{nama} ({no_wa})" if no_wa else nama
        customer_dropdown_box.visible = False
        _update_label_pelanggan()
        page.update()

    def _clear_pelanggan(e=None):
        selected_customer["id"] = None
        selected_customer["nama"] = ""
        selected_customer["no_wa"] = ""
        customer_search_field.value = ""
        customer_dropdown_box.visible = False
        _update_label_pelanggan()
        page.update()

    def muat_dropdown_pelanggan(e=None, force_show=False):
        kw = (customer_search_field.value or "").strip()
        if not kw and not force_show:
            customer_dropdown_box.visible = False
            page.update()
            return

        get_cust = getattr(database, "get_customers", None)
        if not callable(get_cust):
            customer_dropdown_box.visible = False
            page.update()
            return

        rows = get_cust(kw)
        customer_dropdown_list.controls.clear()

        if not rows:
            customer_dropdown_list.controls.append(
                ft.Text(
                    "Pelanggan tidak ditemukan. Klik '+' untuk menambah.",
                    size=12,
                    italic=True,
                    color="#6c757d",
                )
            )
        else:
            for row in rows[:10]:
                cid, nama, no_wa = row
                customer_dropdown_list.controls.append(
                    ft.Container(
                        bgcolor="#F8FAFC",
                        border_radius=6,
                        padding=ft.Padding.symmetric(horizontal=10, vertical=7),
                        border=ft.Border.all(1, "#E2E8F0"),
                        on_click=lambda ev, r=row: _pilih_pelanggan(r),
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Text(nama, weight=ft.FontWeight.W_600, size=13, expand=True),
                                ft.Text(no_wa or "-", size=12, color="#6c757d"),
                            ],
                        ),
                    )
                )

        customer_dropdown_box.visible = True
        page.update()

    def buka_dialog_tambah_pelanggan(e=None):
        f_nama = ft.TextField(
            label="Nama Pelanggan",
            value=(customer_search_field.value or "").strip(),
            autofocus=True,
            bgcolor=ft.Colors.WHITE,
        )
        f_wa = ft.TextField(
            label="Nomor WA",
            hint_text="Contoh: 081234567890",
            keyboard_type=ft.KeyboardType.PHONE,
            bgcolor=ft.Colors.WHITE,
        )

        def simpan_pelanggan(ev):
            nama = (f_nama.value or "").strip()
            wa = (f_wa.value or "").strip()
            if not nama:
                show_snack(page, "Nama pelanggan wajib diisi.", "#d9534f")
                return
            try:
                database.add_customer(nama, wa)
                rows = database.get_customers(nama)
                match = next((r for r in rows if r[1].lower() == nama.lower()), None)
                if match:
                    _pilih_pelanggan(match)
                else:
                    selected_customer["id"] = None
                    selected_customer["nama"] = nama
                    selected_customer["no_wa"] = wa
                    customer_search_field.value = f"{nama} ({wa})" if wa else nama
                    customer_dropdown_box.visible = False
                    _update_label_pelanggan()
                    page.update()
                tutup_dialog(page, dlg_cust)
                show_snack(page, f"Pelanggan '{nama}' ditambahkan & dipilih.")
                if on_data_changed:
                    on_data_changed()
            except Exception as ex:
                show_snack(page, f"Gagal menambah pelanggan: {ex}", "#d9534f")

        dlg_cust = ft.AlertDialog(
            modal=True,
            title=ft.Text("Tambah Pelanggan Baru"),
            content=ft.Column(
                tight=True,
                width=360,
                spacing=10,
                controls=[f_nama, f_wa],
            ),
            actions=[
                ft.TextButton("Batal", on_click=lambda ev: tutup_dialog(page, dlg_cust)),
                ft.Button(
                    "Simpan & Pilih",
                    bgcolor="#198754",
                    color=ft.Colors.WHITE,
                    icon=ft.Icons.PERSON_ADD,
                    on_click=simpan_pelanggan,
                ),
            ],
        )
        buka_dialog(page, dlg_cust)

    customer_search_field.on_change = muat_dropdown_pelanggan
    customer_search_field.on_focus = lambda e: muat_dropdown_pelanggan(force_show=True)

    list_keranjang = ft.Column(spacing=6)
    lbl_total = ft.Text("Rp 0", size=22, weight=ft.FontWeight.BOLD, color="#1F538D")
    bayar_field = make_money_field("Uang Bayar (Rp)")

    def hitung_total():
        return sum(item["subtotal"] for item in cart.values())

    def _simpan_transaksi_aman(items_snapshot, total, bayar):
        sig = inspect.signature(database.save_transaction)
        params = [p for p in sig.parameters.values() if p.kind != p.VAR_KEYWORD]
        if len(params) >= 4:
            return (
                database.save_transaction(
                    items_snapshot, total, bayar, customer_id=selected_customer["id"]
                )
                if "customer_id" in sig.parameters
                else database.save_transaction(
                    items_snapshot, total, bayar, selected_customer["id"]
                )
            )
        return database.save_transaction(items_snapshot, total, bayar)

    # =========================================================================
    # FORMAT NOTA & CETAK LANGSUNG KE PRINTER (TANPA SIMPAN FILE DI ANDROID)
    # =========================================================================
    def _susun_teks_nota(
        no_struk,
        items_snapshot,
        total,
        bayar,
        kembalian,
        waktu_str,
        cust_snapshot=None,
        include_printer=True,
    ):
        nama_toko = database.get_setting("store_name", "TOKO SERBA ADA")
        alamat_toko = database.get_setting("store_address", "")
        telp_toko = database.get_setting("store_phone", "")
        printer_name = database.get_setting("printer_name", "")

        cust = cust_snapshot or selected_customer
        nama_cust = cust.get("nama") or "Umum"
        wa_cust = cust.get("no_wa") or ""

        lebar = 32
        lines = [nama_toko.center(lebar)]
        if alamat_toko:
            lines.append(alamat_toko.center(lebar))
        if telp_toko:
            lines.append(f"Telp: {telp_toko}".center(lebar))

        lines.extend([
            "-" * lebar,
            f"No. Struk : {no_struk}",
            f"Waktu     : {waktu_str}",
            f"Pelanggan : {nama_cust}",
        ])
        if wa_cust:
            lines.append(f"WA        : {wa_cust}")
        if include_printer and printer_name:
            lines.append(f"Printer   : {printer_name}")
        lines.append("-" * lebar)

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
        return "\n".join(lines)

    def _kirim_raw_tcp_printer(ip: str, port: int, payload: bytes, timeout: float = 3.0):
        with socket.create_connection((ip, port), timeout=timeout) as sock:
            sock.sendall(payload)

    def cetak_nota_transaksi(
        no_struk, items_snapshot, total, bayar, kembalian, waktu_str, cust_snapshot=None, page=None
    ):
        nota_text = _susun_teks_nota(
            no_struk,
            items_snapshot,
            total,
            bayar,
            kembalian,
            waktu_str,
            cust_snapshot,
            include_printer=True,
        )
        escpos_payload = b"\x1b\x40" + nota_text.encode("utf-8", errors="replace") + b"\n\n\n\x1d\x56\x00"

        mode_printer = (database.get_setting("printer_mode", "tcp") or "tcp").strip().lower()

        # 0. Bluetooth: kirim payload ESC/POS ke aplikasi RawBT (gratis,
        # Play Store) lewat intent link. RawBT yang mencetak ke printer
        # Bluetooth yang sudah dipairing. Scan Bluetooth langsung tidak
        # bisa dilakukan dari APK Flet (tanpa jnius).
        if mode_printer == "bluetooth":
            if page is None:
                return False, "Cetak Bluetooth butuh halaman aktif. Gunakan tombol Cetak Nota di dialog hasil."
            import base64

            b64 = base64.b64encode(escpos_payload).decode("ascii")
            rawbt_url = f"intent:base64,{b64}#Intent;scheme=rawbt;package=ru.a402d.rawbtprinter;end"
            fn = getattr(page, "launch_url", None)
            if not callable(fn):
                return False, "Tidak bisa membuka RawBT di perangkat ini."
            try:
                fn(rawbt_url)
            except Exception as ex:
                return False, f"Gagal membuka RawBT: {ex}. Pastikan RawBT terpasang dari Play Store."
            return True, "Nota dikirim ke RawBT — pilih printer Bluetooth di RawBT bila diminta."

        printer_ip = (database.get_setting("printer_ip", "") or "").strip()
        printer_port_raw = (database.get_setting("printer_port", "9100") or "9100").strip()
        try:
            printer_port = int(printer_port_raw)
        except ValueError:
            printer_port = 9100

        # 1. Cetak via jaringan/Wi-Fi thermal printer (IP:Port)
        if printer_ip:
            try:
                _kirim_raw_tcp_printer(printer_ip, printer_port, escpos_payload)
                return True, f"Nota tercetak ke printer {printer_ip}:{printer_port}."
            except Exception as ex:
                return False, f"Gagal mencetak: printer {printer_ip}:{printer_port} tidak terjangkau ({ex})."

        # 2. Windows desktop: win32print / spooler
        if sys.platform == "win32":
            printer_name = (database.get_setting("printer_name", "") or "").strip()
            try:
                import win32print  # type: ignore

                target = printer_name or win32print.GetDefaultPrinter()
                if not target:
                    return False, "Gagal mencetak: tidak ada printer terhubung di Windows."
                handle = win32print.OpenPrinter(target)
                try:
                    win32print.StartDocPrinter(handle, 1, (f"Nota-{no_struk}", None, "RAW"))
                    try:
                        win32print.StartPagePrinter(handle)
                        win32print.WritePrinter(handle, escpos_payload)
                        win32print.EndPagePrinter(handle)
                    finally:
                        win32print.EndDocPrinter(handle)
                finally:
                    win32print.ClosePrinter(handle)
                return True, f"Nota tercetak ke printer {target}."
            except Exception as ex:
                return False, f"Gagal mencetak: tidak ada printer terhubung/aktif ({ex})."

        # 3. Android APK Flet: tidak ada jalur cetak lain yang cocok.
        if "ANDROID_ARGUMENT" in os.environ or os.path.exists("/system/build.prop"):
            return (
                False,
                "Tidak ada printer terhubung. Periksa jalur printer di Setting (TCP/IP atau Bluetooth via RawBT).",
            )

        return False, "Gagal mencetak: tidak ada printer terhubung."

    def _susun_pesan_wa(no_struk, items_snapshot, total, bayar, kembalian, waktu_str, cust_snapshot):
        nama_toko = database.get_setting("store_name", "TOKO SERBA ADA")
        alamat_toko = database.get_setting("store_address", "")
        telp_toko = database.get_setting("store_phone", "")
        nama_cust = cust_snapshot.get("nama") or "Pelanggan"

        lines = [f"*{nama_toko}*"]
        if alamat_toko:
            lines.append(alamat_toko)
        if telp_toko:
            lines.append(f"Telp: {telp_toko}")
        lines.extend([
            "",
            f"Halo *{nama_cust}*, berikut nota belanja Anda:",
            f"No. Struk: `{no_struk}`",
            f"Waktu: {waktu_str}",
            "--------------------------------",
        ])
        for it in items_snapshot:
            lines.append(f"• {it['nama']}")
            lines.append(f"  {it['qty']} x Rp {it['harga']:,} = Rp {it['subtotal']:,}")
        lines.extend([
            "--------------------------------",
            f"*TOTAL: Rp {total:,}*",
            f"Bayar: Rp {bayar:,}",
            f"Kembali: Rp {kembalian:,}",
            "",
            "Terima kasih atas kunjungan Anda.",
        ])
        return "\n".join(lines)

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
    # DIALOG 2: DETAIL HASIL PENJUALAN (KIRIM WA + CETAK PRINTER)
    # =========================================================================
    def tampilkan_hasil_penjualan(
        no_struk,
        items_snapshot,
        total,
        bayar,
        kembalian,
        waktu_skr,
        cust_snapshot,
        status_cetak="",
        cetak_ok=True,
    ):
        nama_toko = database.get_setting("store_name", "TOKO SERBA ADA")
        nama_cust = cust_snapshot.get("nama") or "Umum"
        wa_cust = cust_snapshot.get("no_wa") or ""
        wa_digits = _bersihkan_wa(wa_cust)

        # Nomor WA bisa diisi/diubah manual di dialog ini — berguna untuk
        # pembeli umum atau pelanggan yang nomornya belum tersimpan.
        f_wa_manual = ft.TextField(
            label="Nomor WA penerima",
            hint_text="Contoh: 081234567890",
            value=wa_cust,
            keyboard_type=ft.KeyboardType.PHONE,
            bgcolor=ft.Colors.WHITE,
            dense=True,
        )

        info_cust = f"Pelanggan: {nama_cust}" + (f" ({wa_cust})" if wa_cust else "")

        lbl_info_cetak = ft.Text(
            status_cetak,
            size=11,
            color="#198754" if cetak_ok else "#d9534f",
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
            ok, msg = cetak_nota_transaksi(
                no_struk, items_snapshot, total, bayar, kembalian, waktu_skr, cust_snapshot, page=page
            )
            lbl_info_cetak.color = "#198754" if ok else "#d9534f"
            lbl_info_cetak.value = msg
            show_snack(page, msg, "#198754" if ok else "#d9534f")
            dlg_hasil.update()

        async def _salin_clipboard(pesan: str) -> bool:
            for clip_attr in ("set_clipboard", "set_clipboard_async"):
                clip_fn = getattr(page, clip_attr, None)
                if callable(clip_fn):
                    try:
                        res = clip_fn(pesan)
                        if inspect.isawaitable(res):
                            await res
                        return True
                    except Exception:
                        pass
            return False

        async def _buka_url_wa(digits: str, pesan: str):
            encoded_text = urllib.parse.quote(pesan)
            wa_web_url = f"https://wa.me/{digits}?text={encoded_text}"
            copied = await _salin_clipboard(pesan)

            for attr in ("launch_url", "launch_url_async"):
                fn = getattr(page, attr, None)
                if callable(fn):
                    res = fn(wa_web_url)
                    if inspect.isawaitable(res):
                        await res
                    return True, copied

            return False, copied

        def kirim_nota_wa(ev):
            nomor_tujuan = _bersihkan_wa(f_wa_manual.value or wa_cust)
            if not nomor_tujuan:
                msg = "Masukkan nomor WA pelanggan dulu."
                lbl_info_cetak.color = "#d9534f"
                lbl_info_cetak.value = msg
                show_snack(page, msg, "#d9534f")
                dlg_hasil.update()
                return

            pesan = _susun_pesan_wa(
                no_struk, items_snapshot, total, bayar, kembalian, waktu_skr, cust_snapshot
            )

            async def _run():
                try:
                    launched, copied = await _buka_url_wa(nomor_tujuan, pesan)
                    if launched:
                        tampil_nomor = f_wa_manual.value or wa_cust
                        msg = (
                            f"Membuka WhatsApp ke {tampil_nomor} (teks nota juga disalin)."
                            if copied
                            else f"Membuka WhatsApp ke {tampil_nomor}..."
                        )
                        lbl_info_cetak.color = "#198754"
                        lbl_info_cetak.value = msg
                        show_snack(page, msg, "#198754")
                    elif copied:
                        msg = f"Teks nota disalin ke clipboard. Buka wa.me/{nomor_tujuan} untuk mengirim."
                        lbl_info_cetak.color = "#1F538D"
                        lbl_info_cetak.value = msg
                        show_snack(page, msg, "#1F538D")
                    else:
                        msg = f"Buka manual: https://wa.me/{nomor_tujuan}"
                        lbl_info_cetak.color = "#d9534f"
                        lbl_info_cetak.value = msg
                        show_snack(page, msg, "#d9534f")
                except Exception as ex:
                    msg = f"Gagal membuka WhatsApp: {ex}"
                    lbl_info_cetak.color = "#d9534f"
                    lbl_info_cetak.value = msg
                    show_snack(page, msg, "#d9534f")
                dlg_hasil.update()

            if hasattr(page, "run_task"):
                page.run_task(_run)
            else:
                msg = "Teks nota siap dikirim ke WhatsApp."
                lbl_info_cetak.color = "#1F538D"
                lbl_info_cetak.value = msg
                show_snack(page, msg, "#1F538D")
                dlg_hasil.update()

        actions_list = [
            ft.Button(
                "Kirim WA",
                icon=ft.Icons.CHAT,
                bgcolor="#198754",
                color=ft.Colors.WHITE,
                on_click=kirim_nota_wa,
            )
        ]
        actions_list.extend([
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
        ])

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
                    ft.Text(
                        f"No. Struk: {no_struk}\nWaktu: {waktu_skr}\n{info_cust}",
                        size=12,
                        color="#495057",
                    ),
                    f_wa_manual,
                    ft.Divider(height=6),
                    *item_rows,
                    ft.Divider(height=6),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text("Total Belanja", size=13),
                            ft.Text(f"Rp {total:,}", weight=ft.FontWeight.BOLD),
                        ],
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
            actions=actions_list,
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
        cust_snapshot = dict(selected_customer)

        def konfirmasi_simpan(ev):
            tutup_dialog(page, dlg_konfirmasi)
            try:
                no_struk, kembalian = _simpan_transaksi_aman(items_snapshot, total, bayar)
                waktu_skr = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cart.clear()
                bayar_field.value = ""
                _clear_pelanggan()
                refresh_keranjang()
                muat_hasil()
                if on_data_changed:
                    on_data_changed()

                auto_print = database.get_setting("auto_print_receipt", "0") == "1"
                status_cetak = ""
                cetak_ok = True
                if auto_print:
                    cetak_ok, status_cetak = cetak_nota_transaksi(
                        no_struk, items_snapshot, total, bayar, kembalian, waktu_skr, cust_snapshot, page=page
                    )
                    if not cetak_ok:
                        show_snack(page, status_cetak, "#d9534f")

                tampilkan_hasil_penjualan(
                    no_struk,
                    items_snapshot,
                    total,
                    bayar,
                    kembalian,
                    waktu_skr,
                    cust_snapshot,
                    status_cetak,
                    cetak_ok,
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
        nama_cust_prev = cust_snapshot.get("nama") or "Umum"

        dlg_konfirmasi = ft.AlertDialog(
            modal=True,
            title=ft.Text("Konfirmasi Pembayaran"),
            content=ft.Column(
                tight=True,
                scroll=ft.ScrollMode.AUTO,
                width=360,
                spacing=6,
                controls=[
                    ft.Text(f"Pelanggan: {nama_cust_prev}", size=12, weight=ft.FontWeight.W_600, color="#1F538D"),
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
                            ft.Text(f"Rp {kembalian_est:,}", size=13, weight=ft.FontWeight.BOLD, color="#198754"),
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
                ft.Row(
                    spacing=6,
                    controls=[
                        customer_search_field,
                        ft.IconButton(
                            icon=ft.Icons.PERSON_ADD,
                            icon_color="#FFFFFF",
                            bgcolor="#198754",
                            tooltip="Tambah Pelanggan",
                            on_click=buka_dialog_tambah_pelanggan,
                        ),
                        ft.IconButton(
                            icon=ft.Icons.CLOSE,
                            icon_color="#6c757d",
                            tooltip="Kosongkan Pelanggan (Umum)",
                            on_click=_clear_pelanggan,
                        ),
                    ],
                ),
                customer_dropdown_box,
                lbl_pelanggan_aktif,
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
        _update_label_pelanggan()

    return view, refresh