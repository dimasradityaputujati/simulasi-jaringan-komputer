"""Hierarki custom exception untuk Simulasi Jaringan Komputer.

Semua kesalahan domain mewarisi :class:`JaringanError` sehingga lapisan TUI
cukup menangkap satu tipe. Setiap exception memiliki kode, pesan bawaan, dan
konteks tambahan berupa pasangan ``kunci=nilai`` agar pesan dapat dibaca
pengguna tanpa traceback.
"""

from __future__ import annotations

from typing import Any, Optional

__all__ = [
    "JaringanError",
    "InvalidAddressError",
    "DeviceOfflineError",
    "PacketError",
    "TTLExpiredError",
    "RoutingError",
    "PortError",
    "TopologyError",
]


class JaringanError(Exception):
    """Base class semua kesalahan domain jaringan.

    Parameters
    ----------
    pesan:
        Pesan utama untuk pengguna. Bila kosong/``None``, dipakai
        ``PESAN_BAWAAN`` milik class yang sedang diinstansiasi.
    **konteks:
        Nilai tambahan yang relevan (nama perangkat, IP, port, dan sebagainya).
        Nilai ``None`` dibuang agar pesan tidak dipenuhi placeholder kosong.
    """

    KODE = "JARINGAN"
    PESAN_BAWAAN = "Terjadi kesalahan pada simulasi jaringan"

    def __init__(self, pesan: Optional[str] = None, **konteks: Any) -> None:
        teks = str(pesan).strip() if pesan is not None else ""
        self.pesan = teks or self.PESAN_BAWAAN
        super().__init__(self.pesan)
        self.konteks: dict[str, Any] = {
            kunci: nilai for kunci, nilai in konteks.items() if nilai is not None
        }
        # Jejak hop paket dapat dilampirkan oleh service sebelum re-raise.
        self.jejak: list[str] = []

    def __str__(self) -> str:
        if not self.konteks:
            return self.pesan
        rincian = ", ".join(
            f"{kunci}={nilai}" for kunci, nilai in self.konteks.items()
        )
        return f"{self.pesan} ({rincian})"

    @property
    def kode(self) -> str:
        """Kode stabil per jenis kesalahan, berguna untuk log atau pemetaan UI."""
        return self.KODE

    def tambah_konteks(self, **konteks: Any) -> "JaringanError":
        """Lengkapi konteks tanpa membuat objek exception baru."""
        self.konteks.update(
            {kunci: nilai for kunci, nilai in konteks.items() if nilai is not None}
        )
        return self

    def to_dict(self) -> dict[str, Any]:
        """Representasi terstruktur untuk logging atau respons API."""
        return {
            "kode": self.kode,
            "tipe": type(self).__name__,
            "pesan": self.pesan,
            "konteks": dict(self.konteks),
            "jejak": list(self.jejak),
        }


class InvalidAddressError(JaringanError):
    """Format IP atau MAC tidak valid, atau nilai alamat kosong.

    Contoh::

        raise InvalidAddressError(
            "Format IP tidak valid (contoh 192.168.1.1)", ip="999.1.1.1"
        )
    """

    KODE = "ADDRESS_INVALID"
    PESAN_BAWAAN = "Alamat IP atau MAC tidak valid"

    def __init__(
        self,
        pesan: Optional[str] = None,
        *,
        ip: Optional[str] = None,
        mac: Optional[str] = None,
        oktet: Optional[str] = None,
        nilai: Any = None,
        **konteks: Any,
    ) -> None:
        super().__init__(pesan, ip=ip, mac=mac, oktet=oktet, nilai=nilai, **konteks)
        self.ip = ip
        self.mac = mac
        self.oktet = oktet
        self.nilai = nilai


class DeviceOfflineError(JaringanError):
    """Perangkat sedang offline sehingga tidak boleh memproses paket.

    Contoh::

        raise DeviceOfflineError("Router sedang offline", perangkat="R1")
    """

    KODE = "DEVICE_OFFLINE"
    PESAN_BAWAAN = "Perangkat sedang offline"

    def __init__(
        self,
        pesan: Optional[str] = None,
        *,
        perangkat: Optional[str] = None,
        peran: Optional[str] = None,
        **konteks: Any,
    ) -> None:
        super().__init__(pesan, perangkat=perangkat, peran=peran, **konteks)
        self.perangkat = perangkat
        self.peran = peran


class PacketError(JaringanError):
    """Paket tidak valid atau ditolak pada jalur pengiriman.

    Contoh::

        raise PacketError(
            "Payload paket tidak boleh kosong", sumber="10.0.0.1", tujuan="10.0.0.2"
        )
    """

    KODE = "PACKET_INVALID"
    PESAN_BAWAAN = "Paket tidak valid"

    def __init__(
        self,
        pesan: Optional[str] = None,
        *,
        sumber: Optional[str] = None,
        tujuan: Optional[str] = None,
        perangkat: Optional[str] = None,
        ttl: Optional[int] = None,
        **konteks: Any,
    ) -> None:
        super().__init__(
            pesan,
            sumber=sumber,
            tujuan=tujuan,
            perangkat=perangkat,
            ttl=ttl,
            **konteks,
        )
        self.sumber = sumber
        self.tujuan = tujuan
        self.perangkat = perangkat
        self.ttl = ttl


class TTLExpiredError(PacketError):
    """TTL paket habis di sebuah router.

    Contoh::

        raise TTLExpiredError(
            "TTL habis, paket dibuang di router", perangkat="R1", ttl=1
        )
    """

    KODE = "TTL_EXPIRED"
    PESAN_BAWAAN = "TTL paket habis di router"

    def __init__(
        self,
        pesan: Optional[str] = None,
        *,
        perangkat: Optional[str] = None,
        ttl: Optional[int] = None,
        **konteks: Any,
    ) -> None:
        super().__init__(
            pesan, perangkat=perangkat, ttl=ttl, **konteks
        )
        # Atribut khusus TTL agar pemanggil tidak perlu membuka ``konteks``.
        self.ttl = ttl


class RoutingError(JaringanError):
    """Tidak ada rute menuju tujuan atau tujuan tidak ditemukan.

    Contoh::

        raise RoutingError(
            "Tidak ada rute menuju tujuan", perangkat="R1", tujuan="172.16.0.9"
        )
    """

    KODE = "ROUTING_FAILED"
    PESAN_BAWAAN = "Tidak ada rute menuju tujuan"

    def __init__(
        self,
        pesan: Optional[str] = None,
        *,
        perangkat: Optional[str] = None,
        tujuan: Optional[str] = None,
        ip: Optional[str] = None,
        next_hop: Optional[str] = None,
        switch: Optional[str] = None,
        port: Optional[int] = None,
        **konteks: Any,
    ) -> None:
        super().__init__(
            pesan,
            perangkat=perangkat,
            tujuan=tujuan,
            ip=ip,
            next_hop=next_hop,
            switch=switch,
            port=port,
            **konteks,
        )
        self.perangkat = perangkat
        self.tujuan = tujuan
        self.ip = ip
        self.next_hop = next_hop
        self.switch = switch
        self.port = port


class PortError(JaringanError):
    """Nomor port switch tidak valid atau sudah dipakai.

    Contoh::

        raise PortError("Nomor port harus 1-24", perangkat="SW1", port=25)
    """

    KODE = "PORT_INVALID"
    PESAN_BAWAAN = "Nomor port switch tidak valid"

    def __init__(
        self,
        pesan: Optional[str] = None,
        *,
        perangkat: Optional[str] = None,
        interface: Optional[str] = None,
        port: Optional[int] = None,
        minimum: Optional[int] = None,
        maksimum: Optional[int] = None,
        **konteks: Any,
    ) -> None:
        super().__init__(
            pesan,
            perangkat=perangkat,
            interface=interface,
            port=port,
            minimum=minimum,
            maksimum=maksimum,
            **konteks,
        )
        self.perangkat = perangkat
        self.interface = interface
        self.port = port
        self.minimum = minimum
        self.maksimum = maksimum


class TopologyError(JaringanError):
    """Struktur topologi tidak valid, misalnya duplikat atau koneksi diri sendiri.

    Contoh::

        raise TopologyError("Alamat IP sudah dipakai perangkat lain", ip="10.0.0.5")
    """

    KODE = "TOPOLOGY_INVALID"
    PESAN_BAWAAN = "Struktur topologi tidak valid"

    def __init__(
        self,
        pesan: Optional[str] = None,
        *,
        perangkat: Optional[str] = None,
        interface: Optional[str] = None,
        ip: Optional[str] = None,
        mac: Optional[str] = None,
        koneksi: Optional[int] = None,
        rute: Optional[int] = None,
        **konteks: Any,
    ) -> None:
        super().__init__(
            pesan,
            perangkat=perangkat,
            interface=interface,
            ip=ip,
            mac=mac,
            koneksi=koneksi,
            rute=rute,
            **konteks,
        )
        self.perangkat = perangkat
        self.interface = interface
        self.ip = ip
        self.mac = mac
        self.koneksi = koneksi
        self.rute = rute
