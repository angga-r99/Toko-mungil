import flet as ft
import database
from utils import show_snack, buka_dialog, tutup_dialog


def build_view_pelanggan(page: ft.Page, on_data_changed=None):
    f_cari = ft.TextField(
        hint_text="Cari nama pelanggan atau nomor WA...",
        prefix_icon=ft.Icons.SEARCH,
        border_radius=10,
        dense=True,
        bgcolor=ft.Colors.WHITE,
    )

    lbl_ringkasan_sales = ft.Text(
        "Total Penjualan Pelanggan: Rp 0",
        size=12,
        weight=ft.FontWeight.BOLD,
        color="#1F538D",
    )
    lbl_total = ft.Text("0 pelanggan", size=12, color="#6c757d", weight=ft.FontWeight.W_600)
    list_pelanggan = ft.Column(spacing=6)

    def _bersihkan_wa(nomor: str) -> str:
        digits = "".join(ch for ch in (nomor or "") if ch.isdigit())
        if digits.startswith("0"):
            digits = "62" + digits[1:]
        return digits

    def _ambil_data_pelanggan(keyword):
        fn = getattr(database, "get_customers_with_sales", None)
        if callable(fn):
            rows = fn(keyword, None, None)
            return [(r[0], r[1], r[2], r[3], r[4]) for r in rows]
        rows = database.get_customers(keyword)
        return [(cid, nama, wa, 0, 0) for cid, nama, wa in rows]

    def buka_form_pelanggan(e=None, data=None):
        is_edit = data is not None
        cust_id = data[0] if is_edit else None

        f_nama = ft.TextField(
            label="Nama Pelanggan",
            value=data[1] if is_edit else "",
            autofocus=True,
            bgcolor=ft.Colors.WHITE,
        )
        f_wa = ft.TextField(
            label="Nomor WA",
            hint_text="Contoh: 081234567890",
            value=data[2] if is_edit else "",
            keyboard_type=ft.KeyboardType.PHONE,
            bgcolor=ft.Colors.WHITE,
        )

        def simpan(ev):
            nama = (f_nama.value or "").strip()
            wa = (f_wa.value or "").strip()
            if not nama:
                show_snack(page, "Nama pelanggan wajib diisi.", "#d9534f")
                return
            try:
                if is_edit:
                    database.update_customer(cust_id, nama, wa)
                    show_snack(page, f"Data '{nama}' diperbarui.")
                else:
                    database.add_customer(nama, wa)
                    show_snack(page, f"Pelanggan '{nama}' ditambahkan.")
                tutup_dialog(page, dlg)
                refresh()
                if on_data_changed:
                    on_data_changed()
            except Exception as ex:
                show_snack(page, f"Gagal menyimpan: {ex}", "#d9534f")

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Edit Pelanggan" if is_edit else "Tambah Pelanggan"),
            content=ft.Column(
                tight=True,
                width=380,
                spacing=10,
                controls=[f_nama, f_wa],
            ),
            actions=[
                ft.TextButton("Batal", on_click=lambda ev: tutup_dialog(page, dlg)),
                ft.Button(
                    "Simpan",
                    bgcolor="#198754",
                    color=ft.Colors.WHITE,
                    icon=ft.Icons.SAVE,
                    on_click=simpan,
                ),
            ],
        )
        buka_dialog(page, dlg)

    def konfirmasi_hapus(cust_id, nama):
        def eksekusi(ev):
            tutup_dialog(page, dlg)
            try:
                database.delete_customer(cust_id)
                show_snack(page, f"Pelanggan '{nama}' dihapus.")
                refresh()
                if on_data_changed:
                    on_data_changed()
            except Exception as ex:
                show_snack(page, f"Gagal menghapus: {ex}", "#d9534f")

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Hapus Pelanggan"),
            content=ft.Text(f"Yakin ingin menghapus '{nama}' dari daftar pelanggan?"),
            actions=[
                ft.TextButton("Batal", on_click=lambda ev: tutup_dialog(page, dlg)),
                ft.Button(
                    "Hapus",
                    bgcolor="#d9534f",
                    color=ft.Colors.WHITE,
                    on_click=eksekusi,
                ),
            ],
        )
        buka_dialog(page, dlg)

    def refresh(e=None):
        keyword = (f_cari.value or "").strip()
        rows = _ambil_data_pelanggan(keyword)

        lbl_total.value = f"{len(rows):,} pelanggan"
        sum_all = sum(r[3] for r in rows)
        lbl_ringkasan_sales.value = f"Total Penjualan Pelanggan: Rp {sum_all:,}"

        list_pelanggan.controls.clear()
        if not rows:
            list_pelanggan.controls.append(
                ft.Text("Belum ada data pelanggan.", italic=True, color="#6c757d")
            )
        else:
            for cust_id, nama, wa, all_total, all_cnt in rows:
                wa_tampil = wa if wa else "-"
                wa_digits = _bersihkan_wa(wa)

                def _make_edit(d):
                    return lambda ev: buka_form_pelanggan(data=d)

                def _make_del(cid, nm):
                    return lambda ev: konfirmasi_hapus(cid, nm)

                aksi_controls = []
                if wa_digits:
                    def _buka_wa(ev, num=wa_digits):
                        url = f"https://wa.me/{num}"
                        fn = getattr(page, "launch_url", None)
                        if callable(fn):
                            fn(url)
                        else:
                            show_snack(page, f"Buka manual: {url}", "#1F538D")

                    aksi_controls.append(
                        ft.IconButton(
                            icon=ft.Icons.CHAT,
                            icon_color="#198754",
                            tooltip="Buka chat WA",
                            on_click=_buka_wa,
                        )
                    )
                aksi_controls.extend([
                    ft.IconButton(
                        icon=ft.Icons.EDIT,
                        icon_color="#1F538D",
                        tooltip="Edit",
                        on_click=_make_edit((cust_id, nama, wa)),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.DELETE_OUTLINE,
                        icon_color="#d9534f",
                        tooltip="Hapus",
                        on_click=_make_del(cust_id, nama),
                    ),
                ])

                list_pelanggan.controls.append(
                    ft.Container(
                        bgcolor=ft.Colors.WHITE,
                        border_radius=10,
                        padding=10,
                        border=ft.Border.all(1, "#E2E8F0"),
                        content=ft.Column(
                            spacing=6,
                            controls=[
                                ft.Row(
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                    controls=[
                                        ft.Column(
                                            spacing=2,
                                            expand=True,
                                            controls=[
                                                ft.Text(nama, weight=ft.FontWeight.BOLD, size=14),
                                                ft.Row(
                                                    spacing=4,
                                                    controls=[
                                                        ft.Icon(ft.Icons.PHONE, size=13, color="#6c757d"),
                                                        ft.Text(wa_tampil, size=12, color="#495057"),
                                                    ],
                                                ),
                                            ],
                                        ),
                                        ft.Row(spacing=0, controls=aksi_controls),
                                    ],
                                ),
                                ft.Container(
                                    bgcolor="#F8FAFC",
                                    border_radius=8,
                                    padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                                    border=ft.Border.all(1, "#E2E8F0"),
                                    content=ft.Row(
                                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                        controls=[
                                            ft.Text("Total belanja", size=12, color="#495057"),
                                            ft.Text(
                                                f"Rp {all_total:,} ({all_cnt}x)",
                                                size=12,
                                                weight=ft.FontWeight.W_600,
                                                color="#198754",
                                            ),
                                        ],
                                    ),
                                ),
                            ],
                        ),
                    )
                )
        page.update()

    f_cari.on_change = refresh

    view = ft.Container(
        padding=12,
        expand=True,
        alignment=ft.Alignment.TOP_LEFT,
        content=ft.Column(
            spacing=8,
            scroll=ft.ScrollMode.AUTO,
            alignment=ft.MainAxisAlignment.START,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text("Data Pelanggan", size=18, weight=ft.FontWeight.BOLD, color="#1F538D"),
                        ft.Button(
                            "Tambah",
                            icon=ft.Icons.PERSON_ADD,
                            bgcolor="#198754",
                            color=ft.Colors.WHITE,
                            on_click=lambda e: buka_form_pelanggan(),
                        ),
                    ],
                ),
                f_cari,
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[lbl_ringkasan_sales, lbl_total],
                ),
                list_pelanggan,
            ],
        ),
    )

    return view, refresh