"""Lapisan koneksi SQLite: skema, transaksi, commit/rollback."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SKEMA = """
CREATE TABLE IF NOT EXISTS perangkat (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    nama      TEXT NOT NULL UNIQUE,
    tipe      TEXT NOT NULL CHECK (tipe IN ('PC','Switch','Router')),
    online    INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS interface (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    perangkat_id INTEGER NOT NULL REFERENCES perangkat(id) ON DELETE CASCADE,
    nama         TEXT NOT NULL,
    mac          TEXT NOT NULL,
    ip           TEXT,
    prefix       INTEGER NOT NULL DEFAULT 24,
    aktif        INTEGER NOT NULL DEFAULT 1,
    UNIQUE (perangkat_id, nama),
    UNIQUE (mac)
);

CREATE TABLE IF NOT EXISTS koneksi (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    iface_a  INTEGER NOT NULL REFERENCES interface(id) ON DELETE CASCADE,
    iface_b  INTEGER NOT NULL REFERENCES interface(id) ON DELETE CASCADE,
    bandwidth INTEGER NOT NULL CHECK (bandwidth > 0),
    UNIQUE (iface_a, iface_b)
);

CREATE TABLE IF NOT EXISTS rute (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    perangkat_id INTEGER NOT NULL REFERENCES perangkat(id) ON DELETE CASCADE,
    network      TEXT NOT NULL,
    prefix       INTEGER NOT NULL,
    next_hop     TEXT NOT NULL,
    iface        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS log_paket (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    waktu   TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    sumber  TEXT NOT NULL,
    tujuan  TEXT NOT NULL,
    status  TEXT NOT NULL,
    keterangan TEXT
);
"""


class Database:
    """Pemilik tunggal koneksi SQLite dan aturan transaksi."""

    def __init__(self, path: str | Path = "jaringan.db") -> None:
        self.path = str(path)

    def koneksi(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @contextmanager
    def transaksi(self) -> Iterator[sqlite3.Connection]:
        """Transaksi tulis: commit bila sukses, rollback bila gagal."""
        conn = self.koneksi()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @contextmanager
    def baca(self) -> Iterator[sqlite3.Connection]:
        conn = self.koneksi()
        try:
            yield conn
        finally:
            conn.close()

    def inisialisasi(self) -> None:
        with self.transaksi() as conn:
            conn.executescript(SKEMA)
