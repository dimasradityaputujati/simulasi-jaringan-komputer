"""Entry point TUI (Rich, tema Dracula sederhana).

Isi modul ini hanya: pembacaan input, pemanggilan service, penanganan exception,
dan pencetakan hasil. Bentuk tampilan ada di tampilan.py. Modul lain (service,
model, repository) dipakai apa adanya; pengecekan tambahan di sini hanya untuk
mencegah input yang membuat program crash atau basis data tidak bisa dimuat.

Jalankan dari folder src/:  python main.py   (perlu: pip install rich)
"""

from __future__ import annotations

import sqlite3
import sys
from typing import Any, Callable, Optional, Sequence

try:
    from rich.console import Console, RenderableType
    from rich.markup import escape
    from rich.prompt import Confirm, IntPrompt, Prompt
except ModuleNotFoundError:
    sys.exit("Modul 'rich' belum terpasang. Jalankan: pip install rich")

import tampilan
from database import Database
from exceptions import JaringanError
from service import JaringanService

# (label, aksi, keterangan singkat)
Opsi = tuple[str, Callable[[], None], str]

PERINTAH_KEMBALI = "kembali"


class Kembali(Exception):
    """Pengguna membatalkan isian dan ingin kembali ke menu."""


class InputDitolak(Exception):
    """Input ditolak TUI sebelum dikirim ke service, dengan alasan yang terbaca."""


class _BisaKembali:
    """Campuran untuk prompt Rich: jawaban 'kembali' membatalkan aksi yang berjalan."""

    def process_response(self, value: str) -> Any:
        if value.strip().lower() == PERINTAH_KEMBALI:
            raise Kembali
        return super().process_response(value)  # type: ignore[misc]


class Tanya(_BisaKembali, Prompt):
    illegal_choice_message = "[prompt.invalid.choice]Pilihan tidak tersedia, coba lagi."


class TanyaAngka(_BisaKembali, IntPrompt):
    validate_error_message = "[prompt.invalid]Masukkan bilangan bulat."
    illegal_choice_message = "[prompt.invalid.choice]Nomor tidak ada di daftar, coba lagi."


class TanyaYaTidak(_BisaKembali, Confirm):
    validate_error_message = "[prompt.invalid]Ketik y atau n."


class Aplikasi:
    def __init__(
        self,
        service: JaringanService,
        console: Optional[Console] = None,
        nama_db: str = "",
    ) -> None:
        self.service = service
        self.console = console or tampilan.buat_console()
        self.nama_db = nama_db

    # ---------- input ----------

    def tanya(self, label: str, **opsi: Any) -> Any:
        jawaban = Tanya.ask(f"[aksen]›[/] {label}", console=self.console, **opsi)
        return jawaban.strip() if isinstance(jawaban, str) else jawaban

    def tanya_opsional(self, label: str) -> Optional[str]:
        return self.tanya(label, default=None) or None

    def angka(self, label: str, **opsi: Any) -> Any:
        return TanyaAngka.ask(f"[aksen]›[/] {label}", console=self.console, **opsi)

    def yakin(self, label: str) -> bool:
        return TanyaYaTidak.ask(f"[aksen]›[/] {label}", console=self.console, default=False)

    def pilih_nomor(self, label: str, jumlah: int) -> int:
        """Nomor 1..jumlah dari daftar yang baru ditampilkan; 0 berarti kembali."""
        nomor = self.angka(
            f"{label} [redup](0 = kembali)[/]",
            choices=[str(n) for n in range(jumlah + 1)],
            show_choices=False,
        )
        if nomor == 0:
            raise Kembali
        return nomor

    def jeda(self) -> None:
        self.console.input("\n[redup]Tekan Enter untuk kembali ke menu...[/]")

    # ---------- keluaran ----------

    def cetak(self, *isi: RenderableType) -> None:
        for bagian in isi:
            self.console.print(bagian)

    def hasil(self, *isi: RenderableType) -> None:
        """Cetak hasil aksi, dipisah satu baris kosong dari isian."""
        self.cetak("", *isi)

    def info(self, teks: str) -> None:
        self.cetak(tampilan.pesan_info(teks))

    def ok(self, teks: str) -> None:
        self.hasil(tampilan.pesan_ok(teks))

    def layar(self, tab: str, *isi: RenderableType) -> None:
        """Layar aksi: header, lalu prompt dan hasil mengalir ke bawah."""
        self.console.clear()
        self.cetak(tampilan.header(tab, self.nama_db, self.console.width), "", *isi)

    def layar_menu(
        self,
        tab: str,
        menu: RenderableType,
        isi: Optional[RenderableType],
        pintasan: Sequence[tuple[str, str]],
    ) -> None:
        """Layar menu penuh berbentuk rich Layout: header, menu | isi, footer.

        Satu baris terbawah disisakan untuk prompt pilihan.
        """
        layout, tinggi = tampilan.dashboard(
            tampilan.header(tab, self.nama_db, self.console.width),
            menu,
            isi,
            tampilan.footer(pintasan),
            self.console,
            tinggi_layar=self.console.height - 1,
        )
        self.console.clear()
        self.console.print(layout, height=tinggi)

    def petunjuk_perangkat(self, router_saja: bool = False) -> None:
        daftar = self.service.daftar_perangkat()
        if router_saja:
            # perangkat yang punya tabel rute (Router), tanpa membandingkan nama tipe
            nama = [p.nama for p in daftar if hasattr(p, "daftar_rute")]
            self.info("Router tersedia: " + (", ".join(nama) or "belum ada router"))
            return
        if daftar:
            self.info("Perangkat tersedia: " + ", ".join(p.nama for p in daftar))

    def petunjuk_interface(self, nama_perangkat: str) -> list[str]:
        """Tampilkan interface milik perangkat; sekaligus memastikan perangkatnya ada."""
        daftar = [iface.nama for iface in self.service.daftar_interface(nama_perangkat)]
        self.info(f"Interface {nama_perangkat}: " + (", ".join(daftar) or "belum ada"))
        return daftar

    def pastikan_mac_baru(self, mac: str) -> None:
        """MAC ganda lolos ke DB dan memicu IntegrityError, jadi dicek dulu di sini."""
        for perangkat in self.service.daftar_perangkat():
            for iface in perangkat.daftar_interface:
                if iface.mac == mac:
                    raise InputDitolak(
                        f"MAC {mac} sudah dipakai {perangkat.nama}:{iface.nama}."
                    )

    def pastikan_port_kosong(self, nama_perangkat: str, nama_iface: str) -> None:
        """Satu port hanya untuk satu kabel; service belum menolak port yang sudah terpakai."""
        for iface in self.service.daftar_interface(nama_perangkat):
            if iface.nama == nama_iface and iface.tetangga:
                lawan = iface.tetangga[0]
                raise InputDitolak(
                    f"Port {nama_perangkat}:{nama_iface} sudah tersambung ke "
                    f"{lawan.perangkat.nama}:{lawan.nama}. Putuskan dulu koneksinya."
                )

    def pastikan_tidak_dipakai_rute(self, nama_perangkat: str, nama_iface: str) -> None:
        """Menghapus interface keluar sebuah rute membuat topologi gagal dimuat ulang."""
        perangkat = self.service.cari_perangkat(nama_perangkat)
        dipakai = [r for r in getattr(perangkat, "daftar_rute", []) if r[3] == nama_iface]
        if dipakai:
            network, prefix, next_hop, _iface = dipakai[0]
            raise InputDitolak(
                f"Interface {nama_iface} masih dipakai {len(dipakai)} rute "
                f"(mis. {network}/{prefix} via {next_hop}). Hapus rutenya dulu di menu Routing."
            )

    def koneksi_ber_id(self) -> list[tuple[int, Any]]:
        """Pasangan (id basis data, koneksi) untuk aksi putuskan.

        service.putuskan() meminta id koneksi, tetapi daftar_koneksi() tidak
        menyertakannya. Keduanya dibaca dalam satu koneksi baca lewat objek milik
        service (SQL tetap di repository.py). Urutannya sama karena muat_topologi
        membangun koneksi dari koneksi_repo.semua() yang terurut menurut id.
        """
        with self.service.db.baca() as conn:
            daftar = self.service.muat_topologi(conn).daftar_koneksi
            baris = self.service.koneksi_repo.semua(conn)
        if len(daftar) != len(baris):
            raise InputDitolak("Data koneksi tidak sinkron dengan basis data.")
        return [(int(b["id"]), koneksi) for b, koneksi in zip(baris, daftar)]

    def rute_ber_id(self, nama_router: str) -> list[tuple[int, tuple[str, int, str, str]]]:
        """Pasangan (id basis data, rute) milik satu router untuk aksi hapus rute."""
        self.service.daftar_rute(nama_router)  # memastikan perangkat ada dan berupa router
        with self.service.db.baca() as conn:
            perangkat = self.service.perangkat_repo.cari_nama(conn, nama_router)
            baris = self.service.rute_repo.per_perangkat(conn, int(perangkat["id"]))
        return [
            (int(b["id"]), (b["network"], int(b["prefix"]), b["next_hop"], b["iface"]))
            for b in baris
        ]

    # ---------- kerangka menu ----------

    def jalankan(self, tab: str, judul: str, aksi: Callable[[], None]) -> None:
        self.layar(
            tab,
            tampilan.judul_aksi(judul),
            tampilan.pesan_info(
                f"Ketik '{PERINTAH_KEMBALI}' atau tekan Ctrl+C di isian mana pun untuk kembali ke menu."
            ),
        )
        try:
            aksi()
        except (Kembali, KeyboardInterrupt):
            return
        except (JaringanError, InputDitolak) as galat:
            self.hasil(tampilan.pesan_galat(str(galat)))
        except ValueError:
            self.hasil(tampilan.pesan_galat("input harus berupa angka."))
        except sqlite3.Error as galat:
            self.hasil(tampilan.pesan_galat(f"basis data menolak perubahan ({galat})."))
        except Exception as galat:  # jaring terakhir: program tidak boleh keluar dengan traceback
            self.hasil(tampilan.pesan_galat(f"kesalahan tak terduga {type(galat).__name__}: {galat}"))
        self.jeda()

    def menu(self, tab: str, opsi: Sequence[Opsi]) -> None:
        daftar = [(str(nomor), label, ket) for nomor, (label, _a, ket) in enumerate(opsi, 1)]
        daftar.append(("0", "Kembali", "ke beranda"))
        pintasan = [(f"1-{len(opsi)}", "pilih aksi"), ("0", "kembali"), ("Ctrl+C", "keluar")]
        while True:
            self.layar_menu(tab, tampilan.panel_menu(tab, daftar), None, pintasan)
            try:
                pilihan = self.tanya("Pilih", choices=[k for k, _l, _k in daftar], show_choices=False)
            except Kembali:
                return
            if pilihan == "0":
                return
            label, aksi, _ket = opsi[int(pilihan) - 1]
            self.jalankan(tab, label, aksi)

    def ringkasan(self) -> RenderableType:
        try:
            return tampilan.panel_ringkasan(
                self.service.daftar_perangkat(),
                len(self.service.daftar_koneksi()),
                self.service.riwayat(3),
            )
        except JaringanError as galat:
            return tampilan.panel_galat_ringkasan(str(galat))

    # ---------- perangkat ----------

    def tambah_perangkat(self) -> None:
        tipe = self.tanya("Tipe", choices=["PC", "Router", "Switch"], case_sensitive=False)
        nama = self.tanya("Hostname")
        ip = self.tanya_opsional("IP [redup](kosongkan untuk switch tanpa IP)[/]")
        mac = self.tanya("MAC [redup](AA:BB:CC:DD:EE:FF)[/]")
        self.pastikan_mac_baru(mac)
        prefix = self.angka("Prefix", default=24)
        perangkat = self.service.tambah_perangkat(tipe, nama, ip, mac, prefix)
        self.ok(f"Perangkat ditambahkan: {perangkat.info()}")

    def daftar_perangkat(self) -> None:
        daftar = self.service.daftar_perangkat()
        if not daftar:
            self.info("Belum ada perangkat.")
            return
        self.hasil(tampilan.panel(tampilan.tabel_perangkat(daftar), f"Perangkat · {len(daftar)}"))

    def cari_perangkat(self) -> None:
        self.petunjuk_perangkat()
        perangkat = self.service.cari_perangkat(self.tanya("Hostname"))
        self.hasil(
            tampilan.panel(tampilan.detail_perangkat(perangkat), perangkat.nama, padding=(1, 2))
        )

    def ubah_ip(self) -> None:
        self.petunjuk_perangkat()
        nama = self.tanya("Hostname")
        daftar = self.petunjuk_interface(nama)
        bawaan = "eth0" if "eth0" in daftar or not daftar else daftar[0]
        iface = self.tanya("Interface", default=bawaan)
        ip = self.tanya("IP baru")
        self.service.ubah_ip(nama, ip, iface)
        self.ok(f"IP {nama}:{iface} sekarang {ip}.")

    def ubah_status(self) -> None:
        self.petunjuk_perangkat()
        nama = self.tanya("Hostname")
        nilai = self.tanya("Status", choices=["online", "offline"], case_sensitive=False)
        self.service.ubah_status_perangkat(nama, nilai == "online")
        self.ok(f"{nama} sekarang {nilai}.")

    def hapus_perangkat(self) -> None:
        self.petunjuk_perangkat()
        nama = self.tanya("Hostname yang dihapus")
        if not self.yakin(f"Yakin hapus [bold]{escape(nama)}[/]?"):
            self.info("Dibatalkan.")
            return
        self.service.hapus_perangkat(nama)
        self.ok(f"Perangkat {nama} dihapus.")

    # ---------- interface ----------

    def tambah_interface(self) -> None:
        self.petunjuk_perangkat()
        nama = self.tanya("Hostname perangkat")
        self.petunjuk_interface(nama)
        nama_iface = self.tanya("Nama interface baru [redup](eth1 / port2)[/]")
        mac = self.tanya("MAC [redup](AA:BB:CC:DD:EE:FF)[/]")
        self.pastikan_mac_baru(mac)
        ip = self.tanya_opsional("IP [redup](kosongkan bila tanpa IP)[/]")
        prefix = self.angka("Prefix", default=24)
        iface = self.service.tambah_interface(nama, nama_iface, mac, ip, prefix)
        self.ok(f"Interface {iface.nama} ditambahkan ke {nama}.")

    def daftar_interface(self) -> None:
        self.petunjuk_perangkat()
        nama = self.tanya("Hostname perangkat")
        daftar = self.service.daftar_interface(nama)
        if not daftar:
            self.info("Belum ada interface.")
            return
        self.hasil(tampilan.panel(tampilan.tabel_interface(daftar), f"Interface {nama}"))

    def ubah_interface(self) -> None:
        self.petunjuk_perangkat()
        nama = self.tanya("Hostname perangkat")
        self.petunjuk_interface(nama)
        nama_iface = self.tanya("Nama interface")
        self.info("Kosongkan isian yang tidak ingin diubah.")
        ip = self.tanya_opsional("IP baru")
        prefix = self.angka("Prefix baru", default=None)
        status = self.tanya("Status", choices=["aktif", "nonaktif"], default=None)
        aktif = None if status is None else status == "aktif"
        self.service.ubah_interface(nama, nama_iface, ip, prefix, aktif)
        self.ok(f"Interface {nama}:{nama_iface} diperbarui.")

    def hapus_interface(self) -> None:
        self.petunjuk_perangkat()
        nama = self.tanya("Hostname perangkat")
        self.petunjuk_interface(nama)
        nama_iface = self.tanya("Nama interface")
        self.pastikan_tidak_dipakai_rute(nama, nama_iface)
        self.service.hapus_interface(nama, nama_iface)
        self.ok(f"Interface {nama}:{nama_iface} dihapus.")

    # ---------- koneksi ----------

    def hubungkan(self) -> None:
        self.petunjuk_perangkat()
        a = self.tanya("Perangkat A")
        self.petunjuk_interface(a)
        iface_a = self.tanya("Interface A")
        self.pastikan_port_kosong(a, iface_a)
        b = self.tanya("Perangkat B")
        self.petunjuk_interface(b)
        iface_b = self.tanya("Interface B")
        self.pastikan_port_kosong(b, iface_b)
        bandwidth = self.angka("Bandwidth Mbps", default=100)
        koneksi = self.service.hubungkan(a, iface_a, b, iface_b, bandwidth)
        self.ok(f"Terhubung: {koneksi}")

    def putuskan(self) -> None:
        daftar = self.koneksi_ber_id()
        if not daftar:
            self.info("Belum ada koneksi.")
            return
        self.hasil(tampilan.panel(tampilan.tabel_koneksi([k for _id, k in daftar]), "Koneksi"))
        nomor = self.pilih_nomor("Nomor koneksi yang diputus", len(daftar))
        koneksi_id, koneksi = daftar[nomor - 1]
        self.service.putuskan(koneksi_id)
        self.ok(f"Koneksi diputus: {koneksi}")

    def daftar_koneksi(self) -> None:
        daftar = self.service.daftar_koneksi()
        if not daftar:
            self.info("Belum ada koneksi.")
            return
        self.hasil(tampilan.panel(tampilan.tabel_koneksi(daftar), f"Koneksi · {len(daftar)}"))

    # ---------- routing ----------

    def tambah_rute(self) -> None:
        self.petunjuk_perangkat(router_saja=True)
        nama = self.tanya("Hostname router")
        rute = self.service.daftar_rute(nama)
        if rute:
            self.cetak(tampilan.panel(tampilan.tabel_rute(rute), f"Rute {nama} saat ini"))
        network = self.tanya("Network tujuan [redup](contoh 192.168.10.0)[/]")
        prefix = self.angka("Prefix", default=24)
        next_hop = self.tanya("Next hop IP")
        self.petunjuk_interface(nama)
        iface = self.tanya("Interface keluar")
        self.service.tambah_rute(nama, network, prefix, next_hop, iface)
        self.ok(f"Rute {network}/{prefix} via {next_hop} ditambahkan ke {nama}.")

    def daftar_rute(self) -> None:
        self.petunjuk_perangkat(router_saja=True)
        nama = self.tanya("Hostname router")
        daftar = self.service.daftar_rute(nama)
        if not daftar:
            self.info("Belum ada rute.")
            return
        self.hasil(tampilan.panel(tampilan.tabel_rute(daftar), f"Rute {nama}"))

    def hapus_rute(self) -> None:
        self.petunjuk_perangkat(router_saja=True)
        nama = self.tanya("Hostname router")
        daftar = self.rute_ber_id(nama)
        if not daftar:
            self.info("Belum ada rute.")
            return
        self.hasil(tampilan.panel(tampilan.tabel_rute([r for _id, r in daftar]), f"Rute {nama}"))
        nomor = self.pilih_nomor("Nomor rute yang dihapus", len(daftar))
        rute_id, (network, prefix, next_hop, _iface) = daftar[nomor - 1]
        self.service.hapus_rute(rute_id)
        self.ok(f"Rute {network}/{prefix} via {next_hop} dihapus dari {nama}.")

    # ---------- paket ----------

    def kirim_paket(self) -> None:
        alamat = [f"{p.nama} {p.ip}" for p in self.service.daftar_perangkat() if p.ip]
        if alamat:
            self.info("IP tersedia: " + ", ".join(alamat))
        sumber = self.tanya("IP sumber")
        tujuan = self.tanya("IP tujuan")
        payload = self.tanya("Payload [redup](contoh GET /index.html)[/]")
        try:
            hasil = self.service.kirim_paket(sumber, tujuan, payload)
        except JaringanError as galat:
            jejak = getattr(galat, "jejak", None)
            if not jejak:
                raise
            self.hasil(
                tampilan.panel_jejak(sumber, tujuan, payload, jejak, False, pesan=str(galat))
            )
            return
        self.hasil(
            tampilan.panel_jejak(
                sumber, tujuan, payload, hasil["jejak"], True, nama_sumber=hasil["sumber"]
            )
        )

    def riwayat(self) -> None:
        jumlah = self.angka("Jumlah log terakhir", default=10)
        if jumlah <= 0:
            self.info("Jumlah harus bilangan positif.")
            return
        daftar = self.service.riwayat(jumlah)
        if not daftar:
            self.info("Belum ada riwayat pengiriman.")
            return
        self.hasil(tampilan.panel(tampilan.tabel_riwayat(daftar), f"Riwayat · {len(daftar)}"))

    # ---------- menu ----------

    def menu_perangkat(self) -> None:
        self.menu("Perangkat", [
            ("Tambah perangkat", self.tambah_perangkat, "PC / Router / Switch"),
            ("Daftar perangkat", self.daftar_perangkat, "tabel semua perangkat"),
            ("Cari perangkat", self.cari_perangkat, "detail + interface"),
            ("Ubah IP", self.ubah_ip, "per interface"),
            ("Ubah status", self.ubah_status, "online / offline"),
            ("Hapus perangkat", self.hapus_perangkat, "beserta interfacenya"),
        ])

    def menu_interface(self) -> None:
        self.menu("Interface", [
            ("Tambah interface", self.tambah_interface, "eth1 / port2 ..."),
            ("Daftar interface", self.daftar_interface, "per perangkat"),
            ("Ubah interface", self.ubah_interface, "IP / prefix / status"),
            ("Hapus interface", self.hapus_interface, ""),
        ])

    def menu_koneksi(self) -> None:
        self.menu("Koneksi", [
            ("Hubungkan perangkat", self.hubungkan, "kabel antar interface"),
            ("Putuskan koneksi", self.putuskan, "pilih dari daftar"),
            ("Daftar koneksi", self.daftar_koneksi, ""),
        ])

    def menu_routing(self) -> None:
        self.menu("Routing", [
            ("Tambah rute", self.tambah_rute, "rute statis router"),
            ("Daftar rute", self.daftar_rute, "per router"),
            ("Hapus rute", self.hapus_rute, "pilih dari daftar"),
        ])

    def menu_utama(self) -> None:
        opsi = [
            ("1", "Perangkat", "tambah / daftar / ubah / hapus"),
            ("2", "Interface", "tambah / daftar / ubah / hapus"),
            ("3", "Koneksi", "hubungkan / putuskan / daftar"),
            ("4", "Routing", "tambah / daftar / hapus rute"),
            ("5", "Kirim paket", "simulasi jejak hop"),
            ("6", "Riwayat", "log pengiriman"),
            ("0", "Keluar", ""),
        ]
        aksi: dict[str, Callable[[], None]] = {
            "1": self.menu_perangkat,
            "2": self.menu_interface,
            "3": self.menu_koneksi,
            "4": self.menu_routing,
            "5": lambda: self.jalankan("Paket", "Kirim paket", self.kirim_paket),
            "6": lambda: self.jalankan("Riwayat", "Riwayat pengiriman", self.riwayat),
        }
        pintasan = [("1-6", "pilih menu"), ("0", "keluar"), ("Ctrl+C", "hentikan")]
        while True:
            self.layar_menu("Beranda", tampilan.panel_menu("Menu", opsi), self.ringkasan(), pintasan)
            try:
                pilihan = self.tanya("Pilih", choices=[k for k, _l, _k in opsi], show_choices=False)
            except Kembali:
                continue
            if pilihan == "0":
                self.ok("Terima kasih. Sampai jumpa.")
                return
            aksi[pilihan]()


def main() -> int:
    console = tampilan.buat_console()
    database = Database("jaringan.db")
    database.inisialisasi()
    aplikasi = Aplikasi(JaringanService(database), console, "jaringan.db")
    try:
        aplikasi.menu_utama()
    except (KeyboardInterrupt, EOFError):
        console.print()
        console.print(tampilan.pesan_info("Program dihentikan."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
