"""Repository: satu-satunya lapisan yang boleh memuat perintah SQL.

Setiap query memakai parameter (?) dan setiap operasi tulis dijalankan
di dalam transaksi milik pemanggil (service).
"""

from __future__ import annotations

import sqlite3
from typing import Optional

from database import Database


class PerangkatRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def tambah(self, conn: sqlite3.Connection, nama: str, tipe: str, online: bool = True) -> int:
        kursor = conn.execute(
            "INSERT INTO perangkat (nama, tipe, online) VALUES (?, ?, ?)",
            (nama, tipe, 1 if online else 0),
        )
        return int(kursor.lastrowid)

    def semua(self, conn: sqlite3.Connection) -> list[sqlite3.Row]:
        return list(conn.execute("SELECT * FROM perangkat ORDER BY nama"))

    def cari_nama(self, conn: sqlite3.Connection, nama: str) -> Optional[sqlite3.Row]:
        return conn.execute(
            "SELECT * FROM perangkat WHERE nama = ?", (nama,)
        ).fetchone()

    def cari_id(self, conn: sqlite3.Connection, perangkat_id: int) -> Optional[sqlite3.Row]:
        return conn.execute(
            "SELECT * FROM perangkat WHERE id = ?", (perangkat_id,)
        ).fetchone()

    def ubah_status(self, conn: sqlite3.Connection, nama: str, online: bool) -> int:
        kursor = conn.execute(
            "UPDATE perangkat SET online = ? WHERE nama = ?",
            (1 if online else 0, nama),
        )
        return kursor.rowcount

    def hapus(self, conn: sqlite3.Connection, nama: str) -> int:
        kursor = conn.execute("DELETE FROM perangkat WHERE nama = ?", (nama,))
        return kursor.rowcount


class InterfaceRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def tambah(
        self,
        conn: sqlite3.Connection,
        perangkat_id: int,
        nama: str,
        mac: str,
        ip: Optional[str],
        prefix: int,
    ) -> int:
        kursor = conn.execute(
            "INSERT INTO interface (perangkat_id, nama, mac, ip, prefix) "
            "VALUES (?, ?, ?, ?, ?)",
            (perangkat_id, nama, mac, ip, prefix),
        )
        return int(kursor.lastrowid)

    def semua(self, conn: sqlite3.Connection) -> list[sqlite3.Row]:
        return list(
            conn.execute("SELECT * FROM interface ORDER BY perangkat_id, nama")
        )

    def per_perangkat(self, conn: sqlite3.Connection, perangkat_id: int) -> list[sqlite3.Row]:
        return list(
            conn.execute(
                "SELECT * FROM interface WHERE perangkat_id = ? ORDER BY id",
                (perangkat_id,),
            )
        )

    def cari(self, conn: sqlite3.Connection, perangkat_id: int, nama: str) -> Optional[sqlite3.Row]:
        return conn.execute(
            "SELECT * FROM interface WHERE perangkat_id = ? AND nama = ?",
            (perangkat_id, nama),
        ).fetchone()

    def cari_id(self, conn: sqlite3.Connection, iface_id: int) -> Optional[sqlite3.Row]:
        return conn.execute(
            "SELECT * FROM interface WHERE id = ?", (iface_id,)
        ).fetchone()

    def ubah(self, conn: sqlite3.Connection, iface_id: int, ip: Optional[str], prefix: int, aktif: bool) -> int:
        kursor = conn.execute(
            "UPDATE interface SET ip = ?, prefix = ?, aktif = ? WHERE id = ?",
            (ip, prefix, 1 if aktif else 0, iface_id),
        )
        return kursor.rowcount

    def ubah_mac(self, conn: sqlite3.Connection, iface_id: int, mac: str) -> int:
        kursor = conn.execute(
            "UPDATE interface SET mac = ? WHERE id = ?", (mac, iface_id)
        )
        return kursor.rowcount

    def hapus(self, conn: sqlite3.Connection, iface_id: int) -> int:
        kursor = conn.execute("DELETE FROM interface WHERE id = ?", (iface_id,))
        return kursor.rowcount


class KoneksiRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def tambah(self, conn: sqlite3.Connection, iface_a: int, iface_b: int, bandwidth: int) -> int:
        kursor = conn.execute(
            "INSERT INTO koneksi (iface_a, iface_b, bandwidth) VALUES (?, ?, ?)",
            (iface_a, iface_b, bandwidth),
        )
        return int(kursor.lastrowid)

    def semua(self, conn: sqlite3.Connection) -> list[sqlite3.Row]:
        return list(conn.execute("SELECT * FROM koneksi ORDER BY id"))

    def cari_id(self, conn: sqlite3.Connection, koneksi_id: int) -> Optional[sqlite3.Row]:
        return conn.execute(
            "SELECT * FROM koneksi WHERE id = ?", (koneksi_id,)
        ).fetchone()

    def cari_pasangan(self, conn: sqlite3.Connection, iface_a: int, iface_b: int) -> Optional[sqlite3.Row]:
        return conn.execute(
            "SELECT * FROM koneksi "
            "WHERE (iface_a = ? AND iface_b = ?) OR (iface_a = ? AND iface_b = ?)",
            (iface_a, iface_b, iface_b, iface_a),
        ).fetchone()

    def hapus(self, conn: sqlite3.Connection, koneksi_id: int) -> int:
        kursor = conn.execute("DELETE FROM koneksi WHERE id = ?", (koneksi_id,))
        return kursor.rowcount


class RuteRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def tambah(
        self,
        conn: sqlite3.Connection,
        perangkat_id: int,
        network: str,
        prefix: int,
        next_hop: str,
        iface: str,
    ) -> int:
        kursor = conn.execute(
            "INSERT INTO rute (perangkat_id, network, prefix, next_hop, iface) "
            "VALUES (?, ?, ?, ?, ?)",
            (perangkat_id, network, prefix, next_hop, iface),
        )
        return int(kursor.lastrowid)

    def semua(self, conn: sqlite3.Connection) -> list[sqlite3.Row]:
        return list(conn.execute("SELECT * FROM rute ORDER BY perangkat_id, prefix DESC"))

    def per_perangkat(self, conn: sqlite3.Connection, perangkat_id: int) -> list[sqlite3.Row]:
        return list(
            conn.execute(
                "SELECT * FROM rute WHERE perangkat_id = ? ORDER BY prefix DESC",
                (perangkat_id,),
            )
        )

    def cari_id(self, conn: sqlite3.Connection, rute_id: int) -> Optional[sqlite3.Row]:
        return conn.execute("SELECT * FROM rute WHERE id = ?", (rute_id,)).fetchone()

    def hapus(self, conn: sqlite3.Connection, rute_id: int) -> int:
        kursor = conn.execute("DELETE FROM rute WHERE id = ?", (rute_id,))
        return kursor.rowcount


class LogRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def catat(
        self,
        conn: sqlite3.Connection,
        sumber: str,
        tujuan: str,
        status: str,
        keterangan: str,
    ) -> int:
        kursor = conn.execute(
            "INSERT INTO log_paket (sumber, tujuan, status, keterangan) VALUES (?, ?, ?, ?)",
            (sumber, tujuan, status, keterangan),
        )
        return int(kursor.lastrowid)

    def terakhir(self, conn: sqlite3.Connection, jumlah: int = 10) -> list[sqlite3.Row]:
        return list(
            conn.execute(
                "SELECT * FROM log_paket ORDER BY id DESC LIMIT ?", (jumlah,)
            )
        )
