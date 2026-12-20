import flet as ft
import database
from view_kasir import build_view_kasir
from view_stok import build_view_stok
from view_ecer import build_view_ecer
from view_kas import build_view_kas
from view_riwayat import build_view_riwayat
from view_laporan import build_view_laporan
from view_pelanggan import build_view_pelanggan
from view_pengaturan import build_view_pengaturan

APP_NAME = "BukuTuku"
TAB_TITLES = [
    f"{APP_NAME} — Kasir (POS)",
    f"{APP_NAME} — Stok",
    f"{APP_NAME} — Ecer",
    f"{APP_NAME} — Kas",
    f"{APP_NAME} — Riwayat",
    f"{APP_NAME} — Laporan",
    f"{APP_NAME} — Pelanggan",
    f"{APP_NAME} — Setting",
]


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
            fn()

    view_kasir, refresh_kasir = build_view_kasir(page, on_data_changed=on_data_changed)
    view_stok, refresh_stok = build_view_stok(page, on_data_changed=on_data_changed)
    view_ecer, refresh_ecer = build_view_ecer(page, on_data_changed=on_data_changed)
    view_kas, refresh_kas = build_view_kas(page)
    view_riwayat, refresh_riwayat = build_view_riwayat(page, on_data_changed=on_data_changed)
    view_laporan, refresh_laporan = build_view_laporan(page)
    view_pelanggan, refresh_pelanggan = build_view_pelanggan(page, on_data_changed=on_data_changed)
    view_pengaturan = build_view_pengaturan(page, on_data_changed=on_data_changed)

    refresh_callbacks.extend(
        [
            refresh_kasir,
            refresh_stok,
            refresh_ecer,
            refresh_kas,
            refresh_riwayat,
            refresh_laporan,
            refresh_pelanggan,
        ]
    )

    appbar_title = ft.Text(
        TAB_TITLES[0],
        max_lines=1,
        overflow=ft.TextOverflow.ELLIPSIS,
    )
    page.appbar = ft.AppBar(
        title=appbar_title,
        bgcolor="#F4F6F9",
        elevation=0,
    )

    body = ft.Container(content=view_kasir, expand=True)

    def pindah_tab(e):
        idx = e.control.selected_index
        appbar_title.value = TAB_TITLES[idx]
        if idx == 0:
            refresh_kasir()
            body.content = view_kasir
        elif idx == 1:
            refresh_stok()
            body.content = view_stok
        elif idx == 2:
            refresh_ecer()
            body.content = view_ecer
        elif idx == 3:
            refresh_kas()
            body.content = view_kas
        elif idx == 4:
            refresh_riwayat()
            body.content = view_riwayat
        elif idx == 5:
            refresh_laporan()
            body.content = view_laporan
        elif idx == 6:
            refresh_pelanggan()
            body.content = view_pelanggan
        elif idx == 7:
            body.content = view_pengaturan
        page.update()

    page.navigation_bar = ft.NavigationBar(
        selected_index=0,
        on_change=pindah_tab,
        destinations=[
            ft.NavigationBarDestination(icon=ft.Icons.POINT_OF_SALE, label="Kasir"),
            ft.NavigationBarDestination(icon=ft.Icons.INVENTORY_2, label="Stok"),
            ft.NavigationBarDestination(icon=ft.Icons.CONTENT_CUT, label="Ecer"),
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


ft.run(main)