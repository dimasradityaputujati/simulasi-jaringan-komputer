"""Unit test validasi domain dan setiap custom exception.

Jalankan dari akar repository:  python -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from exceptions import (  # noqa: E402
    DeviceOfflineError,
    InvalidAddressError,
    JaringanError,
    PacketError,
    PortError,
    RoutingError,
    TTLExpiredError,
    TopologyError,
)
from models import PC, Interface, Koneksi, Paket, Perangkat, Router, Switch, Topologi  # noqa: E402

MAC_PC = "AA:BB:CC:00:00:05"
MAC_R1 = "AA:BB:CC:00:00:01"
MAC_R2 = "AA:BB:CC:00:00:02"
MAC_PC2 = "AA:BB:CC:00:00:06"


def buat_topologi() -> Topologi:
    topologi = Topologi()
    r1 = Router("R1", "10.0.0.1", MAC_R1)
    r1.tambah_interface(Interface("eth1", MAC_R2, "192.168.10.1", 24, r1))
    r1.tambah_rute("192.168.10.0", 24, "192.168.10.10", "eth1")
    pc = PC("PC-A", "10.0.0.5", MAC_PC)
    sw = Switch("SW1", None, "AA:BB:CC:00:00:99")
    sw.tambah_interface(Interface("port2", "AA:BB:CC:00:00:A2", None, 24, sw))
    topologi.tambah_perangkat(r1)
    topologi.tambah_perangkat(pc)
    topologi.tambah_perangkat(sw)
    topologi.tambah_koneksi(Koneksi(pc.interface("eth0"), sw.interface("port2"), 100))
    topologi.tambah_koneksi(Koneksi(sw.interface("port1"), r1.interface("eth0"), 100))
    return topologi


class TestAbstraksi(unittest.TestCase):
    def test_perangkat_tidak_bisa_diinstansiasi(self) -> None:
        with self.assertRaises(TypeError):
            Perangkat("X", "1.1.1.1", "AA:BB:CC:DD:EE:FF")

    def test_subclass_mewarisi_perangkat(self) -> None:
        self.assertIsInstance(PC("PC", "1.1.1.1", MAC_PC), Perangkat)
        self.assertIsInstance(Router("R", "1.1.1.2", MAC_R1), Perangkat)
        self.assertIsInstance(Switch("S", None, MAC_R2), Perangkat)


class TestValidasiAlamat(unittest.TestCase):
    def test_ip_valid(self) -> None:
        self.assertEqual(Perangkat.validasi_ip("192.168.1.1"), "192.168.1.1")

    def test_ip_format_salah(self) -> None:
        for nilai in ("192.168.1", "999.1.1.1", "192.168.1.256", "abc"):
            with self.subTest(nilai=nilai):
                with self.assertRaises(InvalidAddressError):
                    Perangkat.validasi_ip(nilai)

    def test_mac_harus_huruf_besar(self) -> None:
        with self.assertRaises(InvalidAddressError):
            Perangkat.validasi_mac("aa:bb:cc:dd:ee:ff")

    def test_mac_valid(self) -> None:
        self.assertEqual(Perangkat.validasi_mac("AA:BB:CC:DD:EE:FF"), "AA:BB:CC:DD:EE:FF")

    def test_hostname_kosong(self) -> None:
        with self.assertRaises(TopologyError):
            PC("   ", "1.1.1.1", MAC_PC)


class TestValidasiTopologi(unittest.TestCase):
    def test_duplikat_ip(self) -> None:
        topologi = buat_topologi()
        with self.assertRaises(TopologyError):
            topologi.tambah_perangkat(PC("PC-B", "10.0.0.5", MAC_PC2))

    def test_duplikat_mac(self) -> None:
        topologi = buat_topologi()
        with self.assertRaises(TopologyError):
            topologi.tambah_perangkat(PC("PC-B", "10.0.0.7", MAC_PC))

    def test_port_di_luar_rentang(self) -> None:
        sw = Switch("SW2", None, "AA:BB:CC:00:00:98")
        with self.assertRaises(PortError):
            sw.tambah_interface(Interface("port25", "AA:BB:CC:00:00:25", None, 24, sw))

    def test_port_sudah_dipakai(self) -> None:
        sw = Switch("SW3", None, "AA:BB:CC:00:00:97")
        with self.assertRaises(PortError):
            sw.tambah_interface(Interface("port1", "AA:BB:CC:00:00:11", None, 24, sw))

    def test_koneksi_ke_diri_sendiri(self) -> None:
        pc = PC("PC-C", "10.0.0.9", MAC_PC2)
        with self.assertRaises(TopologyError):
            Koneksi(pc.interface("eth0"), pc.interface("eth0"), 10)

    def test_bandwidth_tidak_positif(self) -> None:
        topologi = buat_topologi()
        r1 = topologi.cari_perangkat_nama("R1")
        pc = topologi.cari_perangkat_nama("PC-A")
        with self.assertRaises(TopologyError):
            Koneksi(r1.interface("eth1"), pc.interface("eth0"), 0)


class TestValidasiPaket(unittest.TestCase):
    def test_ttl_di_luar_rentang(self) -> None:
        with self.assertRaises(PacketError):
            Paket("10.0.0.1", "10.0.0.2", "ping", ttl=300)

    def test_payload_kosong(self) -> None:
        with self.assertRaises(PacketError):
            Paket("10.0.0.1", "10.0.0.2", "   ")


class TestPerilakuPerangkat(unittest.TestCase):
    def test_pc_menolak_paket_bukan_tujuannya(self) -> None:
        topologi = buat_topologi()
        pc = topologi.cari_perangkat_nama("PC-A")
        paket = Paket("10.0.0.1", "10.0.0.9", "ping")
        with self.assertRaises(PacketError):
            pc.proses_paket(paket, topologi)

    def test_perangkat_offline_menolak_paket(self) -> None:
        topologi = buat_topologi()
        pc = topologi.cari_perangkat_nama("PC-A")
        pc.online = False
        paket = Paket("10.0.0.1", "10.0.0.5", "ping")
        with self.assertRaises(DeviceOfflineError):
            pc.proses_paket(paket, topologi)

    def test_router_tanpa_rute(self) -> None:
        topologi = buat_topologi()
        r1 = topologi.cari_perangkat_nama("R1")
        paket = Paket("10.0.0.5", "172.16.0.9", "ping")
        with self.assertRaises(RoutingError):
            r1.proses_paket(paket, topologi)

    def test_ttl_habis_di_router(self) -> None:
        topologi = buat_topologi()
        r1 = topologi.cari_perangkat_nama("R1")
        paket = Paket("10.0.0.5", "192.168.10.10", "ping", ttl=1)
        with self.assertRaises(TTLExpiredError):
            r1.proses_paket(paket, topologi)

    def test_router_menurunkan_ttl(self) -> None:
        topologi = buat_topologi()
        r1 = topologi.cari_perangkat_nama("R1")
        r1.tambah_rute("192.168.20.0", 24, "10.0.0.5", "eth1")
        paket = Paket("10.0.0.5", "192.168.20.10", "ping", ttl=64)
        r1.proses_paket(paket, topologi)
        self.assertEqual(paket.ttl, 63)

    def test_longest_prefix_match(self) -> None:
        r1 = Router("R2", "10.1.0.1", MAC_R1)
        r1.tambah_rute("0.0.0.0", 0, "10.1.0.2", "eth0")
        r1.tambah_rute("10.1.0.0", 16, "10.1.0.3", "eth0")
        r1.tambah_rute("10.1.5.0", 24, "10.1.0.4", "eth0")
        rute = r1.cari_rute("10.1.5.9")
        self.assertIsNotNone(rute)
        self.assertEqual(rute[2], "10.1.0.4")
        self.assertEqual(rute[1], 24)

    def test_switch_mempertahankan_ttl_dan_meneruskan(self) -> None:
        topologi = buat_topologi()
        sw = topologi.cari_perangkat_nama("SW1")
        paket_naik = Paket("10.0.0.5", "10.0.0.1", "ping", ttl=64)
        paket_naik.sumber_mac = MAC_PC
        paket_naik.tujuan_mac = MAC_R1
        paket_naik.dari = "PC-A"
        sw.proses_paket(paket_naik, topologi)
        self.assertEqual(paket_naik.ttl, 64)

        paket_turun = Paket("10.0.0.1", "10.0.0.5", "balasan", ttl=64)
        paket_turun.sumber_mac = MAC_R1
        paket_turun.tujuan_mac = MAC_PC
        paket_turun.dari = "R1"
        berikut = sw.proses_paket(paket_turun, topologi)
        self.assertIsNotNone(berikut)
        self.assertEqual(berikut.nama, "PC-A")
        self.assertEqual(paket_turun.ttl, 64)

    def test_str_dan_eq(self) -> None:
        satu = PC("PC-A", "10.0.0.5", MAC_PC)
        dua = PC("PC-A", "10.0.0.5", MAC_PC)
        lain = PC("PC-B", "10.0.0.6", MAC_PC2)
        self.assertEqual(satu, dua)
        self.assertNotEqual(satu, lain)
        self.assertIn("PC-A", str(satu))

    def test_semua_turunan_jaringan_error(self) -> None:
        for kelas in (
            InvalidAddressError,
            DeviceOfflineError,
            PacketError,
            TTLExpiredError,
            RoutingError,
            PortError,
            TopologyError,
        ):
            with self.subTest(kelas=kelas.__name__):
                self.assertTrue(issubclass(kelas, JaringanError))


if __name__ == "__main__":
    unittest.main()
