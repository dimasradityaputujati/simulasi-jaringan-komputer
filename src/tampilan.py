"""Komponen tampilan TUI berbasis Rich dengan tema Dracula yang disederhanakan.

Modul ini hanya mengubah data dari service menjadi panel, tabel, dan teks.
Tidak membaca input dan tidak menyentuh basis data.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Optional, Sequence

from rich import box
from rich.console import Console, Group, RenderableType
from rich.layout import Layout
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.theme import Theme

from models import Interface, Koneksi, Perangkat

# Palet Dracula (draculatheme.com). Hanya warna yang benar-benar dipakai.
LATAR = "#282a36"
REDUP = "#6272a4"
UNGU = "#bd93f9"
PINK = "#ff79c6"
ORANYE = "#ffb86c"
HIJAU = "#50fa7b"
MERAH = "#ff5555"
CYAN = "#8be9fd"

TEMA = Theme(
    {
        "judul": f"bold {UNGU}",
        "aksen": PINK,
        "kunci": f"bold {ORANYE}",
        "redup": REDUP,
        "alamat": CYAN,
        "ok": f"bold {HIJAU}",
        "galat": f"bold {MERAH}",
        "online": HIJAU,
        "offline": MERAH,
        "tab": REDUP,
        "tab.aktif": f"bold {LATAR} on {UNGU}",
        "tabel.header": f"bold {LATAR} on {UNGU}",
        "prompt.choices": REDUP,
        "prompt.default": f"italic {REDUP}",
        "prompt.invalid": MERAH,
        "prompt.invalid.choice": MERAH,
    }
)

NAMA_APLIKASI = "SimJar"
TAB = ("Beranda", "Perangkat", "Interface", "Koneksi", "Routing", "Paket", "Riwayat")


def buat_console(**opsi: Any) -> Console:
    """Console dengan tema aplikasi; highlight otomatis dimatikan agar warna konsisten."""
    return Console(theme=TEMA, highlight=False, **opsi)


# ---------- kerangka layar ----------


def header(aktif: str, keterangan: str = "", lebar: int = 100) -> Table:
    """Baris judul berisi nama aplikasi dan tab, tab aktif disorot ungu.

    Keterangan kanan (nama berkas DB) disembunyikan di terminal sempit agar
    deretan tab tetap satu baris.
    """
    kiri = Text.assemble((" ⇄ ", "aksen"), (NAMA_APLIKASI, "judul"), "  ")
    for nama in TAB:
        kiri.append(f" {nama} ", style="tab.aktif" if nama == aktif else "tab")
    grid = Table.grid(expand=True)
    grid.add_column(no_wrap=True)
    grid.add_column(justify="right")
    grid.add_row(kiri, Text(keterangan if lebar >= 90 else "", style="redup"))
    return grid


def footer(pintasan: Sequence[tuple[str, str]]) -> Text:
    """Baris bantuan tombol di bawah layar, mis. [('1-6', 'pilih'), ('0', 'keluar')]."""
    teks = Text(" ")
    for kunci, label in pintasan:
        teks.append(kunci, style="kunci")
        teks.append(f" {label}    ", style="redup")
    return teks


def panel(isi: RenderableType, judul: str, aktif: bool = False, **opsi: Any) -> Panel:
    """Panel bersudut bulat; panel yang sedang dipakai diberi garis ungu."""
    return Panel(
        isi,
        title=Text(f" {judul} ", style="judul" if aktif else "redup"),
        title_align="left",
        border_style=UNGU if aktif else REDUP,
        box=box.ROUNDED,
        **opsi,
    )


def panel_menu(judul: str, opsi: Sequence[tuple[str, str, str]]) -> Panel:
    """Daftar pilihan menu: (tombol, label, keterangan singkat)."""
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="kunci", justify="right")
    grid.add_column()
    grid.add_column(style="redup")
    for kunci, label, keterangan in opsi:
        grid.add_row(kunci, label, keterangan)
    return panel(grid, judul, aktif=True, padding=(1, 2))


def _tinggi(console: Console, isi: RenderableType, lebar: int) -> int:
    """Tinggi alami sebuah renderable pada lebar tertentu."""
    return len(console.render_lines(isi, console.options.update_width(lebar), pad=False))


def dashboard(
    kepala: RenderableType,
    menu: RenderableType,
    isi: Optional[RenderableType],
    kaki: RenderableType,
    console: Console,
    tinggi_layar: int = 0,
) -> tuple[Layout, int]:
    """Layout layar menu: header, body (menu | isi), footer.

    Body direntangkan sampai total tinggi = tinggi_layar (layar penuh, footer di
    bawah), tetapi tidak pernah lebih pendek dari isi panelnya. Mengembalikan
    layout beserta tingginya. Di terminal < 90 kolom menu dan isi ditumpuk.
    """
    lebar = console.width
    if isi is None:
        tinggi_isi_body = _tinggi(console, menu, lebar)
    elif lebar >= 90:
        tinggi_isi_body = max(_tinggi(console, p, lebar // 2) for p in (menu, isi))
    else:
        tinggi_menu = _tinggi(console, menu, lebar)
        tinggi_isi_body = tinggi_menu + _tinggi(console, isi, lebar)
    tinggi_body = max(tinggi_isi_body, tinggi_layar - 3)

    body = Layout(name="body", size=tinggi_body)
    if isi is None:
        body.update(menu)
    elif lebar >= 90:
        body.split_row(Layout(menu, name="menu"), Layout(isi, name="isi"))
    else:
        body.split_column(Layout(menu, name="menu", size=tinggi_menu), Layout(isi, name="isi"))

    layout = Layout()
    layout.split_column(
        Layout(kepala, name="header", size=2),
        body,
        Layout(kaki, name="footer", size=1),
    )
    return layout, 2 + tinggi_body + 1


def tabel(*kolom: str) -> Table:
    """Tabel standar: header ungu, tanpa garis, melebar mengikuti panel."""
    hasil = Table(
        box=None,
        expand=True,
        header_style="tabel.header",
        pad_edge=True,
        padding=(0, 1),
    )
    for nama in kolom:
        hasil.add_column(nama, no_wrap=nama in ("No", "#"))
    return hasil


# ---------- potongan kecil ----------


def status_online(online: bool) -> Text:
    return Text("● online", style="online") if online else Text("○ offline", style="offline")


def alamat(ip: Optional[str], prefix: Optional[int] = None) -> Text:
    if not ip:
        return Text("-", style="redup")
    teks = Text(ip, style="alamat")
    if prefix is not None:
        teks.append(f"/{prefix}", style="redup")
    return teks


def pesan_ok(teks: str) -> Text:
    return Text.assemble(("✓ ", "ok"), teks)


def pesan_galat(teks: str) -> Text:
    return Text.assemble(("✗ Kesalahan: ", "galat"), teks)


def pesan_info(teks: str) -> Text:
    return Text(teks, style="redup")


def judul_aksi(teks: str) -> Text:
    return Text.assemble(("\n▍", "aksen"), (f"{teks}\n", "judul"))


# ---------- beranda ----------


def panel_ringkasan(
    perangkat: Sequence[Perangkat], jumlah_koneksi: int, log: Sequence[Any]
) -> Panel:
    online = sum(1 for p in perangkat if p.online)
    per_tipe = Counter(type(p).__name__ for p in perangkat)

    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="redup")
    grid.add_column()
    grid.add_row(
        "Perangkat",
        Text.assemble(
            (str(len(perangkat)), "bold"),
            "   ",
            (f"● {online}", "online"),
            "  ",
            (f"○ {len(perangkat) - online}", "offline"),
        ),
    )
    rincian = "  ".join(f"{nama} {jumlah}" for nama, jumlah in sorted(per_tipe.items()))
    grid.add_row("", Text(rincian or "-", style="redup"))
    grid.add_row("Koneksi", Text(str(jumlah_koneksi), style="bold"))

    bagian: list[RenderableType] = [grid, Text("\nPengiriman terakhir", style="judul")]
    if not log:
        bagian.append(pesan_info("Belum ada pengiriman."))
    for baris in log:
        berhasil = baris["status"] == "TERKIRIM"
        bagian.append(
            Text.assemble(
                ("✓ " if berhasil else "✗ ", "ok" if berhasil else "galat"),
                (baris["sumber"], "alamat"),
                (" → ", "redup"),
                (baris["tujuan"], "alamat"),
            )
        )
    return panel(Group(*bagian), "Ringkasan", padding=(1, 2))


def panel_galat_ringkasan(pesan: str) -> Panel:
    return panel(pesan_galat(pesan), "Ringkasan", padding=(1, 2))


# ---------- perangkat & interface ----------


def tabel_perangkat(daftar: Sequence[Perangkat]) -> Table:
    hasil = tabel("No", "Tipe", "Hostname", "IP", "MAC", "Iface", "Status")
    for nomor, perangkat in enumerate(daftar, start=1):
        hasil.add_row(
            str(nomor),
            Text(type(perangkat).__name__, style="aksen"),
            Text(perangkat.nama, style="bold"),
            alamat(perangkat.ip),
            Text(perangkat.mac or "-", style="redup"),
            str(len(perangkat.daftar_interface)),
            status_online(perangkat.online),
        )
    return hasil


def tabel_interface(daftar: Sequence[Interface]) -> Table:
    hasil = tabel("Interface", "MAC", "IP", "Status", "Terhubung ke")
    for iface in daftar:
        tetangga = ", ".join(f"{t.perangkat.nama}:{t.nama}" for t in iface.tetangga)
        hasil.add_row(
            Text(iface.nama, style="bold"),
            Text(iface.mac, style="redup"),
            alamat(iface.ip, iface.prefix),
            Text("aktif", style="online") if iface.aktif else Text("nonaktif", style="offline"),
            tetangga or Text("-", style="redup"),
        )
    return hasil


def detail_perangkat(perangkat: Perangkat) -> Group:
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="redup")
    grid.add_column()
    grid.add_row("Tipe", Text(type(perangkat).__name__, style="aksen"))
    grid.add_row("Hostname", Text(perangkat.nama, style="bold"))
    grid.add_row("IP", alamat(perangkat.ip))
    grid.add_row("MAC", perangkat.mac or "-")
    grid.add_row("Status", status_online(perangkat.online))
    grid.add_row("Info", " ".join(perangkat.info().split()))
    return Group(grid, Text(""), tabel_interface(perangkat.daftar_interface))


# ---------- koneksi & routing ----------


def _ujung(iface: Interface) -> Text:
    teks = Text.assemble((iface.perangkat.nama, "bold"), (f":{iface.nama}", "redup"))
    if iface.ip:
        teks.append(f"  {iface.ip}", style="alamat")
    return teks


def tabel_koneksi(daftar: Sequence[Koneksi]) -> Table:
    hasil = tabel("No", "Ujung A", "", "Ujung B", "Bandwidth")
    for nomor, koneksi in enumerate(daftar, start=1):
        hasil.add_row(
            str(nomor),
            _ujung(koneksi.iface_a),
            Text("⇄", style="aksen"),
            _ujung(koneksi.iface_b),
            Text(f"{koneksi.bandwidth} Mbps", style="kunci"),
        )
    return hasil


def tabel_rute(daftar: Sequence[tuple[str, int, str, str]]) -> Table:
    hasil = tabel("No", "Network tujuan", "Next hop", "Interface")
    for nomor, (network, prefix, next_hop, iface) in enumerate(daftar, start=1):
        hasil.add_row(str(nomor), alamat(network, prefix), alamat(next_hop), iface)
    return hasil


# ---------- paket ----------


def panel_jejak(
    ip_sumber: str,
    ip_tujuan: str,
    payload: str,
    jejak: Sequence[str],
    berhasil: bool,
    pesan: str = "",
    nama_sumber: Optional[str] = None,
) -> Panel:
    """Jejak hop pengiriman: tabel per hop, jalur ringkas, dan status di bingkai."""
    hop = [baris for baris in jejak if baris.startswith("  ")]

    kepala = Text.assemble(
        (ip_sumber, "alamat"), (" → ", "aksen"), (ip_tujuan, "alamat"),
        ("   payload ", "redup"), (payload, "bold"),
    )

    rincian = tabel("#", "Perangkat", "Keterangan")
    jalur = Text(nama_sumber or ip_sumber, style="bold")
    for nomor, baris in enumerate(hop, start=1):
        nama, _pemisah, keterangan = baris.partition(": ")
        nama = nama.strip()
        rincian.add_row(str(nomor), Text(nama, style="bold"), keterangan.replace(" -> ", " → "))
        jalur.append(" ─▶ ", style="aksen")
        jalur.append(nama, style="bold")
    if not berhasil:
        jalur.append(" ─▶ ", style="aksen")
        jalur.append("✗", style="galat")

    bagian: list[RenderableType] = [kepala, Text("")]
    if hop:
        bagian += [rincian, Text("")]
    bagian.append(jalur)
    if pesan:
        bagian += [Text(""), pesan_galat(pesan)]

    status = (
        Text(" ✓ TERKIRIM ", style=f"bold {LATAR} on {HIJAU}")
        if berhasil
        else Text(" ✗ GAGAL ", style=f"bold {LATAR} on {MERAH}")
    )
    return Panel(
        Group(*bagian),
        title=Text(" Jejak paket ", style="judul"),
        title_align="left",
        subtitle=status,
        subtitle_align="right",
        border_style=HIJAU if berhasil else MERAH,
        box=box.ROUNDED,
        padding=(1, 2),
    )


def tabel_riwayat(daftar: Sequence[Any]) -> Table:
    hasil = tabel("Waktu", "Sumber", "Tujuan", "Status", "Keterangan")
    for baris in daftar:
        berhasil = baris["status"] == "TERKIRIM"
        hasil.add_row(
            Text(baris["waktu"], style="redup"),
            alamat(baris["sumber"]),
            alamat(baris["tujuan"]),
            Text(baris["status"], style="ok" if berhasil else "galat"),
            baris["keterangan"] or "",
        )
    return hasil
