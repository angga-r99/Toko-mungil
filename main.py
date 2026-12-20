import flet as ft
import database
from view_kasir import build_view_kasir
from view_stok import build_view_stok
from view_kas import build_view_kas
from view_riwayat import build_view_riwayat
from view_laporan import build_view_laporan
from view_pelanggan import build_view_pelanggan
from view_pengaturan import build_view_pengaturan

APP_NAME = "BukuTuku"
# Nama tab saja (tanpa nama aplikasi): logo wordmark di AppBar sudah
# menampilkan "BukuTuku", jadi judul hanya dilengkapi nama tab aktif.
TAB_NAMES = [
    "Kasir (POS)",
    "Stok & Ecer",
    "Kas",
    "Riwayat",
    "Laporan",
    "Pelanggan",
    "Setting",
]


def _unpack_view(builder_result):
    if isinstance(builder_result, tuple):
        view = builder_result[0]
        refresh = builder_result[1] if len(builder_result) > 1 else None
        return view, refresh
    return builder_result, None


def main(page: ft.Page):
    database.init_db()
    database.seed_dummy_data()

    page.title = APP_NAME
    page.theme_mode = ft.ThemeMode.LIGHT
    page.bgcolor = "#F4F6F9"
    page.padding = 0

    refresh_callbacks = []

    def on_data_changed():
        for fn in refresh_callbacks:
            if callable(fn):
                try:
                    fn()
                except Exception:
                    pass

    view_kasir, refresh_kasir = _unpack_view(
        build_view_kasir(page, on_data_changed=on_data_changed)
    )
    view_stok, refresh_stok = _unpack_view(
        build_view_stok(page, on_data_changed=on_data_changed)
    )
    view_kas, refresh_kas = _unpack_view(build_view_kas(page))
    view_riwayat, refresh_riwayat = _unpack_view(
        build_view_riwayat(page, on_data_changed=on_data_changed)
    )
    view_laporan, refresh_laporan = _unpack_view(build_view_laporan(page))
    view_pelanggan, refresh_pelanggan = _unpack_view(
        build_view_pelanggan(page, on_data_changed=on_data_changed)
    )
    view_pengaturan, refresh_pengaturan = _unpack_view(
        build_view_pengaturan(page, on_data_changed=on_data_changed)
    )

    refresh_callbacks.extend(
        [
            refresh_kasir,
            refresh_stok,
            refresh_kas,
            refresh_riwayat,
            refresh_laporan,
            refresh_pelanggan,
            refresh_pengaturan,
        ]
    )

    appbar_tab_text = ft.Text(
        f"— {TAB_NAMES[0]}",
        max_lines=1,
        overflow=ft.TextOverflow.ELLIPSIS,
    )
    page.appbar = ft.AppBar(
        title=ft.Row(
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Image(src="logo-wordmark-1baris.png", height=40),
                appbar_tab_text,
            ],
        ),
        bgcolor="#F4F6F9",
        elevation=0,
    )

    body = ft.Container(content=view_kasir, expand=True)

    def pindah_tab(e):
        idx = e.control.selected_index
        appbar_tab_text.value = f"— {TAB_NAMES[idx]}"
        if idx == 0:
            if callable(refresh_kasir):
                refresh_kasir()
            body.content = view_kasir
        elif idx == 1:
            if callable(refresh_stok):
                try:
                    refresh_stok(refresh_ecer_too=True)
                except TypeError:
                    refresh_stok()
            body.content = view_stok
        elif idx == 2:
            if callable(refresh_kas):
                refresh_kas()
            body.content = view_kas
        elif idx == 3:
            if callable(refresh_riwayat):
                refresh_riwayat()
            body.content = view_riwayat
        elif idx == 4:
            if callable(refresh_laporan):
                refresh_laporan()
            body.content = view_laporan
        elif idx == 5:
            if callable(refresh_pelanggan):
                refresh_pelanggan()
            body.content = view_pelanggan
        elif idx == 6:
            if callable(refresh_pengaturan):
                refresh_pengaturan()
            body.content = view_pengaturan
        page.update()

    page.navigation_bar = ft.NavigationBar(
        selected_index=0,
        on_change=pindah_tab,
        destinations=[
            ft.NavigationBarDestination(icon=ft.Icons.POINT_OF_SALE, label="Kasir"),
            ft.NavigationBarDestination(icon=ft.Icons.INVENTORY_2, label="Stok"),
            ft.NavigationBarDestination(icon=ft.Icons.ACCOUNT_BALANCE_WALLET, label="Kas"),
            ft.NavigationBarDestination(icon=ft.Icons.RECEIPT_LONG, label="Riwayat"),
            ft.NavigationBarDestination(icon=ft.Icons.BAR_CHART, label="Laporan"),
            ft.NavigationBarDestination(icon=ft.Icons.PEOPLE, label="Pelanggan"),
            ft.NavigationBarDestination(icon=ft.Icons.SETTINGS, label="Setting"),
        ],
    )

    safe_body = ft.SafeArea(
        content=body,
        expand=True,
    )

    page.add(safe_body)
    on_data_changed()


ft.run(main, assets_dir="assets")