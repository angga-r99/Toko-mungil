import flet as ft


def format_ribuan_on_change(e: ft.ControlEvent):
    """Memformat angka di TextField menjadi ada tanda koma (,) setiap 3 digit (ribuan)."""
    raw = e.control.value or ""
    digits = "".join(ch for ch in raw if ch.isdigit())
    formatted = f"{int(digits):,}" if digits else ""
    if raw != formatted:
        e.control.value = formatted
        e.control.update()


def parse_nominal(text: str) -> int:
    """Mengubah teks berformat '50,000' menjadi integer 50000."""
    digits = "".join(ch for ch in (text or "") if ch.isdigit())
    return int(digits) if digits else 0


def make_money_field(label: str, value: str = "", **kwargs) -> ft.TextField:
    """Membuat TextField khusus uang dengan format koma ribuan otomatis."""
    return ft.TextField(
        label=label,
        value=value,
        keyboard_type=ft.KeyboardType.NUMBER,
        text_align=ft.TextAlign.RIGHT,
        border_radius=10,
        bgcolor=ft.Colors.WHITE,
        on_change=format_ribuan_on_change,
        **kwargs,
    )


def show_snack(page: ft.Page, pesan: str, warna: str = "#198754"):
    page.snack_bar = ft.SnackBar(
        content=ft.Text(pesan, color=ft.Colors.WHITE),
        bgcolor=warna,
    )
    page.snack_bar.open = True
    page.update()


def buka_dialog(page: ft.Page, dlg: ft.AlertDialog):
    page.overlay.append(dlg)
    dlg.open = True
    page.update()


def tutup_dialog(page: ft.Page, dlg: ft.AlertDialog):
    dlg.open = False
    page.update()

import os


# Folder dasar penyimpanan di internal storage HP Android.
# Semua laporan, riwayat, dan backup database tersimpan di bawah folder ini.
BASE_STORAGE_DIR = "/storage/emulated/0/TukuBuku"


def get_storage_dir(subfolder="Laporan"):
    """
    Mengembalikan folder penyimpanan file:
    - Di Android: /storage/emulated/0/TukuBuku/<subfolder>
    - Di Windows/Desktop: <folder proyek>/<subfolder>
    """
    if os.path.isdir("/storage/emulated/0"):
        base = BASE_STORAGE_DIR
    else:
        base = os.path.abspath(".")

    target = os.path.join(base, subfolder)
    try:
        os.makedirs(target, exist_ok=True)
        return target
    except Exception:
        # Fallback aman ke internal storage aplikasi jika izin Download belum diberikan
        fallback = os.path.abspath(subfolder)
        os.makedirs(fallback, exist_ok=True)
        return fallback


def cetak_bt_langsung(payload: bytes, mac: str) -> tuple[bool, str]:
    """Cetak data ESC/POS langsung ke printer Bluetooth via RFCOMM/SPP.

    Tanpa aplikasi perantara: koneksi dibuka ke alamat MAC printer
    dengan UUID Serial Port Profile, lalu byte ESC/POS ditulis langsung
    ke soket. Mengembalikan (berhasil, pesan). Hanya jalan di HP Android.
    """
    try:
        from jnius import autoclass
    except Exception:
        return False, "Cetak langsung hanya tersedia di HP Android."
    mac = (mac or "").strip().upper()
    if not mac:
        return False, "Pilih printer Bluetooth dulu di Pengaturan."
    try:
        BluetoothAdapter = autoclass("android.bluetooth.BluetoothAdapter")
        UUID = autoclass("java.util.UUID")
        adapter = BluetoothAdapter.getDefaultAdapter()
        if adapter is None:
            return False, "Perangkat ini tidak mendukung Bluetooth."
        if not adapter.isEnabled():
            return False, "Bluetooth mati. Nyalakan dulu di Pengaturan Bluetooth."
        device = adapter.getRemoteDevice(mac)
        uuid_spp = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB")
        sock = None
        try:
            sock = device.createRfcommSocketToServiceRecord(uuid_spp)
            sock.connect()
        except Exception:
            # Fallback: soket RFCOMM channel 1 via reflection — beberapa
            # printer thermal menolak createRfcommSocketToServiceRecord.
            try:
                m = device.getClass().getMethod("createRfcommSocket", [int])
                sock = m.invoke(device, [1])
                sock.connect()
            except Exception as ex2:
                return False, f"Tidak bisa terhubung ke printer ({mac}): {ex2}"
        try:
            out = sock.getOutputStream()
            out.write(payload)
            out.flush()
        finally:
            try:
                sock.close()
            except Exception:
                pass
        return True, "Nota dikirim ke printer Bluetooth."
    except Exception as ex:
        return False, f"Gagal mencetak: {ex}"


def cetak_bt_async(page: ft.Page, payload: bytes, mac: str, on_done):
    """Jalankan cetak_bt_langsung di thread latar agar UI tidak membeku
    saat koneksi Bluetooth lambat; on_done(ok, pesan) dipanggil setelah
    selesai (hanya untuk update UI via update()/show_snack)."""
    def _kerja():
        ok, msg = cetak_bt_langsung(payload, mac)
        on_done(ok, msg)
    try:
        page.run_thread(_kerja)
    except Exception:
        _kerja()
