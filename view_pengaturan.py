import os
from datetime import datetime
import flet as ft
import database
from utils import show_snack, buka_dialog, tutup_dialog, get_storage_dir


def build_view_pengaturan(page: ft.Page, on_data_changed=None):
    # =========================================================================
    # 1. IDENTITAS TOKO
    # =========================================================================
    set_nama = ft.TextField(
        label="Nama Toko",
        value=database.get_setting("store_name", "TOKO SERBA ADA"),
        bgcolor=ft.Colors.WHITE,
    )
    set_alamat = ft.TextField(
        label="Alamat Toko",
        value=database.get_setting("store_address", ""),
        bgcolor=ft.Colors.WHITE,
    )
    set_telp = ft.TextField(
        label="No. Telepon",
        value=database.get_setting("store_phone", ""),
        bgcolor=ft.Colors.WHITE,
    )

    # =========================================================================
    # 2. PENGATURAN PRINTER NOTA
    # =========================================================================
    saved_printer = database.get_setting("printer_name", "Default Printer (System)")
    printer_options = [
        "Default Printer (System)",
        "Thermal 58mm (Bluetooth/USB)",
        "Thermal 80mm (Bluetooth/USB)",
        "POS-58",
        "POS-80",
        "Microsoft Print to PDF",
    ]
    if saved_printer and saved_printer not in printer_options:
        printer_options.append(saved_printer)

    dd_printer = ft.Dropdown(
        label="Pilih Printer Nota",
        value=saved_printer,
        options=[ft.dropdown.Option(p) for p in printer_options],
        bgcolor=ft.Colors.WHITE,
    )
    f_printer_custom = ft.TextField(
        label="Atau Nama Printer Kustom (opsional)",
        hint_text="Misal: RPP02N / Epson TM-T82",
        bgcolor=ft.Colors.WHITE,
    )
    chk_auto_print = ft.Checkbox(
        label="Print nota otomatis saat klik Bayar di Kasir (POS)",
        value=database.get_setting("auto_print_receipt", "0") == "1",
    )

    def simpan_semua(e):
        printer_aktif = (
            (f_printer_custom.value or "").strip()
            or dd_printer.value
            or "Default Printer (System)"
        )
        database.set_setting("store_name", (set_nama.value or "").strip())
        database.set_setting("store_address", (set_alamat.value or "").strip())
        database.set_setting("store_phone", (set_telp.value or "").strip())
        database.set_setting("printer_name", printer_aktif)
        database.set_setting("auto_print_receipt", "1" if chk_auto_print.value else "0")

        if printer_aktif not in [opt.key for opt in dd_printer.options]:
            dd_printer.options.append(ft.dropdown.Option(printer_aktif))
        dd_printer.value = printer_aktif
        f_printer_custom.value = ""
        page.update()
        show_snack(page, "Pengaturan toko & printer berhasil disimpan.")

    # =========================================================================
    # 3. MANAJEMEN DATABASE (Export / Import / Clear Auto-Export)
    # =========================================================================
    lbl_db_status = ft.Text("", size=12, weight=ft.FontWeight.BOLD, color="#198754")

    def buat_backup_otomatis(prefix="backup_toserba"):
        folder = get_storage_dir("Backup")
        filename = f"{prefix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        dest_path = os.path.join(folder, filename)
        database.export_database(dest_path)
        return dest_path

    def export_db(e):
        try:
            dest_path = buat_backup_otomatis("export_toserba")
            lbl_db_status.color = "#198754"
            lbl_db_status.value = f"Export berhasil: {dest_path}"
            page.update()
            show_snack(page, "Database berhasil diexport ke folder Backup.")
        except Exception as ex:
            lbl_db_status.color = "#d9534f"
            lbl_db_status.value = f"Gagal export: {ex}"
            page.update()
            show_snack(page, f"Gagal export: {ex}", "#d9534f")

    def buka_popup_import_db(e):
        folder = get_storage_dir("Backup")
        files = sorted(
            [f for f in os.listdir(folder) if f.lower().endswith(".db")],
            reverse=True,
        )

        dd_backup = ft.Dropdown(
            label="Pilih File Backup dari Folder Backup/",
            options=[ft.dropdown.Option(f) for f in files],
            value=files[0] if files else None,
        )
        f_manual_path = ft.TextField(
            label="Atau Masukkan Path File .db Lain (opsional)",
            hint_text=r"Misal: D:\Backup\toserba.db",
        )

        def proses_import(ev):
            manual = (f_manual_path.value or "").strip().strip('"')
            if manual:
                src_path = manual
            elif dd_backup.value:
                src_path = os.path.join(folder, dd_backup.value)
            else:
                show_snack(page, "Pilih file backup atau isi path file .db.", "#d9534f")
                return

            if not os.path.exists(src_path):
                show_snack(page, f"File tidak ditemukan: {src_path}", "#d9534f")
                return

            tutup_dialog(page, dlg)
            try:
                database.import_database(src_path)
                lbl_db_status.color = "#198754"
                lbl_db_status.value = f"Import berhasil dari: {src_path}"
                if on_data_changed:
                    on_data_changed()
                page.update()
                show_snack(page, "Database berhasil diimport.")
            except Exception as ex:
                lbl_db_status.color = "#d9534f"
                lbl_db_status.value = f"Gagal import: {ex}"
                page.update()
                show_snack(page, f"Gagal import: {ex}", "#d9534f")

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Import Database (.db)"),
            content=ft.Column(
                tight=True,
                width=420,
                spacing=8,
                controls=[
                    ft.Text(
                        f"Folder Backup: {folder}"
                        if files
                        else f"Belum ada file .db di {folder}. Silakan masukkan path manual.",
                        size=11,
                        color="#6c757d",
                    ),
                    dd_backup,
                    f_manual_path,
                ],
            ),
            actions=[
                ft.TextButton("Batal", on_click=lambda ev: tutup_dialog(page, dlg)),
                ft.Button(
                    "Import",
                    bgcolor="#f0ad4e",
                    color=ft.Colors.WHITE,
                    on_click=proses_import,
                ),
            ],
        )
        buka_dialog(page, dlg)

    def konfirmasi_clear_db(e):
        def eksekusi_clear(ev):
            tutup_dialog(page, dlg)
            try:
                backup_path = buat_backup_otomatis("autobackup_sebelum_clear")
                database.clear_database()
                lbl_db_status.color = "#198754"
                lbl_db_status.value = f"Database dikosongkan. Auto-backup: {backup_path}"
                if on_data_changed:
                    on_data_changed()
                page.update()
                show_snack(page, "Database dibersihkan & auto-backup tersimpan.")
            except Exception as ex:
                lbl_db_status.color = "#d9534f"
                lbl_db_status.value = f"Gagal clear database: {ex}"
                page.update()
                show_snack(page, f"Gagal clear: {ex}", "#d9534f")

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Konfirmasi Clear Database"),
            content=ft.Text(
                "Seluruh data produk, stok, transaksi, dan arus kas akan dikosongkan.\n"
                "Pengaturan toko & printer tetap aman.\n\n"
                "Aplikasi akan otomatis meng-export backup (.db) ke folder Backup/ sebelum menghapus data. Lanjutkan?"
            ),
            actions=[
                ft.TextButton("Batal", on_click=lambda ev: tutup_dialog(page, dlg)),
                ft.Button(
                    "Ya, Backup & Clear",
                    bgcolor="#d9534f",
                    color=ft.Colors.WHITE,
                    on_click=eksekusi_clear,
                ),
            ],
        )
        buka_dialog(page, dlg)

    view = ft.Container(
        padding=12,
        expand=True,
        content=ft.Column(
            scroll=ft.ScrollMode.AUTO,
            spacing=10,
            controls=[
                ft.Text("Pengaturan Toko & Printer", size=18, weight=ft.FontWeight.BOLD, color="#1F538D"),
                set_nama,
                set_alamat,
                set_telp,
                ft.Divider(height=8),
                ft.Text("Printer Nota", size=15, weight=ft.FontWeight.BOLD, color="#1F538D"),
                dd_printer,
                f_printer_custom,
                chk_auto_print,
                ft.Button(
                    "Simpan Pengaturan",
                    bgcolor="#28a745",
                    color=ft.Colors.WHITE,
                    icon=ft.Icons.SAVE,
                    on_click=simpan_semua,
                ),
                ft.Divider(height=12),
                ft.Text("Manajemen Database", size=15, weight=ft.FontWeight.BOLD, color="#1F538D"),
                ft.Text(
                    "Export akan menyimpan salinan database (.db) ke folder Download/KasirToserba/Backup/ (Android) "
                    "atau folder Backup/ (Desktop). Clear akan otomatis membuat backup terlebih dahulu.",
                    size=11,
                    color="#6c757d",
                    italic=True,
                ),
                ft.Row(
                    spacing=8,
                    controls=[
                        ft.Button(
                            "Export DB",
                            bgcolor="#1F538D",
                            color=ft.Colors.WHITE,
                            icon=ft.Icons.DOWNLOAD,
                            expand=True,
                            on_click=export_db,
                        ),
                        ft.Button(
                            "Import DB",
                            bgcolor="#f0ad4e",
                            color=ft.Colors.WHITE,
                            icon=ft.Icons.UPLOAD_FILE,
                            expand=True,
                            on_click=buka_popup_import_db,
                        ),
                    ],
                ),
                ft.Button(
                    "Clear Database (Auto-Export)",
                    bgcolor="#d9534f",
                    color=ft.Colors.WHITE,
                    icon=ft.Icons.DELETE_FOREVER,
                    on_click=konfirmasi_clear_db,
                ),
                lbl_db_status,
            ],
        ),
    )

    return view