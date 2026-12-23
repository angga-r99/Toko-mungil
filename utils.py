import flet as ft


# Satu-satunya sumber kebenaran nomor versi aplikasi. Dipakai kartu Tentang
# dan perbandingan saat cek pembaruan — jangan hardcode versi di tempat lain.
VERSI_APLIKASI = "0.1.2"

# Alamat rilis terbaru (API GitHub, hanya rilis yang sudah dipublish) dan
# halaman unduhan BukuTuku.
URL_RILIS_TERBARU_API = "https://api.github.com/repos/angga-r99/bukutuku/releases/latest"
URL_HALAMAN_UNDUHAN = "https://angga-r99.github.io/bukutuku/"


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


def tampilkan_peringatan(page: ft.Page, judul: str, pesan: str):
    # Pop-up peringatan modal dengan satu tombol OK. Dipakai untuk validasi
    # yang wajib dibaca pengguna sebelum lanjut (mis. uang bayar belum diisi
    # / kurang, jumlah write-off atau pecah ecer melebihi stok), supaya tidak
    # terlewat seperti snackbar yang hilang sendiri.
    dlg = ft.AlertDialog(
        modal=True,
        title=ft.Text(judul),
        content=ft.Text(pesan),
        actions=[
            ft.Button(
                "OK",
                bgcolor="#1F538D",
                color=ft.Colors.WHITE,
                on_click=lambda e: tutup_dialog(page, dlg),
            ),
        ],
    )
    buka_dialog(page, dlg)


def bandingkan_versi(a: str, b: str) -> int:
    """Bandingkan dua nomor versi (boleh berawalan 'v', mis. 'v0.1.2').

    Mengembalikan 1 bila a > b, -1 bila a < b, 0 bila sama. Perbandingan
    numerik per segmen (0.1.2 > 0.1.1); segmen non-angka diabaikan.
    """
    def _segmen(v):
        v = (v or "").strip().lstrip("vV")
        out = []
        for bagian in v.split("."):
            angka = "".join(ch for ch in bagian if ch.isdigit())
            out.append(int(angka) if angka else 0)
        return out

    sa, sb = _segmen(a), _segmen(b)
    n = max(len(sa), len(sb))
    sa += [0] * (n - len(sa))
    sb += [0] * (n - len(sb))
    return (sa > sb) - (sa < sb)


def ambil_tag_rilis_terbaru(timeout=8):
    """Ambil tag_name rilis terbaru dari GitHub API (hanya rilis publish).

    Mengembalikan tag (mis. 'v0.1.2') atau None bila tidak ada internet /
    error. Timeout singkat supaya UI tidak menunggu lama.
    """
    try:
        import json
        import urllib.request

        req = urllib.request.Request(
            URL_RILIS_TERBARU_API,
            headers={"User-Agent": "BukuTuku", "Accept": "application/vnd.github+json"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        tag = (data.get("tag_name") or "").strip()
        return tag or None
    except Exception:
        return None


import os


# Folder dasar penyimpanan di internal storage HP Android.
# Semua laporan, riwayat, dan backup database tersimpan di bawah folder ini.
BASE_STORAGE_DIR = "/storage/emulated/0/BukuTuku"


def get_storage_dir(subfolder="Laporan"):
    """
    Mengembalikan folder penyimpanan file:
    - Di Android: /storage/emulated/0/BukuTuku/<subfolder>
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
        # Fallback aman ke internal storage aplikasi jika izin akses semua file belum diberikan
        fallback = os.path.abspath(subfolder)
        os.makedirs(fallback, exist_ok=True)
        return fallback


def penyimpanan_publik_ok() -> bool:
    """True bila folder publik /storage/emulated/0/BukuTuku bisa ditulis.

    Uji tulis sungguhan (buat lalu hapus file sementara), bukan sekadar
    makedirs/isdir: folder yang sudah ada belum tentu bisa ditulis tanpa
    izin "akses semua file" (Android 11+).
    Di desktop (tidak ada /storage/emulated/0) selalu True.
    """
    if not os.path.isdir("/storage/emulated/0"):
        return True
    try:
        os.makedirs(BASE_STORAGE_DIR, exist_ok=True)
        probe = os.path.join(BASE_STORAGE_DIR, ".tulis_test")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe)
        return True
    except Exception:
        return False


def ada_izin_semua_file() -> bool:
    """True bila aplikasi sudah punya izin akses semua file (Android 11+).

    Memakai Environment.isExternalStorageManager() via pyjnius. Bila API
    tidak tersedia (Android lama / desktop), pakai hasil uji tulis folder.
    """
    try:
        from jnius import autoclass

        Environment = autoclass("android.os.Environment")
        return bool(Environment.isExternalStorageManager())
    except Exception:
        return penyimpanan_publik_ok()


def buka_pengaturan_akses_file() -> tuple[bool, str]:
    """Buka halaman Settings 'Akses semua file' untuk aplikasi ini.

    Memakai application context (ActivityThread.currentApplication) +
    FLAG_ACTIVITY_NEW_TASK agar tidak bergantung pada nama Activity Flet.
    """
    try:
        from jnius import autoclass

        ActivityThread = autoclass("android.app.ActivityThread")
        context = ActivityThread.currentApplication().getApplicationContext()
        Intent = autoclass("android.content.Intent")
        Uri = autoclass("android.net.Uri")
        Settings = autoclass("android.provider.Settings")
        intent = Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION)
        intent.setData(Uri.parse("package:" + context.getPackageName()))
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        context.startActivity(intent)
        return True, "Halaman pengaturan akses file dibuka."
    except Exception as ex:
        return False, f"Tidak bisa membuka pengaturan: {ex}"


def tanya_izin_publik(page: ft.Page, lanjutkan, on_batal=None):
    """Minta izin penyimpanan publik sebelum menyimpan file.

    Bila folder publik /storage/emulated/0/BukuTuku bisa ditulis, langsung
    panggil lanjutkan(True). Bila tidak, tampilkan dialog dengan dua pilihan:
    - "Buka Pengaturan": buka halaman Settings "Akses semua file"; pengguna
      kembali ke aplikasi lalu menekan tombol Simpan lagi (on_batal dipanggil).
    - "Simpan di Folder Aplikasi": lanjutkan(False) — file disimpan ke
      folder privat aplikasi (tidak terlihat di File Manager).
    """
    if penyimpanan_publik_ok():
        lanjutkan(True)
        return

    def _buka_pengaturan(ev):
        tutup_dialog(page, dlg_izin)
        ok, pesan = buka_pengaturan_akses_file()
        show_snack(page, pesan, "#198754" if ok else "#d9534f")
        if callable(on_batal):
            on_batal()

    def _simpan_privat(ev):
        tutup_dialog(page, dlg_izin)
        lanjutkan(False)

    dlg_izin = ft.AlertDialog(
        modal=True,
        title=ft.Text("Izin Penyimpanan Belum Diberikan"),
        content=ft.Text(
            "File tidak bisa disimpan ke Internal Storage/BukuTuku karena "
            'izin "Akses semua file" belum diberikan.\n\n'
            "Buka Pengaturan untuk memberikan izin, atau simpan dulu ke "
            "folder aplikasi (file tidak terlihat di File Manager)."
        ),
        actions=[
            ft.TextButton("Simpan di Folder Aplikasi", on_click=_simpan_privat),
            ft.Button(
                "Buka Pengaturan",
                bgcolor="#1F538D",
                color=ft.Colors.WHITE,
                on_click=_buka_pengaturan,
            ),
        ],
    )
    buka_dialog(page, dlg_izin)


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
