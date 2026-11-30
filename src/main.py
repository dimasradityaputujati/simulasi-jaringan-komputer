"""Entry point TUI: hanya input, pemanggilan service, penanganan exception, dan cetak hasil.

Jalankan dari folder src/:  python main.py
"""

from __future__ import annotations

import sys
from typing import Callable, Optional

from database import Database
from exceptions import JaringanError
from service import JaringanService


def tanya(teks: str) -> str:
    return input(teks).strip()


def jeda() -> None:
    input("\nTekan Enter untuk kembali ke menu...")


def tanya_opsional(teks: str) -> Optional[str]:
    nilai = tanya(teks)
    return nilai if nilai else None


class Aplikasi:
    def __init__(self, service: JaringanService) -> None:
        self.service = service
        self.keluar = False

    # ---------- utilitas ----------

    def jalankan(self, aksi: Callable[[], None]) -> None:
        try:
            aksi()
        except JaringanError as galat:
            jejak = getattr(galat, "jejak", None)
            if jejak:
                for baris in jejak:
                    print(baris)
            print(f"Kesalahan: {galat}")
        except ValueError:
            print("Kesalahan: input harus berupa angka.")
        finally:
            jeda()

    def menu(self, judul: str, opsi: list[tuple[str, Callable[[], None]]]) -> None:
        while not self.keluar:
            print(f"\n--- {judul} ---")
            for nomor, (label, _aksi) in enumerate(opsi, start=1):
                print(f"{nomor}. {label}")
            print("0. Kembali")
            pilihan = tanya("Pilihan: ")
            if pilihan == "0":
                return
            cocok = [aksi for nomor, (_label, aksi) in enumerate(opsi, start=1) if str(nomor) == pilihan]
            if not cocok:
                print("Pilihan tidak valid.")
                continue
            self.jalankan(cocok[0])

    # ---------- perangkat ----------

    def tambah_perangkat(self) -> None:
        tipe = tanya("Tipe (PC/Router/Switch): ")
        nama = tanya("Hostname: ")
        ip = tanya_opsional("IP (kosongkan untuk switch tanpa IP): ")
        mac = tanya("MAC (AA:BB:CC:DD:EE:FF): ")
        prefix = tanya("Prefix (Enter = 24): ") or "24"
        perangkat = self.service.tambah_perangkat(
            tipe, nama, ip, mac, int(prefix)
        )
        print(f"Perangkat ditambahkan: {perangkat.info()}")

    def daftar_perangkat(self) -> None:
        daftar = self.service.daftar_perangkat()
        if not daftar:
            print("Belum ada perangkat.")
            return
        print(f"{'No':<3} {'Tipe':<7} {'Nama':<12} {'IP':<16} {'Status':<8}")
        for nomor, perangkat in enumerate(daftar, start=1):
            status = "online" if perangkat.online else "offline"
            print(f"{nomor:<3} {perangkat.__class__.__name__:<7} {perangkat.nama:<12} "
                  f"{perangkat.ip or '-':<16} {status:<8}")

    def cari_perangkat(self) -> None:
        nama = tanya("Hostname: ")
        perangkat = self.service.cari_perangkat(nama)
        print(perangkat.info())
        print(f"MAC: {perangkat.mac or '-'}")
        for iface in perangkat.daftar_interface:
            status = "aktif" if iface.aktif else "nonaktif"
            print(f"  - {iface.nama:<8} {iface.ip or '-':<15} "
                  f"prefix {iface.prefix:<3} {iface.mac} [{status}]")

    def ubah_ip(self) -> None:
        nama = tanya("Hostname: ")
        iface = tanya("Nama interface (eth0/port1): ")
        ip = tanya("IP baru: ")
        self.service.ubah_ip(nama, ip, iface)
        print("IP berhasil diubah.")

    def ubah_status(self) -> None:
        nama = tanya("Hostname: ")
        nilai = tanya("Status (online/offline): ").lower()
        if nilai not in ("online", "offline"):
            print("Status harus online atau offline.")
            return
        self.service.ubah_status_perangkat(nama, nilai == "online")
        print(f"{nama} sekarang {nilai}.")

    def hapus_perangkat(self) -> None:
        nama = tanya("Hostname yang dihapus: ")
        konfirmasi = tanya(f"Yakin hapus {nama}? (y/n): ").lower()
        if konfirmasi != "y":
            print("Dibatalkan.")
            return
        self.service.hapus_perangkat(nama)
        print("Perangkat dihapus.")

    # ---------- interface ----------

    def tambah_interface(self) -> None:
        nama = tanya("Hostname perangkat: ")
        nama_iface = tanya("Nama interface (port2/eth1): ")
        mac = tanya("MAC: ")
        ip = tanya_opsional("IP (kosongkan bila tanpa IP): ")
        prefix = int(tanya("Prefix (Enter = 24): ") or "24")
        iface = self.service.tambah_interface(nama, nama_iface, mac, ip, prefix)
        print(f"Interface {iface.nama} ditambahkan ke {nama}.")

    def daftar_interface(self) -> None:
        nama = tanya("Hostname perangkat: ")
        daftar = self.service.daftar_interface(nama)
        if not daftar:
            print("Belum ada interface.")
            return
        for iface in daftar:
            status = "aktif" if iface.aktif else "nonaktif"
            print(f"{iface.nama:<8} {iface.mac}  {iface.ip or '-':<15} "
                  f"prefix {iface.prefix:<3} {status}")

    def ubah_interface(self) -> None:
        nama = tanya("Hostname perangkat: ")
        nama_iface = tanya("Nama interface: ")
        ip = tanya_opsional("IP baru (kosongkan bila tetap): ")
        prefix_teks = tanya_opsional("Prefix baru (kosongkan bila tetap): ")
        status_teks = tanya_opsional("Status (aktif/nonaktif, kosongkan bila tetap): ")
        prefix = int(prefix_teks) if prefix_teks else None
        aktif = None
        if status_teks:
            aktif = status_teks.lower() == "aktif"
        self.service.ubah_interface(nama, nama_iface, ip, prefix, aktif)
        print("Interface diperbarui.")

    def hapus_interface(self) -> None:
        nama = tanya("Hostname perangkat: ")
        nama_iface = tanya("Nama interface: ")
        self.service.hapus_interface(nama, nama_iface)
        print("Interface dihapus.")

    # ---------- koneksi ----------

    def hubungkan(self) -> None:
        a = tanya("Perangkat A: ")
        iface_a = tanya("Interface A: ")
        b = tanya("Perangkat B: ")
        iface_b = tanya("Interface B: ")
        bandwidth = int(tanya("Bandwidth Mbps: "))
        koneksi = self.service.hubungkan(a, iface_a, b, iface_b, bandwidth)
        print(f"Terhubung: {koneksi}")

    def putuskan(self) -> None:
        daftar = self.service.daftar_koneksi()
        if not daftar:
            print("Belum ada koneksi.")
            return
        for nomor, koneksi in enumerate(daftar, start=1):
            print(f"{nomor}. {koneksi}")
        pilihan = tanya("Nomor koneksi yang diputus: ")
        if not pilihan.isdigit() or not 1 <= int(pilihan) <= len(daftar):
            print("Nomor tidak valid.")
            return
        self.service.putuskan(int(pilihan))
        print("Koneksi diputus.")

    def daftar_koneksi(self) -> None:
        daftar = self.service.daftar_koneksi()
        if not daftar:
            print("Belum ada koneksi.")
            return
        for nomor, koneksi in enumerate(daftar, start=1):
            print(f"{nomor}. {koneksi}")

    # ---------- routing ----------

    def tambah_rute(self) -> None:
        nama = tanya("Hostname router: ")
        network = tanya("Network tujuan (contoh 192.168.10.0): ")
        prefix = int(tanya("Prefix (contoh 24): "))
        next_hop = tanya("Next hop IP: ")
        iface = tanya("Interface keluar: ")
        self.service.tambah_rute(nama, network, prefix, next_hop, iface)
        print("Rute ditambahkan.")

    def daftar_rute(self) -> None:
        nama = tanya("Hostname router: ")
        daftar = self.service.daftar_rute(nama)
        if not daftar:
            print("Belum ada rute.")
            return
        print(f"{'No':<3} {'Network':<18} {'Prefix':<7} {'Next hop':<16} Interface")
        for nomor, (network, prefix, next_hop, iface) in enumerate(daftar, start=1):
            print(f"{nomor:<3} {network:<18} {prefix:<7} {next_hop:<16} {iface}")

    def hapus_rute(self) -> None:
        nama = tanya("Hostname router: ")
        daftar = self.service.daftar_rute(nama)
        if not daftar:
            print("Belum ada rute.")
            return
        for nomor, (network, prefix, next_hop, iface) in enumerate(daftar, start=1):
            print(f"{nomor}. {network}/{prefix} via {next_hop} ({iface})")
        pilihan = tanya("Nomor rute yang dihapus: ")
        if not pilihan.isdigit() or not 1 <= int(pilihan) <= len(daftar):
            print("Nomor tidak valid.")
            return
        self.service.hapus_rute(int(pilihan))
        print("Rute dihapus.")

    # ---------- paket ----------

    def kirim_paket(self) -> None:
        sumber = tanya("IP sumber: ")
        tujuan = tanya("IP tujuan: ")
        payload = tanya("Payload (contoh GET /index.html): ")
        hasil = self.service.kirim_paket(sumber, tujuan, payload)
        for baris in hasil["jejak"]:
            print(baris)
        print(f"Status: {hasil['status']}")

    def riwayat(self) -> None:
        jumlah_teks = tanya("Jumlah log terakhir (Enter = 10): ") or "10"
        if not jumlah_teks.isdigit() or int(jumlah_teks) <= 0:
            print("Jumlah harus bilangan positif.")
            return
        daftar = self.service.riwayat(int(jumlah_teks))
        if not daftar:
            print("Belum ada riwayat pengiriman.")
            return
        for baris in daftar:
            print(f"[{baris['waktu']}] {baris['sumber']} -> {baris['tujuan']} "
                  f"{baris['status']} ({baris['keterangan']})")

    # ---------- menu utama ----------

    def menu_perangkat(self) -> None:
        self.menu("PERANGKAT", [
            ("Tambah perangkat", self.tambah_perangkat),
            ("Daftar perangkat", self.daftar_perangkat),
            ("Cari perangkat", self.cari_perangkat),
            ("Ubah IP", self.ubah_ip),
            ("Ubah status online/offline", self.ubah_status),
            ("Hapus perangkat", self.hapus_perangkat),
        ])

    def menu_interface(self) -> None:
        self.menu("INTERFACE", [
            ("Tambah interface", self.tambah_interface),
            ("Daftar interface", self.daftar_interface),
            ("Ubah interface", self.ubah_interface),
            ("Hapus interface", self.hapus_interface),
        ])

    def menu_koneksi(self) -> None:
        self.menu("KONEKSI", [
            ("Hubungkan perangkat", self.hubungkan),
            ("Putuskan koneksi", self.putuskan),
            ("Daftar koneksi", self.daftar_koneksi),
        ])

    def menu_routing(self) -> None:
        self.menu("ROUTING", [
            ("Tambah rute", self.tambah_rute),
            ("Daftar rute", self.daftar_rute),
            ("Hapus rute", self.hapus_rute),
        ])

    def menu_utama(self) -> None:
        while True:
            print("\n=== SIMULASI JARINGAN KOMPUTER ===")
            print("1. Perangkat  (tambah / daftar / ubah / hapus)")
            print("2. Interface  (tambah / daftar)")
            print("3. Koneksi    (hubungkan / putuskan / daftar)")
            print("4. Routing    (tambah rute / daftar rute)")
            print("5. Kirim paket")
            print("6. Riwayat pengiriman")
            print("0. Keluar")
            pilihan = tanya("Pilihan: ")
            if pilihan == "0":
                print("Terima kasih. Sampai jumpa.")
                return
            if pilihan == "1":
                self.menu_perangkat()
            elif pilihan == "2":
                self.menu_interface()
            elif pilihan == "3":
                self.menu_koneksi()
            elif pilihan == "4":
                self.menu_routing()
            elif pilihan == "5":
                self.jalankan(self.kirim_paket)
            elif pilihan == "6":
                self.jalankan(self.riwayat)
            else:
                print("Pilihan tidak valid.")
            if self.keluar:
                return


def main() -> int:
    database = Database("jaringan.db")
    database.inisialisasi()
    aplikasi = Aplikasi(JaringanService(database))
    try:
        aplikasi.menu_utama()
    except (KeyboardInterrupt, EOFError):
        print("\nProgram dihentikan.")
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
