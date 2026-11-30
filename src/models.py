"""Entitas domain simulasi jaringan: perangkat, interface, koneksi, paket, topologi.

Modul ini tidak menyentuh basis data. Semua perilaku perangkat dipanggil
melalui polimorfisme method, bukan pengecekan tipe.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import Optional

from exceptions import (
    DeviceOfflineError,
    InvalidAddressError,
    PacketError,
    PortError,
    RoutingError,
    TTLExpiredError,
    TopologyError,
)

_POLA_IP = re.compile(r"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$")
_POLA_MAC = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$")
_POLA_PORT = re.compile(r"^port(\d+)$")

PORT_MIN = 1
PORT_MAX = 24


def ip_ke_int(ip: str) -> int:
    """Ubah alamat IPv4 menjadi bilangan bulat untuk pencarian prefix."""
    oktet = [int(bagian) for bagian in ip.split(".")]
    hasil = 0
    for nilai in oktet:
        hasil = (hasil << 8) | nilai
    return hasil


def prefix_ke_mask(prefix: int) -> int:
    """Bentuk mask 32-bit dari panjang prefix."""
    if prefix == 0:
        return 0
    return ((1 << prefix) - 1) << (32 - prefix)


class Interface:
    """Satu antarmuka jaringan milik sebuah perangkat (komposisi, bukan warisan)."""

    def __init__(
        self,
        nama: str,
        mac: str,
        ip: Optional[str] = None,
        prefix: int = 24,
        perangkat: Optional["Perangkat"] = None,
        aktif: bool = True,
    ) -> None:
        if perangkat is None:
            raise TopologyError("Interface harus dimiliki sebuah perangkat", interface=nama)
        self._nama = str(nama).strip()
        if not self._nama:
            raise TopologyError("Nama interface tidak boleh kosong")
        self._mac = Perangkat.validasi_mac(mac)
        self._ip = Perangkat.validasi_ip(ip) if ip else None
        self._prefix = 0
        self.prefix = prefix
        self._aktif = bool(aktif)
        self._perangkat = perangkat
        self._tetangga: list["Interface"] = []

    @property
    def nama(self) -> str:
        return self._nama

    @property
    def mac(self) -> str:
        return self._mac

    @property
    def ip(self) -> Optional[str]:
        return self._ip

    @ip.setter
    def ip(self, nilai: Optional[str]) -> None:
        if nilai in (None, ""):
            self._ip = None
            return
        self._ip = Perangkat.validasi_ip(str(nilai))

    @property
    def prefix(self) -> int:
        return self._prefix

    @prefix.setter
    def prefix(self, nilai: int) -> None:
        try:
            angka = int(nilai)
        except (TypeError, ValueError) as galat:
            raise InvalidAddressError("Prefix harus bilangan 0-32", nilai=nilai) from galat
        if not 0 <= angka <= 32:
            raise InvalidAddressError("Prefix harus bilangan 0-32", nilai=nilai)
        self._prefix = angka

    @property
    def aktif(self) -> bool:
        return self._aktif

    @aktif.setter
    def aktif(self, nilai: bool) -> None:
        self._aktif = bool(nilai)

    @property
    def perangkat(self) -> "Perangkat":
        return self._perangkat

    @property
    def tetangga(self) -> list["Interface"]:
        return list(self._tetangga)

    def sambung(self, lain: "Interface") -> None:
        if lain is self:
            raise TopologyError("Interface tidak boleh terhubung ke dirinya sendiri", interface=self._nama)
        if lain not in self._tetangga:
            self._tetangga.append(lain)
        if self not in lain._tetangga:
            lain._tetangga.append(self)

    def lepas(self, lain: "Interface") -> None:
        if lain in self._tetangga:
            self._tetangga.remove(lain)
        if self in lain._tetangga:
            lain._tetangga.remove(self)

    def port(self) -> Optional[int]:
        """Nomor port bila nama interface berbentuk 'portN' (dipakai switch)."""
        cocok = _POLA_PORT.fullmatch(self._nama)
        return int(cocok.group(1)) if cocok else None

    def __str__(self) -> str:
        alamat = self._ip or "tanpa-ip"
        return f"{self._perangkat.nama}:{self._nama} ({alamat})"


class Koneksi:
    """Sambungan fisik antara dua interface dengan bandwidth tertentu."""

    def __init__(self, iface_a: Interface, iface_b: Interface, bandwidth: int) -> None:
        if iface_a.perangkat is iface_b.perangkat:
            raise TopologyError(
                "Perangkat tidak boleh dihubungkan ke dirinya sendiri",
                perangkat=iface_a.perangkat.nama,
            )
        self._bandwidth = 0
        self.bandwidth = bandwidth
        self._iface_a = iface_a
        self._iface_b = iface_b
        iface_a.sambung(iface_b)

    @property
    def iface_a(self) -> Interface:
        return self._iface_a

    @property
    def iface_b(self) -> Interface:
        return self._iface_b

    @property
    def bandwidth(self) -> int:
        return self._bandwidth

    @bandwidth.setter
    def bandwidth(self, nilai: int) -> None:
        try:
            angka = int(nilai)
        except (TypeError, ValueError) as galat:
            raise TopologyError("Bandwidth harus bilangan positif", bandwidth=nilai) from galat
        if angka <= 0:
            raise TopologyError("Bandwidth harus lebih besar dari 0", bandwidth=nilai)
        self._bandwidth = angka

    def ujung_lain(self, iface: Interface) -> Interface:
        return self._iface_b if iface is self._iface_a else self._iface_a

    def __str__(self) -> str:
        return f"{self._iface_a} <-> {self._iface_b} ({self._bandwidth} Mbps)"


class Paket:
    """Paket data yang dikirim antar perangkat."""

    def __init__(self, sumber: str, tujuan: str, payload: str, ttl: int = 64) -> None:
        self._sumber = Perangkat.validasi_ip(sumber)
        self._tujuan = Perangkat.validasi_ip(tujuan)
        if not payload or not str(payload).strip():
            raise PacketError("Payload paket tidak boleh kosong", sumber=sumber, tujuan=tujuan)
        self._payload = str(payload)
        self._ttl = 0
        self.ttl = ttl
        self.sumber_mac: Optional[str] = None
        self.tujuan_mac: Optional[str] = None
        self.dari: Optional[str] = None
        self.jejak: list[str] = []

    @property
    def sumber(self) -> str:
        return self._sumber

    @property
    def tujuan(self) -> str:
        return self._tujuan

    @property
    def payload(self) -> str:
        return self._payload

    @property
    def ttl(self) -> int:
        return self._ttl

    @ttl.setter
    def ttl(self, nilai: int) -> None:
        try:
            angka = int(nilai)
        except (TypeError, ValueError) as galat:
            raise PacketError("TTL harus bilangan 0-255", ttl=nilai) from galat
        if not 0 <= angka <= 255:
            raise PacketError("TTL harus bilangan 0-255", ttl=nilai)
        self._ttl = angka

    def __str__(self) -> str:
        return f"Paket {self._sumber} -> {self._tujuan} TTL={self._ttl} ({self._payload})"


class Perangkat(ABC):
    """Abstraksi perangkat jaringan.

    Tidak dapat diinstansiasi langsung karena memiliki abstractmethod.
    """

    _IFACE_UTAMA = "eth0"

    def __init__(
        self,
        nama: str,
        ip: Optional[str] = None,
        mac: Optional[str] = None,
        prefix: int = 24,
    ) -> None:
        self._nama = ""
        self.nama = nama
        self._interface: list[Interface] = []
        self.__ip: Optional[str] = None
        self.__mac: Optional[str] = None
        self._aktif = True
        if mac is not None:
            self.__mac = self.validasi_mac(mac)
        if ip is not None:
            self.__ip = self.validasi_ip(ip)
        if mac is not None:
            self._interface.append(
                Interface(self._IFACE_UTAMA, mac, self.__ip, prefix, self)
            )

    # ---------- validasi statis ----------

    @staticmethod
    def validasi_ip(nilai: Optional[str]) -> str:
        if nilai is None or not str(nilai).strip():
            raise InvalidAddressError("Alamat IP tidak boleh kosong")
        teks = str(nilai).strip()
        cocok = _POLA_IP.fullmatch(teks)
        if cocok is None:
            raise InvalidAddressError("Format IP tidak valid (contoh 192.168.1.1)", ip=teks)
        for bagian in cocok.groups():
            if int(bagian) > 255:
                raise InvalidAddressError("Oktet IP harus 0-255", ip=teks, oktet=bagian)
        return teks

    @staticmethod
    def validasi_mac(nilai: Optional[str]) -> str:
        if nilai is None or not str(nilai).strip():
            raise InvalidAddressError("Alamat MAC tidak boleh kosong")
        teks = str(nilai).strip()
        if _POLA_MAC.fullmatch(teks) is None:
            raise InvalidAddressError(
                "Format MAC tidak valid, gunakan huruf besar (contoh AA:BB:CC:DD:EE:FF)",
                mac=teks,
            )
        return teks

    # ---------- property dengan enkapsulasi ----------

    @property
    def nama(self) -> str:
        return self._nama

    @nama.setter
    def nama(self, nilai: str) -> None:
        if nilai is None or not str(nilai).strip():
            raise TopologyError("Hostname tidak boleh kosong")
        self._nama = str(nilai).strip()

    @property
    def ip(self) -> Optional[str]:
        return self.__ip

    @ip.setter
    def ip(self, nilai: Optional[str]) -> None:
        self.__ip = self.validasi_ip(nilai)
        utama = self.interface(self._IFACE_UTAMA)
        if utama is not None:
            utama.ip = self.__ip

    @property
    def mac(self) -> Optional[str]:
        """Getter read-only: MAC perangkat tidak dapat diubah setelah dibuat."""
        if self.__mac is not None:
            return self.__mac
        utama = self.interface(self._IFACE_UTAMA)
        return utama.mac if utama is not None else None

    def sinkron_identitas(self) -> None:
        """Samakan IP/MAC perangkat dengan interface utamanya setelah dimuat dari DB."""
        if not self._interface:
            return
        utama = self.interface(self._IFACE_UTAMA) or self._interface[0]
        self.__ip = utama.ip
        self.__mac = utama.mac

    @property
    def online(self) -> bool:
        return self._aktif

    @online.setter
    def online(self, nilai: bool) -> None:
        self._aktif = bool(nilai)

    # ---------- kontrak abstrak ----------

    @abstractmethod
    def proses_paket(self, paket: Paket, topologi: "Topologi") -> Optional["Perangkat"]:
        """Proses satu paket, kembalikan perangkat tujuan hop berikutnya."""

    @abstractmethod
    def info(self) -> str:
        """Ringkasan satu baris perangkat untuk ditampilkan."""

    # ---------- operasi umum ----------

    @property
    def daftar_interface(self) -> list[Interface]:
        return list(self._interface)

    def interface(self, nama: str) -> Optional[Interface]:
        for iface in self._interface:
            if iface.nama == nama:
                return iface
        return None

    def tambah_interface(self, iface: Interface) -> None:
        if self.interface(iface.nama) is not None:
            raise TopologyError(
                "Nama interface sudah ada pada perangkat ini",
                perangkat=self._nama,
                interface=iface.nama,
            )
        self._interface.append(iface)

    def hapus_interface(self, nama: str) -> None:
        iface = self.interface(nama)
        if iface is None:
            raise TopologyError("Interface tidak ditemukan", perangkat=self._nama, interface=nama)
        if len(self._interface) <= 1:
            raise TopologyError("Perangkat harus memiliki minimal satu interface", perangkat=self._nama)
        for tetangga in iface.tetangga:
            iface.lepas(tetangga)
        self._interface.remove(iface)

    def awal_jalur(self, topologi: "Topologi") -> Optional["Perangkat"]:
        """Perangkat pertama yang memproses paket yang berasal dari perangkat ini."""
        return self

    @classmethod
    def dari_tipe(
        cls,
        tipe: str,
        nama: str,
        ip: Optional[str] = None,
        mac: Optional[str] = None,
        prefix: int = 24,
    ) -> "Perangkat":
        """Factory: bangun subclass yang tepat dari kode tipe."""
        kunci = str(tipe).strip().lower()
        kelas = _PABRIK.get(kunci)
        if kelas is None:
            raise TopologyError("Tipe perangkat tidak dikenal (PC/Switch/Router)", tipe=tipe)
        return kelas(nama, ip, mac, prefix)

    def __str__(self) -> str:
        status = "online" if self._aktif else "offline"
        return f"{self.__class__.__name__} {self._nama} [{self.__ip or '-'}] ({status})"

    def __eq__(self, lain: object) -> bool:
        if not isinstance(lain, Perangkat):
            return NotImplemented
        return type(self) is type(lain) and self._nama == lain._nama

    def __hash__(self) -> int:
        return hash((type(self).__name__, self._nama))


class PC(Perangkat):
    """Komputer klien: hanya menerima paket yang dialamatkan kepadanya."""

    def proses_paket(self, paket: Paket, topologi: "Topologi") -> Optional[Perangkat]:
        if not self.online:
            raise DeviceOfflineError("Perangkat tujuan sedang offline", perangkat=self.nama)
        if paket.tujuan != self.ip:
            raise PacketError(
                "Paket dibuang karena bukan untuk PC ini",
                perangkat=self.nama,
                tujuan=paket.tujuan,
            )
        paket.jejak.append(f"  {self.nama:<6}: paket diterima")
        return None

    def info(self) -> str:
        gateway = self._gateway or "-"
        return f"PC     {self.nama:<10} IP {self.ip or '-':<15} gateway {gateway}"

    def __init__(self, nama: str, ip: Optional[str] = None, mac: Optional[str] = None, prefix: int = 24) -> None:
        super().__init__(nama, ip, mac, prefix)
        self._gateway: Optional[str] = None

    @property
    def gateway(self) -> Optional[str]:
        return self._gateway

    @gateway.setter
    def gateway(self, nilai: Optional[str]) -> None:
        self._gateway = self.validasi_ip(nilai) if nilai else None

    def awal_jalur(self, topologi: "Topologi") -> Optional[Perangkat]:
        tetangga = topologi.tetangga(self)
        return tetangga[0] if tetangga else None


class Switch(Perangkat):
    """Switch layer-2: belajar MAC per port, forward atau flood tanpa mengubah TTL."""

    _IFACE_UTAMA = "port1"

    def __init__(self, nama: str, ip: Optional[str] = None, mac: Optional[str] = None, prefix: int = 24) -> None:
        super().__init__(nama, ip, mac, prefix)
        self._mac_table: dict[str, int] = {}

    def tambah_interface(self, iface: Interface) -> None:
        nomor = iface.port()
        if nomor is None:
            raise PortError(
                "Interface switch harus bernama port1..port24", interface=iface.nama
            )
        if not PORT_MIN <= nomor <= PORT_MAX:
            raise PortError(
                f"Nomor port harus {PORT_MIN}-{PORT_MAX}", port=nomor
            )
        for lama in self._interface:
            if lama.port() == nomor:
                raise PortError("Nomor port sudah dipakai", perangkat=self.nama, port=nomor)
        super().tambah_interface(iface)

    def _port_masuk(self, paket: Paket) -> Optional[int]:
        if paket.dari is None:
            return None
        for iface in self._interface:
            for tetangga in iface.tetangga:
                if tetangga.perangkat.nama == paket.dari:
                    return iface.port()
        return None

    def _port_tujuan(self, nomor: int) -> Optional[Perangkat]:
        for iface in self._interface:
            if iface.port() == nomor and iface.tetangga:
                return iface.tetangga[0].perangkat
        return None

    def proses_paket(self, paket: Paket, topologi: "Topologi") -> Optional[Perangkat]:
        if not self.online:
            raise DeviceOfflineError("Switch sedang offline", perangkat=self.nama)
        masuk = self._port_masuk(paket)
        if paket.sumber_mac is not None and masuk is not None:
            self._mac_table[paket.sumber_mac] = masuk

        tujuan_port = self._mac_table.get(paket.tujuan_mac or "")
        if tujuan_port is not None and tujuan_port != masuk:
            paket.jejak.append(
                f"  {self.nama:<6}: MAC {paket.tujuan_mac} ada di port {tujuan_port}"
            )
            berikut = self._port_tujuan(tujuan_port)
            if berikut is None:
                raise RoutingError("Port tujuan tidak terhubung", switch=self.nama, port=tujuan_port)
            return berikut

        paket.jejak.append(f"  {self.nama:<6}: MAC {paket.tujuan_mac} belum dikenal, flood")
        kandidat = [
            iface
            for iface in self._interface
            if iface.tetangga and iface.port() != masuk
        ]
        if not kandidat:
            raise RoutingError("Tidak ada port aktif untuk flood", switch=self.nama)
        kandidat.sort(key=lambda i: i.port() or 0)
        return kandidat[0].tetangga[0].perangkat

    def info(self) -> str:
        port_aktif = sum(1 for iface in self._interface if iface.tetangga)
        return f"Switch {self.nama:<10} port terpakai {port_aktif}/{len(self._interface)}"


class Router(Perangkat):
    """Router layer-3: kurangi TTL, cari rute longest prefix match, teruskan."""

    def __init__(self, nama: str, ip: Optional[str] = None, mac: Optional[str] = None, prefix: int = 24) -> None:
        super().__init__(nama, ip, mac, prefix)
        self._rute: list[tuple[str, int, str, str]] = []

    @property
    def daftar_rute(self) -> list[tuple[str, int, str, str]]:
        return list(self._rute)

    def tambah_rute(self, network: str, prefix: int, next_hop: str, iface: str) -> None:
        jaringan = self.validasi_ip(network)
        hop = self.validasi_ip(next_hop)
        if self.interface(iface) is None:
            raise TopologyError("Interface rute tidak ada di router", perangkat=self.nama, interface=iface)
        if not 0 <= int(prefix) <= 32:
            raise InvalidAddressError("Prefix rute harus 0-32", prefix=prefix)
        self._rute.append((jaringan, int(prefix), hop, iface))

    def cari_rute(self, tujuan: str) -> Optional[tuple[str, int, str, str]]:
        """Longest prefix match: prefix terpanjang yang cocok dengan tujuan."""
        nilai = ip_ke_int(tujuan)
        terbaik: Optional[tuple[str, int, str, str]] = None
        for rute in self._rute:
            jaringan, prefix, _hop, _iface = rute
            mask = prefix_ke_mask(prefix)
            if (ip_ke_int(jaringan) & mask) == (nilai & mask):
                if terbaik is None or prefix > terbaik[1]:
                    terbaik = rute
        return terbaik

    def proses_paket(self, paket: Paket, topologi: "Topologi") -> Optional[Perangkat]:
        if not self.online:
            raise DeviceOfflineError("Router sedang offline", perangkat=self.nama)
        ttl_lama = paket.ttl
        paket.ttl = ttl_lama - 1
        if paket.ttl <= 0:
            raise TTLExpiredError(
                "TTL habis, paket dibuang di router", perangkat=self.nama, ttl=ttl_lama
            )
        rute = self.cari_rute(paket.tujuan)
        if rute is None:
            raise RoutingError(
                "Tidak ada rute menuju tujuan", perangkat=self.nama, tujuan=paket.tujuan
            )
        _jaringan, _prefix, next_hop, iface = rute
        berikut = topologi.cari_perangkat_ip(next_hop)
        if berikut is None:
            raise RoutingError(
                "Next hop tidak ditemukan di topologi",
                perangkat=self.nama,
                next_hop=next_hop,
            )
        paket.jejak.append(
            f"  {self.nama:<6}: TTL {ttl_lama} -> {paket.ttl}, rute via {berikut.nama} ({iface})"
        )
        return berikut

    def info(self) -> str:
        return f"Router {self.nama:<10} IP {self.ip or '-':<15} rute {len(self._rute)}"


class Topologi:
    """Agregasi perangkat dan koneksi, sekaligus penjaga keunikan IP dan MAC."""

    def __init__(self) -> None:
        self._perangkat: list[Perangkat] = []
        self._koneksi: list[Koneksi] = []

    @property
    def daftar_perangkat(self) -> list[Perangkat]:
        return list(self._perangkat)

    @property
    def daftar_koneksi(self) -> list[Koneksi]:
        return list(self._koneksi)

    def tambah_perangkat(self, perangkat: Perangkat) -> None:
        if self.cari_perangkat_nama(perangkat.nama) is not None:
            raise TopologyError("Hostname sudah dipakai", perangkat=perangkat.nama)
        for iface in perangkat.daftar_interface:
            self._cek_duplikat_alamat(iface, perangkat)
        self._perangkat.append(perangkat)

    def _cek_duplikat_alamat(self, iface: Interface, pemilik: Perangkat) -> None:
        for lain in self._perangkat:
            if lain is pemilik:
                continue
            for milik_lain in lain.daftar_interface:
                if iface.ip is not None and iface.ip == milik_lain.ip:
                    raise TopologyError(
                        "Alamat IP sudah dipakai perangkat lain",
                        ip=iface.ip,
                        perangkat=lain.nama,
                    )
                if iface.mac == milik_lain.mac:
                    raise TopologyError(
                        "Alamat MAC sudah dipakai perangkat lain",
                        mac=iface.mac,
                        perangkat=lain.nama,
                    )

    def cek_interface_baru(self, perangkat: Perangkat, iface: Interface) -> None:
        for lain in self._perangkat:
            if lain is perangkat:
                continue
            for milik_lain in lain.daftar_interface:
                if iface.ip is not None and iface.ip == milik_lain.ip:
                    raise TopologyError(
                        "Alamat IP sudah dipakai perangkat lain", ip=iface.ip, perangkat=lain.nama
                    )
                if iface.mac == milik_lain.mac:
                    raise TopologyError(
                        "Alamat MAC sudah dipakai perangkat lain", mac=iface.mac, perangkat=lain.nama
                    )

    def tambah_koneksi(self, koneksi: Koneksi) -> None:
        for lama in self._koneksi:
            pasangan = {id(lama.iface_a), id(lama.iface_b)}
            if {id(koneksi.iface_a), id(koneksi.iface_b)} == pasangan:
                raise TopologyError(
                    "Koneksi yang sama sudah ada",
                    a=koneksi.iface_a.nama,
                    b=koneksi.iface_b.nama,
                )
        self._koneksi.append(koneksi)

    def cari_perangkat_nama(self, nama: str) -> Optional[Perangkat]:
        for perangkat in self._perangkat:
            if perangkat.nama == nama:
                return perangkat
        return None

    def cari_perangkat_ip(self, ip: Optional[str]) -> Optional[Perangkat]:
        for perangkat in self._perangkat:
            for iface in perangkat.daftar_interface:
                if iface.ip is not None and iface.ip == ip:
                    return perangkat
        return None

    def tetangga(self, perangkat: Perangkat) -> list[Perangkat]:
        hasil: list[Perangkat] = []
        for koneksi in self._koneksi:
            for ujung in (koneksi.iface_a, koneksi.iface_b):
                if ujung.perangkat is perangkat:
                    lain = koneksi.ujung_lain(ujung).perangkat
                    if lain not in hasil:
                        hasil.append(lain)
        return hasil


_PABRIK: dict[str, type[Perangkat]] = {
    "pc": PC,
    "switch": Switch,
    "router": Router,
}
