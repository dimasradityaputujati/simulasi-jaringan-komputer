"""Lapisan service: logika bisnis, memanggil repository, tanpa SQL dan tanpa I/O terminal."""

from __future__ import annotations

from typing import Any, Optional

from database import Database
from exceptions import (
    DeviceOfflineError,
    JaringanError,
    PortError,
    RoutingError,
    TopologyError,
)
from models import (
    Interface,
    Koneksi,
    Paket,
    PC,
    Perangkat,
    Router,
    Switch,
    Topologi,
)
from repository import (
    InterfaceRepository,
    KoneksiRepository,
    LogRepository,
    PerangkatRepository,
    RuteRepository,
)


class JaringanService:
    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db or Database()
        self.perangkat_repo = PerangkatRepository(self.db)
        self.interface_repo = InterfaceRepository(self.db)
        self.koneksi_repo = KoneksiRepository(self.db)
        self.rute_repo = RuteRepository(self.db)
        self.log_repo = LogRepository(self.db)

    # ---------- pemuatan state ----------

    def muat_topologi(self, conn: Any) -> Topologi:
        """Bangun objek domain dari basis data; DB tetap sumber kebenaran."""
        topologi = Topologi()
        peta_perangkat: dict[int, Perangkat] = {}
        peta_interface: dict[int, Interface] = {}

        for baris in self.perangkat_repo.semua(conn):
            perangkat = Perangkat.dari_tipe(baris["tipe"], baris["nama"], None, None)
            perangkat.online = bool(baris["online"])
            topologi.tambah_perangkat(perangkat)
            peta_perangkat[int(baris["id"])] = perangkat

        for baris in self.interface_repo.semua(conn):
            perangkat = peta_perangkat.get(int(baris["perangkat_id"]))
            if perangkat is None:
                continue
            iface = Interface(
                baris["nama"],
                baris["mac"],
                baris["ip"],
                int(baris["prefix"]),
                perangkat,
                bool(baris["aktif"]),
            )
            perangkat.tambah_interface(iface)
            peta_interface[int(baris["id"])] = iface

        for perangkat in peta_perangkat.values():
            perangkat.sinkron_identitas()

        for baris in self.koneksi_repo.semua(conn):
            a = peta_interface.get(int(baris["iface_a"]))
            b = peta_interface.get(int(baris["iface_b"]))
            if a is None or b is None:
                continue
            topologi.tambah_koneksi(Koneksi(a, b, int(baris["bandwidth"])))

        for baris in self.rute_repo.semua(conn):
            perangkat = peta_perangkat.get(int(baris["perangkat_id"]))
            if not isinstance(perangkat, Router):
                continue
            perangkat.tambah_rute(
                baris["network"], int(baris["prefix"]), baris["next_hop"], baris["iface"]
            )

        return topologi

    def _topologi(self) -> Topologi:
        with self.db.baca() as conn:
            return self.muat_topologi(conn)

    # ---------- perangkat ----------

    def tambah_perangkat(
        self, tipe: str, nama: str, ip: Optional[str], mac: Optional[str], prefix: int = 24
    ) -> Perangkat:
        perangkat = Perangkat.dari_tipe(tipe, nama, ip, mac, prefix)
        topologi = self._topologi()
        topologi.tambah_perangkat(perangkat)
        with self.db.transaksi() as conn:
            perangkat_id = self.perangkat_repo.tambah(conn, perangkat.nama, tipe, True)
            for iface in perangkat.daftar_interface:
                self.interface_repo.tambah(
                    conn,
                    perangkat_id,
                    iface.nama,
                    iface.mac,
                    iface.ip,
                    iface.prefix,
                )
        return perangkat

    def daftar_perangkat(self) -> list[Perangkat]:
        return self._topologi().daftar_perangkat

    def cari_perangkat(self, nama: str) -> Perangkat:
        perangkat = self._topologi().cari_perangkat_nama(nama)
        if perangkat is None:
            raise TopologyError("Perangkat tidak ditemukan", perangkat=nama)
        return perangkat

    def ubah_ip(self, nama: str, ip_baru: str, nama_iface: str = "eth0") -> None:
        topologi = self._topologi()
        perangkat = topologi.cari_perangkat_nama(nama)
        if perangkat is None:
            raise TopologyError("Perangkat tidak ditemukan", perangkat=nama)
        iface = perangkat.interface(nama_iface)
        if iface is None:
            raise TopologyError("Interface tidak ditemukan", perangkat=nama, interface=nama_iface)
        iface.ip = ip_baru
        topologi.cek_interface_baru(perangkat, iface)
        with self.db.transaksi() as conn:
            baris = self.perangkat_repo.cari_nama(conn, nama)
            data = self.interface_repo.cari(conn, int(baris["id"]), nama_iface)
            self.interface_repo.ubah(
                conn, int(data["id"]), iface.ip, iface.prefix, iface.aktif
            )

    def ubah_status_perangkat(self, nama: str, online: bool) -> None:
        self.cari_perangkat(nama)
        with self.db.transaksi() as conn:
            terpengaruh = self.perangkat_repo.ubah_status(conn, nama, online)
        if terpengaruh == 0:
            raise TopologyError("Perangkat tidak ditemukan", perangkat=nama)

    def hapus_perangkat(self, nama: str) -> None:
        self.cari_perangkat(nama)
        with self.db.transaksi() as conn:
            terpengaruh = self.perangkat_repo.hapus(conn, nama)
        if terpengaruh == 0:
            raise TopologyError("Perangkat tidak ditemukan", perangkat=nama)

    # ---------- interface ----------

    def tambah_interface(
        self,
        nama_perangkat: str,
        nama_iface: str,
        mac: str,
        ip: Optional[str],
        prefix: int = 24,
    ) -> Interface:
        topologi = self._topologi()
        perangkat = topologi.cari_perangkat_nama(nama_perangkat)
        if perangkat is None:
            raise TopologyError("Perangkat tidak ditemukan", perangkat=nama_perangkat)
        if isinstance(perangkat, Switch) and nama_iface.startswith("port"):
            try:
                int(nama_iface[4:])
            except ValueError as galat:
                raise PortError(
                    "Nomor port harus berupa angka", interface=nama_iface
                ) from galat
        iface = Interface(nama_iface, mac, ip, prefix, perangkat)
        perangkat.tambah_interface(iface)
        topologi.cek_interface_baru(perangkat, iface)
        with self.db.transaksi() as conn:
            baris = self.perangkat_repo.cari_nama(conn, nama_perangkat)
            self.interface_repo.tambah(
                conn, int(baris["id"]), iface.nama, iface.mac, iface.ip, iface.prefix
            )
        return iface

    def daftar_interface(self, nama_perangkat: str) -> list[Interface]:
        perangkat = self.cari_perangkat(nama_perangkat)
        return perangkat.daftar_interface

    def ubah_interface(
        self,
        nama_perangkat: str,
        nama_iface: str,
        ip: Optional[str] = None,
        prefix: Optional[int] = None,
        aktif: Optional[bool] = None,
    ) -> None:
        topologi = self._topologi()
        perangkat = topologi.cari_perangkat_nama(nama_perangkat)
        if perangkat is None:
            raise TopologyError("Perangkat tidak ditemukan", perangkat=nama_perangkat)
        iface = perangkat.interface(nama_iface)
        if iface is None:
            raise TopologyError(
                "Interface tidak ditemukan", perangkat=nama_perangkat, interface=nama_iface
            )
        if ip is not None:
            iface.ip = ip
        if prefix is not None:
            iface.prefix = prefix
        if aktif is not None:
            iface.aktif = aktif
        topologi.cek_interface_baru(perangkat, iface)
        with self.db.transaksi() as conn:
            baris = self.perangkat_repo.cari_nama(conn, nama_perangkat)
            data = self.interface_repo.cari(conn, int(baris["id"]), nama_iface)
            self.interface_repo.ubah(
                conn, int(data["id"]), iface.ip, iface.prefix, iface.aktif
            )

    def hapus_interface(self, nama_perangkat: str, nama_iface: str) -> None:
        topologi = self._topologi()
        perangkat = topologi.cari_perangkat_nama(nama_perangkat)
        if perangkat is None:
            raise TopologyError("Perangkat tidak ditemukan", perangkat=nama_perangkat)
        perangkat.hapus_interface(nama_iface)
        with self.db.transaksi() as conn:
            baris = self.perangkat_repo.cari_nama(conn, nama_perangkat)
            data = self.interface_repo.cari(conn, int(baris["id"]), nama_iface)
            if data is None:
                raise TopologyError(
                    "Interface tidak ditemukan", perangkat=nama_perangkat, interface=nama_iface
                )
            self.interface_repo.hapus(conn, int(data["id"]))

    # ---------- koneksi ----------

    def hubungkan(
        self,
        nama_a: str,
        iface_a: str,
        nama_b: str,
        iface_b: str,
        bandwidth: int,
    ) -> Koneksi:
        topologi = self._topologi()
        a = topologi.cari_perangkat_nama(nama_a)
        b = topologi.cari_perangkat_nama(nama_b)
        if a is None:
            raise TopologyError("Perangkat tidak ditemukan", perangkat=nama_a)
        if b is None:
            raise TopologyError("Perangkat tidak ditemukan", perangkat=nama_b)
        ujung_a = a.interface(iface_a)
        ujung_b = b.interface(iface_b)
        if ujung_a is None:
            raise TopologyError("Interface tidak ditemukan", perangkat=nama_a, interface=iface_a)
        if ujung_b is None:
            raise TopologyError("Interface tidak ditemukan", perangkat=nama_b, interface=iface_b)
        koneksi = Koneksi(ujung_a, ujung_b, bandwidth)
        topologi.tambah_koneksi(koneksi)
        with self.db.transaksi() as conn:
            id_a = self._id_interface(conn, nama_a, iface_a)
            id_b = self._id_interface(conn, nama_b, iface_b)
            self.koneksi_repo.tambah(conn, id_a, id_b, koneksi.bandwidth)
        return koneksi

    def _id_interface(self, conn: Any, nama_perangkat: str, iface: str) -> int:
        baris = self.perangkat_repo.cari_nama(conn, nama_perangkat)
        data = self.interface_repo.cari(conn, int(baris["id"]), iface)
        if data is None:
            raise TopologyError("Interface tidak ditemukan", perangkat=nama_perangkat, interface=iface)
        return int(data["id"])

    def putuskan(self, koneksi_id: int) -> None:
        with self.db.transaksi() as conn:
            if self.koneksi_repo.cari_id(conn, koneksi_id) is None:
                raise TopologyError("Koneksi tidak ditemukan", koneksi=koneksi_id)
            self.koneksi_repo.hapus(conn, koneksi_id)

    def daftar_koneksi(self) -> list[Koneksi]:
        return self._topologi().daftar_koneksi

    # ---------- rute ----------

    def tambah_rute(
        self, nama_perangkat: str, network: str, prefix: int, next_hop: str, iface: str
    ) -> None:
        topologi = self._topologi()
        perangkat = topologi.cari_perangkat_nama(nama_perangkat)
        if perangkat is None:
            raise TopologyError("Perangkat tidak ditemukan", perangkat=nama_perangkat)
        if not isinstance(perangkat, Router):
            raise TopologyError("Rute hanya dapat ditambahkan ke Router", perangkat=nama_perangkat)
        perangkat.tambah_rute(network, prefix, next_hop, iface)
        with self.db.transaksi() as conn:
            baris = self.perangkat_repo.cari_nama(conn, nama_perangkat)
            self.rute_repo.tambah(
                conn, int(baris["id"]), network, int(prefix), next_hop, iface
            )

    def daftar_rute(self, nama_perangkat: str) -> list[tuple[str, int, str, str]]:
        perangkat = self.cari_perangkat(nama_perangkat)
        if not isinstance(perangkat, Router):
            raise TopologyError("Perangkat bukan Router", perangkat=nama_perangkat)
        return perangkat.daftar_rute

    def hapus_rute(self, rute_id: int) -> None:
        with self.db.transaksi() as conn:
            if self.rute_repo.cari_id(conn, rute_id) is None:
                raise TopologyError("Rute tidak ditemukan", rute=rute_id)
            self.rute_repo.hapus(conn, rute_id)

    # ---------- paket ----------

    def kirim_paket(self, ip_sumber: str, ip_tujuan: str, payload: str) -> dict[str, object]:
        topologi = self._topologi()
        sumber = topologi.cari_perangkat_ip(ip_sumber)
        if sumber is None:
            raise TopologyError("Perangkat sumber tidak ditemukan", ip=ip_sumber)
        tujuan = topologi.cari_perangkat_ip(ip_tujuan)
        if tujuan is None:
            raise RoutingError("Tujuan tidak ditemukan di topologi", ip=ip_tujuan)
        if not sumber.online:
            raise DeviceOfflineError("Perangkat sumber sedang offline", perangkat=sumber.nama)
        if not tujuan.online:
            raise DeviceOfflineError("Perangkat tujuan sedang offline", perangkat=tujuan.nama)

        paket = Paket(ip_sumber, ip_tujuan, payload)
        paket.sumber_mac = sumber.mac
        paket.tujuan_mac = tujuan.mac
        paket.jejak.append(f"Kirim {ip_sumber} -> {ip_tujuan}  ({payload})")

        aktif = sumber.awal_jalur(topologi)
        sebelumnya = sumber
        dikunjungi: set[str] = set()
        try:
            if aktif is None:
                raise RoutingError("Perangkat sumber tidak terhubung ke jaringan", perangkat=sumber.nama)
            langkah = 0
            while aktif is not None:
                langkah += 1
                if langkah > 32:
                    raise RoutingError("Jalur terlalu panjang, kemungkinan loop")
                if aktif.nama in dikunjungi:
                    raise RoutingError("Loop terdeteksi", perangkat=aktif.nama)
                dikunjungi.add(aktif.nama)
                paket.dari = sebelumnya.nama
                berikut = aktif.proses_paket(paket, topologi)
                sebelumnya = aktif
                aktif = berikut
        except JaringanError as galat:
            galat.jejak = list(paket.jejak)
            self._catat_log(ip_sumber, ip_tujuan, "GAGAL", str(galat))
            raise
        except Exception:
            # Jalur kritis: kegagalan tak terduga tetap dicatat, lalu diteruskan.
            self._catat_log(ip_sumber, ip_tujuan, "GAGAL", "kesalahan internal")
            raise

        self._catat_log(ip_sumber, ip_tujuan, "TERKIRIM", payload)
        return {
            "status": "TERKIRIM",
            "jejak": list(paket.jejak),
            "sumber": sumber.nama,
            "tujuan": tujuan.nama,
        }

    def _catat_log(self, sumber: str, tujuan: str, status: str, keterangan: str) -> None:
        with self.db.transaksi() as conn:
            self.log_repo.catat(conn, sumber, tujuan, status, keterangan)

    def riwayat(self, jumlah: int = 10) -> list[Any]:
        with self.db.baca() as conn:
            return self.log_repo.terakhir(conn, jumlah)

