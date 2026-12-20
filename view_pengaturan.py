import os
import socket
import flet as ft
import database
from utils import show_snack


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


def _request_enable_bluetooth_android():
    """Meminta Android menampilkan dialog nyalakan Bluetooth jika sedang mati."""
    if not _is_android():
        return False, "Bukan perangkat Android."
    try:
        from jnius import autoclass  # type: ignore

        BluetoothAdapter = autoclass("android.bluetooth.BluetoothAdapter")
        Intent = autoclass("android.content.Intent")
        PythonActivity = autoclass("org.kivy.android.PythonActivity")

        adapter = BluetoothAdapter.getDefaultAdapter()
        if adapter is None:
            return False, "Perangkat tidak mendukung Bluetooth."
        if adapter.isEnabled():
            return True, "Bluetooth sudah aktif."

        activity = PythonActivity.mActivity
        if activity is not None:
            intent = Intent(BluetoothAdapter.ACTION_REQUEST_ENABLE)
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            activity.startActivity(intent)
            return True, "Meminta izin untuk menyalakan Bluetooth..."
        return False, "Activity Android tidak tersedia."
    except Exception as ex:
        return False, f"Gagal meminta aktifkan Bluetooth: {ex}"


def _list_bluetooth_devices_android():
    """Mengambil perangkat Bluetooth ter-pair/terdeteksi di Android (prioritas yang aktif/bonded)."""
    devices = []
    if not _is_android():
        return False, devices, "Bukan perangkat Android."
    try:
        from jnius import autoclass  # type: ignore

        BluetoothAdapter = autoclass("android.bluetooth.BluetoothAdapter")
        adapter = BluetoothAdapter.getDefaultAdapter()
        if adapter is None:
            return False, devices, "Perangkat tidak mendukung Bluetooth."
        if not adapter.isEnabled():
            return False, devices, "Bluetooth mati."

        bonded = adapter.getBondedDevices()
        if bonded is not None:
            it = bonded.iterator()
            while it.hasNext():
                dev = it.next()
                nama = (dev.getName() or "Perangkat Bluetooth").strip()
                mac = (dev.getAddress() or "").strip().upper()
                is_conn = False
                try:
                    m = dev.getClass().getMethod("isConnected", None)
                    if m is not None:
                        is_conn = bool(m.invoke(dev, None))
                except Exception:
                    is_conn = False
                devices.append({"name": nama, "mac": mac, "connected": is_conn})

        devices.sort(key=lambda d: (not d["connected"], d["name"].lower()))
        return True, devices, "OK"
    except Exception as ex:
        return False, devices, f"Gagal memuat perangkat Bluetooth: {ex}"


def _test_print_payload(mode: str, mac: str, name: str, ip: str, port: int, paper_mm: int) -> tuple[bool, str]:
    lebar = 32 if paper_mm == 58 else 48
    toko = _get_setting("store_name", "TOKO SERBA ADA")
    teks = (
        f"{toko.center(lebar)}\n"
        f"{'TEST PRINT'.center(lebar)}\n"
        f"{'-' * lebar}\n"
        f"Mode   : {mode.upper()}\n"
        f"Kertas : {paper_mm} mm\n"
        f"Printer: {name or mac or ip or '-'}\n"
        f"{'-' * lebar}\n\n\n"
    )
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

    # mode == "bluetooth"
    if not _is_android():
        return False, "Test print Bluetooth hanya tersedia di Android."

    ok_bt, msg_bt = _request_enable_bluetooth_android()
    if not ok_bt:
        return False, msg_bt

    try:
        from jnius import autoclass  # type: ignore

        BluetoothAdapter = autoclass("android.bluetooth.BluetoothAdapter")
        UUID = autoclass("java.util.UUID")
        adapter = BluetoothAdapter.getDefaultAdapter()
        if adapter is None or not adapter.isEnabled():
            return False, "Bluetooth masih mati. Nyalakan dulu lalu coba lagi."

        target_mac = (mac or "").strip().upper()
        target_name = (name or "").strip().lower()
        device = None
        bonded = adapter.getBondedDevices()
        if bonded is not None:
            it = bonded.iterator()
            while it.hasNext():
                dev = it.next()
                dev_mac = (dev.getAddress() or "").strip().upper()
                dev_name = (dev.getName() or "").strip().lower()
                if target_mac and dev_mac == target_mac:
                    device = dev
                    break
                if not target_mac and target_name and target_name in dev_name:
                    device = dev
                    break

        if device is None:
            return False, "Pilih device Bluetooth terlebih dahulu."

        spp_uuid = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB")
        sock = device.createRfcommSocketToServiceRecord(spp_uuid)
        sock.connect()
        try:
            out = sock.getOutputStream()
            out.write(payload)
            out.flush()
        finally:
            sock.close()
        return True, f"Test print berhasil ke {device.getName()} ({device.getAddress()})."
    except Exception as ex:
        return False, f"Gagal test print Bluetooth: {ex}"


def build_view_pengaturan(page: ft.Page, on_data_changed=None):
    state = {
        "mode": (_get_setting("printer_mode", "bluetooth") or "bluetooth").lower(),
        "paper": int(_get_setting("printer_paper_mm", "58") or "58"),
        "mac": (_get_setting("printer_mac", "") or "").upper(),
        "name": _get_setting("printer_name", "") or "",
    }
    if state["mode"] not in ("bluetooth", "usb", "tcp"):
        state["mode"] = "bluetooth"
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

    sw_auto_print = ft.Switch(
        label="Cetak setelah transaksi",
        value=_get_setting("auto_print_receipt", "0") == "1",
    )
    sw_double_print = ft.Switch(
        label="Cetak struk dua kali",
        value=_get_setting("double_print_receipt", "0") == "1",
    )
    sw_graphic_mode = ft.Switch(
        label="Cetak dalam mode grafis",
        value=_get_setting("graphic_print_mode", "0") == "1",
    )

    lbl_bt_info = ft.Text(
        "Pilih jalur printer lalu tekan refresh untuk memuat device Bluetooth.",
        size=12,
        color="#495057",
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
            "Jalur USB dipilih. Koneksi USB OTG langsung pada APK Flet belum tersedia; gunakan Bluetooth atau TCP.",
            size=12,
            color="#495057",
        ),
    )
    panel_tcp = ft.Column(spacing=8, visible=state["mode"] == "tcp", controls=[f_printer_ip, f_printer_port])

    def muat_perangkat_bluetooth(request_if_off: bool = True):
        list_bt_devices.controls.clear()
        if not _is_android():
            lbl_bt_info.value = "Daftar device Bluetooth hanya tersedia di perangkat Android."
            lbl_bt_info.color = "#6c757d"
            page.update()
            return

        ok, devices, msg = _list_bluetooth_devices_android()
        if not ok and "mati" in msg.lower():
            lbl_bt_info.value = "Bluetooth mati. Permintaan menyalakan Bluetooth dikirim..."
            lbl_bt_info.color = "#d9534f"
            if request_if_off:
                req_ok, req_msg = _request_enable_bluetooth_android()
                show_snack(page, req_msg, "#1F538D" if req_ok else "#d9534f")
            page.update()
            return

        if not ok:
            lbl_bt_info.value = msg
            lbl_bt_info.color = "#d9534f"
            page.update()
            return

        if not devices:
            lbl_bt_info.value = "Tidak ada device Bluetooth terdeteksi. Pair printer di Setelan HP lalu refresh."
            lbl_bt_info.color = "#6c757d"
        else:
            lbl_bt_info.value = f"Device Bluetooth ({len(devices)}): ketuk untuk menghubungkan/memilih."
            lbl_bt_info.color = "#198754"
            for dev in devices:
                nama = dev["name"]
                mac = dev["mac"]
                is_selected = bool(state["mac"] and state["mac"] == mac)
                is_conn = dev["connected"]

                def _pilih_device(ev, n=nama, m=mac):
                    state["name"] = n
                    state["mac"] = m
                    _set_setting("printer_mode", "bluetooth")
                    _set_setting("printer_name", n)
                    _set_setting("printer_mac", m)
                    show_snack(page, f"Printer dipilih: {n} ({m})")
                    muat_perangkat_bluetooth(request_if_off=False)

                list_bt_devices.controls.append(
                    ft.Container(
                        bgcolor="#EFF6FF" if is_selected else "#FFFFFF",
                        border_radius=8,
                        padding=10,
                        border=ft.Border.all(
                            2 if is_selected else 1,
                            "#1F538D" if is_selected else "#CBD5E1",
                        ),
                        on_click=_pilih_device,
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Row(
                                    spacing=10,
                                    expand=True,
                                    controls=[
                                        ft.Icon(
                                            ft.Icons.RADIO_BUTTON_CHECKED if is_selected else ft.Icons.PRINT,
                                            color="#1F538D" if is_selected else "#495057",
                                        ),
                                        ft.Column(
                                            spacing=1,
                                            expand=True,
                                            controls=[
                                                ft.Text(nama, weight=ft.FontWeight.BOLD, size=13),
                                                ft.Text(mac or "-", size=12, color="#495057"),
                                            ],
                                        ),
                                    ],
                                ),
                                ft.Text(
                                    "Terhubung" if is_conn else ("Dipilih" if is_selected else ""),
                                    size=11,
                                    weight=ft.FontWeight.BOLD,
                                    color="#198754" if is_conn else "#1F538D",
                                ),
                            ],
                        ),
                    )
                )
        page.update()

    def pilih_mode_printer(mode: str):
        state["mode"] = mode
        panel_bt.visible = mode == "bluetooth"
        panel_usb.visible = mode == "usb"
        panel_tcp.visible = mode == "tcp"
        _style_mode_buttons()
        _set_setting("printer_mode", mode)
        if mode == "bluetooth":
            muat_perangkat_bluetooth(request_if_off=True)
        else:
            page.update()

    def pilih_kertas(mm: int):
        state["paper"] = mm
        _style_paper_buttons()
        _set_setting("printer_paper_mm", str(mm))
        page.update()

    btn_mode_bt = ft.Button("Bluetooth", icon=ft.Icons.BLUETOOTH, expand=True, on_click=lambda e: pilih_mode_printer("bluetooth"))
    btn_mode_usb = ft.Button("USB", icon=ft.Icons.USB, expand=True, on_click=lambda e: pilih_mode_printer("usb"))
    btn_mode_tcp = ft.Button("TCP/IP", icon=ft.Icons.LAN, expand=True, on_click=lambda e: pilih_mode_printer("tcp"))

    btn_paper_58 = ft.Button("58 mm", expand=True, on_click=lambda e: pilih_kertas(58))
    btn_paper_80 = ft.Button("80 mm", expand=True, on_click=lambda e: pilih_kertas(80))

    btn_refresh_bt = ft.IconButton(
        icon=ft.Icons.REFRESH,
        bgcolor="#1F538D",
        icon_color=ft.Colors.WHITE,
        tooltip="Refresh daftar Bluetooth",
        on_click=lambda e: muat_perangkat_bluetooth(request_if_off=True),
    )

    panel_bt.controls = [
        ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            controls=[
                ft.Container(expand=True, content=lbl_bt_info),
                btn_refresh_bt,
            ],
        ),
        list_bt_devices,
    ]

    def do_test_print(e):
        try:
            port_val = int((f_printer_port.value or "9100").strip() or "9100")
        except ValueError:
            port_val = 9100
        ok, msg = _test_print_payload(
            mode=state["mode"],
            mac=state["mac"],
            name=state["name"],
            ip=(f_printer_ip.value or "").strip(),
            port=port_val,
            paper_mm=state["paper"],
        )
        show_snack(page, msg, "#198754" if ok else "#d9534f")

    def simpan_semua(e):
        try:
            port_val = int((f_printer_port.value or "9100").strip() or "9100")
        except ValueError:
            port_val = 9100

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
            and _set_setting("double_print_receipt", "1" if sw_double_print.value else "0")
            and _set_setting("graphic_print_mode", "1" if sw_graphic_mode.value else "0")
        )
        if not ok:
            show_snack(page, "Fungsi set_setting/save_setting di database.py belum ada.", "#d9534f")
            return
        show_snack(page, "Pengaturan tersimpan.")
        if callable(on_data_changed):
            on_data_changed()

    _style_mode_buttons()
    _style_paper_buttons()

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
                            sw_graphic_mode,
                            sw_auto_print,
                            sw_double_print,
                            ft.Divider(height=4),
                            panel_bt,
                            panel_usb,
                            panel_tcp,
                            ft.Button(
                                "TEST PRINT",
                                icon=ft.Icons.PRINT,
                                bgcolor="#1F538D",
                                color=ft.Colors.WHITE,
                                on_click=do_test_print,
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
                            ft.Text("Profil Toko", size=15, weight=ft.FontWeight.BOLD, color="#1F538D"),
                            f_store_name,
                            f_store_address,
                            f_store_phone,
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
        state["mode"] = (_get_setting("printer_mode", "bluetooth") or "bluetooth").lower()
        state["paper"] = int(_get_setting("printer_paper_mm", "58") or "58")
        state["name"] = _get_setting("printer_name", "") or ""
        state["mac"] = (_get_setting("printer_mac", "") or "").upper()
        sw_auto_print.value = _get_setting("auto_print_receipt", "0") == "1"
        sw_double_print.value = _get_setting("double_print_receipt", "0") == "1"
        sw_graphic_mode.value = _get_setting("graphic_print_mode", "0") == "1"
        panel_bt.visible = state["mode"] == "bluetooth"
        panel_usb.visible = state["mode"] == "usb"
        panel_tcp.visible = state["mode"] == "tcp"
        _style_mode_buttons()
        _style_paper_buttons()
        if state["mode"] == "bluetooth":
            muat_perangkat_bluetooth(request_if_off=False)
        else:
            page.update()

    return view, refresh