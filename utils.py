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


def get_storage_dir(subfolder="Laporan"):
    """
    Mengembalikan folder penyimpanan file:
    - Di Android: /storage/emulated/0/Download/KasirToserba/<subfolder>
    - Di Windows/Desktop: <folder proyek>/<subfolder>
    """
    android_download = "/storage/emulated/0/Download"
    if os.path.exists(android_download) and os.path.isdir(android_download):
        base = os.path.join(android_download, "KasirToserba")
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