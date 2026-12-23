import os
import socket
from datetime import datetime
import flet as ft
import database
from utils import show_snack, cetak_bt_async, get_storage_dir, buka_dialog, tutup_dialog, ada_izin_semua_file, buka_pengaturan_akses_file, tanya_izin_publik, tampilkan_peringatan, VERSI_APLIKASI, bandingkan_versi, ambil_tag_rilis_terbaru, URL_HALAMAN_UNDUHAN


def _get_setting(key: str, default: str = "") -> str:
    fn = getattr(database, "get_setting", None)
    if callable(fn):
        val = fn(key, default)
        return "" if val is None else str(val)
    return default


def _set_setting(key: str, value: str) -> bool:
    fn = getattr(database, "set_setting", None) or getattr(database, "save_setting", None)
    if callable(fn):
        fn(key, value)
        return True
    return False


def _is_android() -> bool:
    return "ANDROID_ARGUMENT" in os.environ or os.path.exists("/system/build.prop")


def _teks_test_print(paper_mm: int, mode: str, mac: str, name: str, ip: str) -> str:
    lebar = 32 if paper_mm == 58 else 48
    toko = _get_setting("store_name", "TOKO SERBA ADA")
    return (
        f"{toko.center(lebar)}\n"
        f"{'TEST PRINT'.center(lebar)}\n"
        f"{'-' * lebar}\n"
        f"Mode   : {mode.upper()}\n"
        f"Kertas : {paper_mm} mm\n"
        f"Printer: {name or mac or ip or '-'}\n"
        f"{'-' * lebar}\n\n\n"
    )


def _perangkat_bt_paired():
    """Kembalikan (ok, devices, pesan). devices = list[(nama, mac)]."""
    try:
        from jnius import autoclass
    except Exception:
        return False, [], "Pindai Bluetooth hanya tersedia di HP Android (build dengan Pyjnius)."
    try:
        BluetoothAdapter = autoclass("android.bluetooth.BluetoothAdapter")
        adapter = BluetoothAdapter.getDefaultAdapter()
        if adapter is None:
            return False, [], "Perangkat ini tidak mendukung Bluetooth."
        if not adapter.isEnabled():
            return False, [], "Bluetooth mati. Nyalakan dulu di Pengaturan Bluetooth."
        paired = adapter.getBondedDevices()
        devices = []
        for d in paired.toArray():
            try:
                nama = d.getName() or "(tanpa nama)"
            except Exception:
                nama = "(tanpa nama)"
            try:
                mac = d.getAddress() or ""
            except Exception:
                mac = ""
            if mac:
                devices.append((nama, mac))
        return True, devices, f"{len(devices)} perangkat terpairing ditemukan."
    except Exception as ex:
        if "permission" in str(ex).lower():
            return False, [], "Izin Bluetooth belum diberikan. Ketuk Izinkan di dialog, lalu ketuk Pindai lagi."
        return False, [], f"Gagal membaca perangkat Bluetooth: {ex}"


def _minta_izin_bluetooth() -> str:
    """Minta izin BLUETOOTH_CONNECT bila belum diberikan.
    Kembalikan: 'diberikan' / 'diminta' / 'tidak-diketahui'."""
    try:
        import os

        from jnius import autoclass

        host_cls = os.getenv("MAIN_ACTIVITY_HOST_CLASS_NAME")
        if not host_cls:
            return "tidak-diketahui"
        activity = autoclass(host_cls).mActivity
        perm = "android.permission.BLUETOOTH_CONNECT"
        if activity.checkSelfPermission(perm) == 0:
            return "diberikan"
        activity.requestPermissions([perm], 1001)
        return "diminta"
    except Exception:
        return "tidak-diketahui"


def _test_print_payload(mode: str, mac: str, name: str, ip: str, port: int, paper_mm: int) -> tuple[bool, str]:
    teks = _teks_test_print(paper_mm, mode, mac, name, ip)
    payload = b"\x1b\x40" + teks.encode("utf-8", errors="replace") + b"\x1d\x56\x00"

    if mode == "tcp":
        if not ip:
            return False, "IP printer TCP belum diisi."
        try:
            with socket.create_connection((ip, port), timeout=3.0) as sock:
                sock.sendall(payload)
            return True, f"Test print terkirim ke {ip}:{port}."
        except Exception as ex:
            return False, f"Gagal test print TCP: {ex}"

    if mode == "usb":
        return False, "Test print USB belum didukung pada build APK Flet ini."

    return False, "Mode printer belum didukung pada build ini."


def _popup_update_tersedia(page: ft.Page, tag: str):
    """Popup 'pembaruan tersedia' yang mudah ditutup: tombol Tutup yang jelas
    dan tombol Unduh yang membuka halaman unduhan."""
    dlg = ft.AlertDialog(
        modal=True,
        title=ft.Text("Pembaruan tersedia"),
        content=ft.Text(
            f"BukuTuku {tag} sudah tersedia. Versi terpasang: v{VERSI_APLIKASI}.\n\n"
            "Unduh versi terbaru dari halaman unduhan."
        ),
        actions=[
            ft.TextButton("Tutup", on_click=lambda e: tutup_dialog(page, dlg)),
            ft.Button(
                "Unduh",
                bgcolor="#1F538D",
                color=ft.Colors.WHITE,
                action=ft.OpenUrl(URL_HALAMAN_UNDUHAN),
                on_click=lambda e: tutup_dialog(page, dlg),
            ),
        ],
    )
    buka_dialog(page, dlg)


def _periksa_pembaruan_manual(page: ft.Page):
    """Cek pembaruan dari tombol di Pengaturan (manual): selalu beri kabar."""
    def _kerja():
        tag = ambil_tag_rilis_terbaru(timeout=8)
        if tag is None:
            tampilkan_peringatan(
                page,
                "Tidak dapat memeriksa pembaruan",
                "Periksa koneksi internet lalu coba lagi.",
            )
            return
        if bandingkan_versi(tag, VERSI_APLIKASI) > 0:
            _popup_update_tersedia(page, tag)
        else:
            tampilkan_peringatan(
                page,
                "Sudah versi terbaru",
                f"Aplikasi sudah memakai versi terbaru (v{VERSI_APLIKASI}).",
            )

    try:
        page.run_thread(_kerja)
    except Exception:
        _kerja()


def cek_pembaruan_otomatis(page: ft.Page):
    """Cek pembaruan mingguan saat aplikasi dibuka. Diam bila tidak ada update.

    Hanya berjalan bila sudah >=7 hari sejak cek terakhir yang BERHASIL dan
    hanya bila ada internet. Dijalankan di thread latar agar UI tidak membeku.
    """
    try:
        terakhir = (database.get_setting("terakhir_cek_pembaruan", "") or "").strip()
        if terakhir:
            try:
                tgl_terakhir = datetime.strptime(terakhir, "%Y-%m-%d").date()
                if (datetime.now().date() - tgl_terakhir).days < 7:
                    return
            except ValueError:
                pass
    except Exception:
        return

    def _kerja():
        tag = ambil_tag_rilis_terbaru(timeout=8)
        if tag is None:
            return  # gagal (mis. tidak ada internet): diam, coba lagi di peluncuran berikut
        try:
            database.set_setting("terakhir_cek_pembaruan", datetime.now().strftime("%Y-%m-%d"))
        except Exception:
            pass
        if bandingkan_versi(tag, VERSI_APLIKASI) > 0:
            _popup_update_tersedia(page, tag)

    try:
        page.run_thread(_kerja)
    except Exception:
        _kerja()


def build_view_pengaturan(page: ft.Page, on_data_changed=None):
    state = {
        "mode": (_get_setting("printer_mode", "tcp") or "tcp").lower(),
        "paper": int(_get_setting("printer_paper_mm", "58") or "58"),
        "mac": (_get_setting("printer_mac", "") or "").upper(),
        "name": _get_setting("printer_name", "") or "",
        "bt_devices": [],
    }
    if state["mode"] not in ("bluetooth", "usb", "tcp"):
        state["mode"] = "tcp"
    if state["paper"] not in (58, 80):
        state["paper"] = 58

    f_store_name = ft.TextField(
        label="Nama Toko",
        value=_get_setting("store_name", "TOKO SERBA ADA"),
        bgcolor=ft.Colors.WHITE,
    )
    f_store_address = ft.TextField(
        label="Alamat Toko",
        value=_get_setting("store_address", ""),
        bgcolor=ft.Colors.WHITE,
    )
    f_store_phone = ft.TextField(
        label="Telepon / WA Toko",
        value=_get_setting("store_phone", ""),
        bgcolor=ft.Colors.WHITE,
    )

    f_printer_ip = ft.TextField(
        label="IP Printer TCP/Wi-Fi",
        hint_text="Contoh: 192.168.1.100",
        value=_get_setting("printer_ip", ""),
        bgcolor=ft.Colors.WHITE,
    )
    f_printer_port = ft.TextField(
        label="Port TCP",
        value=_get_setting("printer_port", "9100"),
        keyboard_type=ft.KeyboardType.NUMBER,
        bgcolor=ft.Colors.WHITE,
    )
    f_bt_name = ft.TextField(
        label="Nama Printer (opsional)",
        value=state["name"],
        bgcolor=ft.Colors.WHITE,
    )
    f_bt_mac = ft.TextField(
        label="MAC Address (opsional)",
        hint_text="Contoh: 66:32:43:XX:XX:XX",
        value=state["mac"],
        bgcolor=ft.Colors.WHITE,
    )

    sw_auto_print = ft.Switch(
        label="Cetak setelah transaksi",
        value=_get_setting("auto_print_receipt", "0") == "1",
    )

    lbl_bt_info = ft.Text(
        "Cetak langsung ke printer Bluetooth yang dipilih. Pairing printer di Pengaturan Bluetooth Android.",
        size=12,
        color="#6c757d",
    )
    list_bt_devices = ft.Column(spacing=6)

    def _style_mode_buttons():
        modes = [
            ("bluetooth", btn_mode_bt),
            ("usb", btn_mode_usb),
            ("tcp", btn_mode_tcp),
        ]
        for key, btn in modes:
            active = state["mode"] == key
            btn.bgcolor = "#1F538D" if active else "#F8FAFC"
            btn.color = ft.Colors.WHITE if active else "#1E293B"

    def _style_paper_buttons():
        for val, btn in ((58, btn_paper_58), (80, btn_paper_80)):
            active = state["paper"] == val
            btn.bgcolor = "#1F538D" if active else "#F8FAFC"
            btn.color = ft.Colors.WHITE if active else "#1E293B"

    panel_bt = ft.Column(spacing=8, visible=state["mode"] == "bluetooth")
    panel_usb = ft.Container(
        visible=state["mode"] == "usb",
        bgcolor="#F8FAFC",
        border_radius=8,
        padding=10,
        border=ft.Border.all(1, "#CBD5E1"),
        content=ft.Text(
            "Jalur USB dipilih. Koneksi USB OTG langsung pada APK Flet belum tersedia; gunakan TCP/IP.",
            size=12,
            color="#495057",
        ),
    )
    panel_tcp = ft.Column(spacing=8, visible=state["mode"] == "tcp", controls=[f_printer_ip, f_printer_port])

    def _render_bt_devices():
        list_bt_devices.controls.clear()
        nama_tersimpan = (f_bt_name.value or state["name"]).strip()
        mac_tersimpan = (f_bt_mac.value or state["mac"]).strip().upper()
        if nama_tersimpan or mac_tersimpan:
            list_bt_devices.controls.append(
                ft.Container(
                    bgcolor="#EAF7EE",
                    border_radius=8,
                    padding=10,
                    border=ft.Border.all(1, "#198754"),
                    content=ft.Row(
                        spacing=8,
                        controls=[
                            ft.Icon(ft.Icons.CHECK_CIRCLE, color="#198754"),
                            ft.Column(
                                spacing=1,
                                expand=True,
                                controls=[
                                    ft.Text(nama_tersimpan or "(tanpa nama)", weight=ft.FontWeight.W_600, size=13),
                                    ft.Text(mac_tersimpan or "-", size=12, color="#495057"),
                                    ft.Text("Printer terpilih", size=11, color="#198754"),
                                ],
                            ),
                        ],
                    ),
                )
            )
        for nama, mac in state.get("bt_devices", []):
            def _pilih(nama_p=nama, mac_p=mac):
                def handler(ev):
                    f_bt_name.value = nama_p
                    f_bt_mac.value = mac_p
                    state["name"] = nama_p
                    state["mac"] = mac_p
                    _set_setting("printer_name", nama_p)
                    _set_setting("printer_mac", mac_p)
                    lbl_bt_info.value = f"Printer dipilih: {nama_p} ({mac_p})."
                    lbl_bt_info.color = "#198754"
                    _render_bt_devices()
                    page.update()
                    show_snack(page, f"Printer '{nama_p}' dipilih.")
                return handler

            list_bt_devices.controls.append(
                ft.Container(
                    bgcolor=ft.Colors.WHITE,
                    border_radius=8,
                    padding=10,
                    border=ft.Border.all(1, "#E2E8F0"),
                    on_click=_pilih(),
                    content=ft.Row(
                        spacing=8,
                        controls=[
                            ft.Icon(ft.Icons.PRINT, color="#1F538D"),
                            ft.Column(
                                spacing=1,
                                expand=True,
                                controls=[
                                    ft.Text(nama, weight=ft.FontWeight.W_600, size=13),
                                    ft.Text(mac, size=12, color="#495057"),
                                ],
                            ),
                        ],
                    ),
                )
            )
        list_bt_devices.controls.extend([
            ft.Text(
                "Cetak langsung ke printer yang dipilih di bawah — tanpa aplikasi tambahan. "
                "Pastikan printer sudah dipairing dan menyala.",
                size=11,
                color="#6c757d",
                italic=True,
            ),
        ])
        page.update()

    def muat_perangkat_bluetooth(request_if_off: bool = False):
        lbl_bt_info.value = (
            "Ketuk Pindai untuk melihat printer Bluetooth yang terpairing, "
            "lalu ketuk salah satu untuk memilihnya."
        )
        lbl_bt_info.color = "#6c757d"
        _render_bt_devices()

    def pindai_perangkat_bt(e=None):
        izin = _minta_izin_bluetooth()
        if izin == "diminta":
            lbl_bt_info.value = "Izin Bluetooth diminta — ketuk Izinkan di dialog yang muncul, lalu ketuk Pindai lagi."
            lbl_bt_info.color = "#1F538D"
            page.update()
            return
        ok, devices, msg = _perangkat_bt_paired()
        lbl_bt_info.value = msg
        lbl_bt_info.color = "#198754" if ok else "#d9534f"
        if ok:
            state["bt_devices"] = devices
        _render_bt_devices()
        page.update()

    def pilih_mode_printer(mode: str):
        state["mode"] = mode
        panel_bt.visible = mode == "bluetooth"
        panel_usb.visible = mode == "usb"
        panel_tcp.visible = mode == "tcp"
        _style_mode_buttons()
        _set_setting("printer_mode", mode)
        _perbarui_aksi_test_print()
        if mode == "bluetooth":
            muat_perangkat_bluetooth(request_if_off=False)
        else:
            page.update()

    def pilih_kertas(mm: int):
        state["paper"] = mm
        _style_paper_buttons()
        _set_setting("printer_paper_mm", str(mm))
        _perbarui_aksi_test_print()
        page.update()

    btn_mode_bt = ft.Button("BT", icon=ft.Icons.BLUETOOTH, expand=True, on_click=lambda e: pilih_mode_printer("bluetooth"))
    btn_mode_usb = ft.Button("USB", icon=ft.Icons.USB, expand=True, on_click=lambda e: pilih_mode_printer("usb"))
    btn_mode_tcp = ft.Button("TCP/IP", icon=ft.Icons.LAN, expand=True, on_click=lambda e: pilih_mode_printer("tcp"))

    btn_paper_58 = ft.Button("58 mm", expand=True, on_click=lambda e: pilih_kertas(58))
    btn_paper_80 = ft.Button("80 mm", expand=True, on_click=lambda e: pilih_kertas(80))

    btn_refresh_bt = ft.IconButton(
        icon=ft.Icons.REFRESH,
        bgcolor="#1F538D",
        icon_color=ft.Colors.WHITE,
        tooltip="Cek status Bluetooth",
        on_click=lambda e: muat_perangkat_bluetooth(request_if_off=False),
    )

    btn_pindai_bt = ft.Button(
        "Pindai Perangkat Bluetooth",
        icon=ft.Icons.BLUETOOTH,
        bgcolor="#1F538D",
        color=ft.Colors.WHITE,
        expand=True,
        on_click=pindai_perangkat_bt,
    )

    panel_bt.controls = [
        ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            controls=[
                ft.Container(expand=True, content=lbl_bt_info),
                btn_refresh_bt,
            ],
        ),
        f_bt_name,
        f_bt_mac,
        btn_pindai_bt,
        list_bt_devices,
    ]

    def do_test_print(e):
        if state["mode"] == "bluetooth":
            mac = (f_bt_mac.value or state["mac"]).strip().upper()
            nama = (f_bt_name.value or state["name"]).strip()
            if not mac:
                show_snack(page, "Pilih printer Bluetooth dulu (ketuk Pindai Perangkat Bluetooth).", "#d9534f")
                return
            teks = _teks_test_print(
                state["paper"],
                "bluetooth",
                mac,
                nama,
                (f_printer_ip.value or "").strip(),
            )
            payload = b"\x1b\x40" + teks.encode("utf-8", errors="replace") + b"\x1d\x56\x00"
            show_snack(page, "Menghubungkan ke printer…", "#1F538D")
            cetak_bt_async(
                page,
                payload,
                mac,
                lambda ok, msg: show_snack(page, msg, "#198754" if ok else "#d9534f"),
            )
            return
        try:
            port_val = int((f_printer_port.value or "9100").strip() or "9100")
        except ValueError:
            port_val = 9100
        ok, msg = _test_print_payload(
            mode=state["mode"],
            mac=(f_bt_mac.value or state["mac"]).strip().upper(),
            name=(f_bt_name.value or state["name"]).strip(),
            ip=(f_printer_ip.value or "").strip(),
            port=port_val,
            paper_mm=state["paper"],
        )
        show_snack(page, msg, "#198754" if ok else "#d9534f")

    def _perbarui_aksi_test_print():
        # TEST PRINT selalu lewat on_click (do_test_print). Untuk Bluetooth,
        # cetak langsung via soket — tombol ini tidak punya aksi OpenUrl.
        btn_test_print.action = None

    def simpan_semua(e):
        try:
            port_val = int((f_printer_port.value or "9100").strip() or "9100")
        except ValueError:
            port_val = 9100

        state["name"] = (f_bt_name.value or "").strip()
        state["mac"] = (f_bt_mac.value or "").strip().upper()

        ok = (
            _set_setting("store_name", (f_store_name.value or "").strip() or "TOKO SERBA ADA")
            and _set_setting("store_address", (f_store_address.value or "").strip())
            and _set_setting("store_phone", (f_store_phone.value or "").strip())
            and _set_setting("printer_mode", state["mode"])
            and _set_setting("printer_paper_mm", str(state["paper"]))
            and _set_setting("printer_name", state["name"])
            and _set_setting("printer_mac", state["mac"])
            and _set_setting("printer_ip", (f_printer_ip.value or "").strip())
            and _set_setting("printer_port", str(port_val))
            and _set_setting("auto_print_receipt", "1" if sw_auto_print.value else "0")
        )
        if not ok:
            show_snack(page, "Fungsi set_setting/save_setting di database.py belum ada.", "#d9534f")
            return
        _perbarui_aksi_test_print()
        show_snack(page, "Pengaturan tersimpan.")
        if callable(on_data_changed):
            on_data_changed()

    _style_mode_buttons()
    _style_paper_buttons()

    btn_test_print = ft.Button(
        "TEST PRINT",
        icon=ft.Icons.PRINT,
        bgcolor="#1F538D",
        color=ft.Colors.WHITE,
        on_click=do_test_print,
    )

    _perbarui_aksi_test_print()

    # =========================================================================
    # DATABASE: Export / Import / Hapus (backup otomatis sebelum hapus)
    # =========================================================================
    lbl_db_status = ft.Text("", size=12, color="#6c757d")

    def _set_db_status(pesan, warna="#198754"):
        """Tampilkan teks status di kartu Database (hijau = berhasil)."""
        lbl_db_status.value = pesan
        lbl_db_status.color = warna
        try:
            lbl_db_status.update()
        except Exception:
            pass

    def _export_database_file():
        """Salin toserba.db ke BukuTuku/Database/ dengan nama bertimestamp.
        Kembalikan (True, path) bila berhasil, (False, pesan error) bila gagal."""
        try:
            folder = get_storage_dir("Database")
            os.makedirs(folder, exist_ok=True)
            nama = f"BukuTuku_backup_{datetime.now().strftime('%Y-%m-%d_%H%M')}.db"
            path = os.path.join(folder, nama)
            database.export_database(path)
            return True, path
        except Exception as ex:
            return False, str(ex)

    def _pulihkan_tombol_export():
        btn_export_db.disabled = False
        btn_export_db.text = "Export Database"
        btn_export_db.update()

    def export_database_ui(e):
        btn_export_db.disabled = True
        btn_export_db.text = "Mengekspor..."
        btn_export_db.update()
        tanya_izin_publik(page, _eksekusi_export, on_batal=_pulihkan_tombol_export)

    def _eksekusi_export(ke_publik):
        try:
            ok, info = _export_database_file()
            if ok:
                _set_db_status(f"✓ Export berhasil: {info}")
                show_snack(page, f"Database berhasil di-export ke:\n{info}")
            else:
                _set_db_status(f"Gagal export database: {info}", "#d9534f")
                show_snack(page, f"Gagal export database: {info}", "#d9534f")
        finally:
            _pulihkan_tombol_export()

    def _konfirmasi_import(path_terpilih):
        """Dialog konfirmasi sebelum database saat ini diganti file pilihan."""

        def eksekusi(dlg2):
            try:
                database.import_database(path_terpilih)
                tutup_dialog(page, dlg2)
                if callable(on_data_changed):
                    on_data_changed()
                _set_db_status(f"✓ Import berhasil: {path_terpilih}")
                show_snack(page, "Database berhasil di-import. Semua tampilan diperbarui.")
            except Exception as ex:
                tutup_dialog(page, dlg2)
                _set_db_status(f"Gagal import database: {ex}", "#d9534f")
                show_snack(page, f"Gagal import database: {ex}", "#d9534f")

        dlg2 = ft.AlertDialog(
            modal=True,
            title=ft.Text("Import Database?"),
            content=ft.Text(
                f"File: {path_terpilih}\n\n"
                "Seluruh data saat ini (produk, transaksi, kas, pelanggan) akan "
                "DIGANTI dengan isi file ini. Pastikan sudah export backup "
                "terlebih dahulu."
            ),
            actions=[
                ft.TextButton("Batal", on_click=lambda ev: tutup_dialog(page, dlg2)),
                ft.Button(
                    "Ya, Ganti Database",
                    bgcolor="#d9534f",
                    color=ft.Colors.WHITE,
                    on_click=lambda ev: eksekusi(dlg2),
                ),
            ],
        )
        buka_dialog(page, dlg2)

    def import_database_ui(e):
        """Jelajahi folder untuk memilih file backup .db (file explorer dalam aplikasi).

        FilePicker tidak dipakai: kontrol itu tidak dikenali client Flet di
        APK ini ("Unknown control: FilePicker"). Mulai dari folder Database
        publik (atau folder aplikasi bila izin belum ada); ketuk folder untuk
        masuk, ketuk file .db untuk memilih. Batas atas: /storage/emulated/0.
        """
        btn_import_db.disabled = True
        btn_import_db.text = "Membuka..."
        btn_import_db.update()
        _set_db_status("Pilih file backup .db untuk di-import.", "#6c757d")

        folder_awal = get_storage_dir("Database")
        mode_publik = folder_awal.startswith("/storage/emulated/0")
        akar = "/storage/emulated/0" if mode_publik else folder_awal
        jalan = [folder_awal]

        lbl_jalan = ft.Text(folder_awal, size=12, color="#6c757d")
        daftar_list = ft.ListView(height=280, spacing=4)

        f_path_manual = ft.TextField(
            label="Atau ketik path file .db lengkap",
            hint_text="/storage/emulated/0/BukuTuku/Database/BukuTuku_backup_....db",
        )

        def pilih_manual(ev):
            path_terpilih = (f_path_manual.value or "").strip()
            if not path_terpilih:
                show_snack(page, "Isi dulu path file .db yang mau di-import.", "#d9534f")
                return
            tutup_dialog(page, dlg)
            _konfirmasi_import(path_terpilih)

        def _baris_entri(nama, adalah_folder, path_target):
            def _ketuk(ev):
                if adalah_folder:
                    jalan[0] = path_target
                    _muat_daftar()
                else:
                    tutup_dialog(page, dlg)
                    _konfirmasi_import(path_target)

            return ft.Container(
                bgcolor="#F8FAFC",
                border_radius=8,
                padding=10,
                border=ft.Border.all(1, "#E2E8F0"),
                on_click=_ketuk,
                content=ft.Row(
                    spacing=8,
                    controls=[
                        ft.Icon(
                            ft.Icons.FOLDER if adalah_folder else ft.Icons.DESCRIPTION,
                            color="#1F538D" if adalah_folder else "#198754",
                        ),
                        ft.Text(nama, size=13, expand=True),
                    ],
                ),
            )

        def _muat_daftar():
            dir_saat_ini = jalan[0]
            lbl_jalan.value = dir_saat_ini
            entri_tampil = []
            if os.path.abspath(dir_saat_ini) != os.path.abspath(akar):
                entri_tampil.append(_baris_entri("..", True, os.path.dirname(dir_saat_ini)))
            try:
                semua = sorted(os.listdir(dir_saat_ini))
            except Exception:
                semua = []
            for nama in semua:
                path_penuh = os.path.join(dir_saat_ini, nama)
                if os.path.isdir(path_penuh):
                    entri_tampil.append(_baris_entri(nama, True, path_penuh))
            for nama in sorted(
                [n for n in semua if n.lower().endswith(".db") and os.path.isfile(os.path.join(dir_saat_ini, n))],
                reverse=True,
            ):
                entri_tampil.append(_baris_entri(nama, False, os.path.join(dir_saat_ini, nama)))
            if not entri_tampil:
                entri_tampil.append(
                    ft.Text("Tidak ada folder atau file .db di sini.", size=12, color="#6c757d")
                )
            daftar_list.controls = entri_tampil
            try:
                dlg.update()
            except Exception:
                pass

        def _buka_izin(ev):
            ok, pesan = buka_pengaturan_akses_file()
            show_snack(page, pesan, "#198754" if ok else "#d9534f")

        isi = [lbl_jalan, daftar_list]
        if not mode_publik:
            isi.append(
                ft.Text(
                    "Izin akses file belum diberikan — menampilkan folder aplikasi. "
                    "Backup di Internal Storage/BukuTuku tidak terlihat di sini; "
                    "berikan izin agar folder itu bisa dijelajahi.",
                    size=12,
                    color="#d9534f",
                )
            )
            isi.append(
                ft.Button(
                    "Buka Pengaturan Akses File",
                    icon=ft.Icons.FOLDER_OPEN,
                    bgcolor="#1F538D",
                    color=ft.Colors.WHITE,
                    on_click=_buka_izin,
                )
            )
        isi.append(ft.Divider(height=4))
        isi.append(f_path_manual)
        isi.append(
            ft.Button(
                "Import dari Path di Atas",
                bgcolor="#198754",
                color=ft.Colors.WHITE,
                on_click=pilih_manual,
            )
        )

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Import Database"),
            content=ft.Column(isi, spacing=8, tight=True, scroll=ft.ScrollMode.AUTO),
            actions=[
                ft.TextButton("Tutup", on_click=lambda ev: tutup_dialog(page, dlg)),
            ],
        )
        buka_dialog(page, dlg)
        _muat_daftar()
        btn_import_db.disabled = False
        btn_import_db.text = "Import Database"
        btn_import_db.update()

    def hapus_database(e):
        btn_hapus_db.disabled = True
        btn_hapus_db.text = "Menghapus..."
        btn_hapus_db.update()

        def _pulihkan():
            btn_hapus_db.disabled = False
            btn_hapus_db.text = "Hapus Database"
            btn_hapus_db.update()

        def _batal(ev):
            tutup_dialog(page, dlg)
            _pulihkan()

        def eksekusi(dlg2):
            try:
                ok, info = _export_database_file()
                if not ok:
                    tutup_dialog(page, dlg2)
                    _set_db_status(f"Backup otomatis gagal, penghapusan dibatalkan: {info}", "#d9534f")
                    show_snack(
                        page,
                        f"Backup otomatis gagal, penghapusan dibatalkan: {info}",
                        "#d9534f",
                    )
                    return
                try:
                    database.clear_database()
                    tutup_dialog(page, dlg2)
                    if callable(on_data_changed):
                        on_data_changed()
                    _set_db_status(f"✓ Database dikosongkan. Backup tersimpan di: {info}")
                    show_snack(page, f"Database dikosongkan. Backup tersimpan di:\n{info}")
                except Exception as ex:
                    tutup_dialog(page, dlg2)
                    _set_db_status(f"Gagal menghapus database: {ex}", "#d9534f")
                    show_snack(page, f"Gagal menghapus database: {ex}", "#d9534f")
            finally:
                _pulihkan()

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Hapus Semua Data?"),
            content=ft.Text(
                "Seluruh produk, stok, transaksi, arus kas, dan pelanggan akan "
                "DIHAPUS PERMANEN.\n\n"
                "Sebelum dihapus, database otomatis di-export sebagai backup "
                "ke folder BukuTuku/Database/."
            ),
            actions=[
                ft.TextButton("Batal", on_click=_batal),
                ft.Button(
                    "Ya, Hapus Semua",
                    bgcolor="#d9534f",
                    color=ft.Colors.WHITE,
                    on_click=lambda ev: eksekusi(dlg),
                ),
            ],
        )
        buka_dialog(page, dlg)

    btn_export_db = ft.Button(
        "Export Database",
        icon=ft.Icons.UPLOAD,
        bgcolor="#1F538D",
        color=ft.Colors.WHITE,
        expand=True,
        on_click=export_database_ui,
    )
    btn_import_db = ft.Button(
        "Import Database",
        icon=ft.Icons.DOWNLOAD,
        bgcolor="#198754",
        color=ft.Colors.WHITE,
        expand=True,
        on_click=import_database_ui,
    )
    btn_hapus_db = ft.Button(
        "Hapus Database",
        icon=ft.Icons.DELETE_FOREVER,
        bgcolor="#d9534f",
        color=ft.Colors.WHITE,
        expand=True,
        on_click=hapus_database,
    )

    # =========================================================================
    # PENYIMPANAN FILE: izin akses semua file (Android 11+)
    # =========================================================================
    lbl_storage_status = ft.Text("", size=12, color="#6c757d")

    def _perbarui_status_penyimpanan():
        """Periksa apakah folder publik /storage/emulated/0/BukuTuku bisa ditulis."""
        if not os.path.isdir("/storage/emulated/0"):
            lbl_storage_status.value = (
                "Mode desktop: file tersimpan di folder aplikasi."
            )
            lbl_storage_status.color = "#6c757d"
        elif ada_izin_semua_file():
            lbl_storage_status.value = (
                "File tersimpan di Internal Storage/BukuTuku "
                "(Laporan, Riwayat, Database) dan terlihat di File Manager."
            )
            lbl_storage_status.color = "#198754"
        else:
            lbl_storage_status.value = (
                "Aplikasi belum punya izin akses file: file sementara tersimpan "
                "di folder privat aplikasi dan tidak terlihat di File Manager. "
                'Ketuk "Buka Pengaturan Akses File", aktifkan "Izinkan akses '
                'ke semua file", lalu kembali dan ketuk "Periksa Lagi".'
            )
            lbl_storage_status.color = "#d9534f"
        try:
            lbl_storage_status.update()
        except Exception:
            pass

    def buka_izin_file(e):
        ok, pesan = buka_pengaturan_akses_file()
        show_snack(page, pesan, "#198754" if ok else "#d9534f")

    _perbarui_status_penyimpanan()

    view = ft.Container(
        padding=12,
        expand=True,
        content=ft.Column(
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            controls=[
                ft.Text("Pengaturan", size=18, weight=ft.FontWeight.BOLD, color="#1F538D"),
                ft.Container(
                    bgcolor=ft.Colors.WHITE,
                    border_radius=12,
                    padding=14,
                    border=ft.Border.all(1, "#E2E8F0"),
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("Jalur Printer POS Thermal", size=15, weight=ft.FontWeight.BOLD, color="#1F538D"),
                            ft.Row(spacing=6, controls=[btn_mode_bt, btn_mode_usb, btn_mode_tcp]),
                            ft.Text("Kertas Printer / WhatsApp", size=13, weight=ft.FontWeight.W_600),
                            ft.Row(spacing=6, controls=[btn_paper_58, btn_paper_80]),
                            sw_auto_print,
                            ft.Divider(height=4),
                            panel_bt,
                            panel_usb,
                            panel_tcp,
                            btn_test_print,
                        ],
                    ),
                ),
                ft.Container(
                    bgcolor=ft.Colors.WHITE,
                    border_radius=12,
                    padding=14,
                    border=ft.Border.all(1, "#E2E8F0"),
                    content=ft.Column(
                        spacing=10,
                        controls=[
                            ft.Text("Profil Toko", size=15, weight=ft.FontWeight.BOLD, color="#1F538D"),
                            f_store_name,
                            f_store_address,
                            f_store_phone,
                        ],
                    ),
                ),
                ft.Container(
                    bgcolor=ft.Colors.WHITE,
                    border_radius=12,
                    padding=14,
                    border=ft.Border.all(1, "#E2E8F0"),
                    content=ft.Column(
                        spacing=10,
                        controls=[
                            ft.Text("Database", size=15, weight=ft.FontWeight.BOLD, color="#1F538D"),
                            ft.Text(
                                "Backup database tersimpan di folder BukuTuku/Database/ (penyimpanan internal HP).",
                                size=12,
                                color="#6c757d",
                            ),
                            ft.Row(
                                spacing=8,
                                controls=[btn_export_db, btn_import_db],
                            ),
                            btn_hapus_db,
                            lbl_db_status,
                        ],
                    ),
                ),
                ft.Container(
                    bgcolor=ft.Colors.WHITE,
                    border_radius=12,
                    padding=14,
                    border=ft.Border.all(1, "#E2E8F0"),
                    content=ft.Column(
                        spacing=10,
                        controls=[
                            ft.Text("Penyimpanan File", size=15, weight=ft.FontWeight.BOLD, color="#1F538D"),
                            lbl_storage_status,
                            ft.Row(
                                spacing=8,
                                controls=[
                                    ft.Button(
                                        "Buka Pengaturan Akses File",
                                        icon=ft.Icons.FOLDER_OPEN,
                                        bgcolor="#1F538D",
                                        color=ft.Colors.WHITE,
                                        expand=True,
                                        on_click=buka_izin_file,
                                    ),
                                    ft.Button(
                                        "Periksa Lagi",
                                        bgcolor=ft.Colors.WHITE,
                                        color="#1F538D",
                                        style=ft.ButtonStyle(side=ft.BorderSide(1, "#1F538D")),
                                        expand=True,
                                        on_click=lambda e: _perbarui_status_penyimpanan(),
                                    ),
                                ],
                            ),
                        ],
                    ),
                ),
                ft.Container(
                    bgcolor=ft.Colors.WHITE,
                    border_radius=12,
                    padding=14,
                    border=ft.Border.all(1, "#E2E8F0"),
                    content=ft.Column(
                        spacing=10,
                        controls=[
                            ft.Text("Tentang BukuTuku", size=15, weight=ft.FontWeight.BOLD, color="#1F538D"),
                            ft.Text(
                                f"BukuTuku v{VERSI_APLIKASI} \u2014 aplikasi kasir & stok untuk toko kelontong / UMKM. "
                                "Gratis, bisa dipakai tanpa internet.",
                                size=12,
                                color="#495057",
                            ),
                            ft.Button(
                                "Halaman Unduhan BukuTuku",
                                icon=ft.Icons.OPEN_IN_NEW,
                                bgcolor="#1F538D",
                                color=ft.Colors.WHITE,
                                expand=True,
                                action=ft.OpenUrl("https://angga-r99.github.io/bukutuku/"),
                            ),
                            ft.Text(
                                "angga-r99.github.io/bukutuku",
                                size=12,
                                color="#6c757d",
                            ),
                            ft.Button(
                                "Periksa Pembaruan",
                                icon=ft.Icons.SYSTEM_UPDATE,
                                bgcolor=ft.Colors.WHITE,
                                color="#1F538D",
                                style=ft.ButtonStyle(side=ft.BorderSide(1, "#1F538D")),
                                expand=True,
                                on_click=lambda e: _periksa_pembaruan_manual(page),
                            ),
                        ],
                    ),
                ),
                ft.Button(
                    "Simpan Pengaturan",
                    icon=ft.Icons.SAVE,
                    bgcolor="#198754",
                    color=ft.Colors.WHITE,
                    on_click=simpan_semua,
                ),
            ],
        ),
    )

    def refresh():
        f_store_name.value = _get_setting("store_name", "TOKO SERBA ADA")
        f_store_address.value = _get_setting("store_address", "")
        f_store_phone.value = _get_setting("store_phone", "")
        f_printer_ip.value = _get_setting("printer_ip", "")
        f_printer_port.value = _get_setting("printer_port", "9100")
        state["mode"] = (_get_setting("printer_mode", "tcp") or "tcp").lower()
        state["paper"] = int(_get_setting("printer_paper_mm", "58") or "58")
        state["name"] = _get_setting("printer_name", "") or ""
        state["mac"] = (_get_setting("printer_mac", "") or "").upper()
        f_bt_name.value = state["name"]
        f_bt_mac.value = state["mac"]
        sw_auto_print.value = _get_setting("auto_print_receipt", "0") == "1"
        panel_bt.visible = state["mode"] == "bluetooth"
        panel_usb.visible = state["mode"] == "usb"
        panel_tcp.visible = state["mode"] == "tcp"
        _style_mode_buttons()
        _style_paper_buttons()
        _perbarui_aksi_test_print()
        _perbarui_status_penyimpanan()
        if state["mode"] == "bluetooth":
            muat_perangkat_bluetooth(request_if_off=False)
        else:
            page.update()

    return view, refresh