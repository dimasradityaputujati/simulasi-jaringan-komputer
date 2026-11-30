"""Hierarki custom exception untuk Simulasi Jaringan Komputer."""

from __future__ import annotations

from typing import Any


class JaringanError(Exception):
    """Base class semua kesalahan domain jaringan.

    Setiap turunan menyimpan konteks kesalahan agar pesan dapat dibaca
    pengguna tanpa traceback.
    """

    def __init__(self, pesan: str, **konteks: Any) -> None:
        super().__init__(pesan)
        self.pesan = pesan
        self.konteks: dict[str, Any] = {k: v for k, v in konteks.items() if v is not None}

    def __str__(self) -> str:
        if not self.konteks:
            return self.pesan
        rincian = ", ".join(f"{k}={v}" for k, v in self.konteks.items())
        return f"{self.pesan} ({rincian})"


class InvalidAddressError(JaringanError):
    """Format IP atau MAC tidak valid, atau nilai alamat kosong."""


class DeviceOfflineError(JaringanError):
    """Perangkat sedang offline sehingga tidak boleh memproses paket."""


class PacketError(JaringanError):
    """Paket tidak valid atau ditolak pada jalur pengiriman."""


class TTLExpiredError(PacketError):
    """TTL paket habis di sebuah router."""


class RoutingError(JaringanError):
    """Tidak ada rute menuju tujuan atau tujuan tidak ditemukan."""


class PortError(JaringanError):
    """Nomor port switch tidak valid atau sudah dipakai."""


class TopologyError(JaringanError):
    """Struktur topologi tidak valid, misalnya duplikat atau koneksi diri sendiri."""
