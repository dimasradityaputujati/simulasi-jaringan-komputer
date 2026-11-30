# Simulasi Jaringan Komputer (TUI + SQLite)

Aplikasi terminal berbahasa Python untuk menyimulasikan topologi jaringan kecil:
router, switch, dan PC dihubungkan lalu saling mengirim paket. Seluruh data
perangkat, interface, koneksi, rute, dan riwayat paket disimpan di SQLite.
Aplikasi berjalan tanpa dependensi di luar standard library.

## Studi kasus

Sebuah laboratorium memiliki satu router (R1), satu switch (SW1), dan beberapa PC.
Administrator ingin menguji jalur paket sebelum konfigurasi diterapkan ke perangkat
asli: apakah TTL berkurang di router, apakah switch meneruskan ke port yang benar,
dan apakah PC tujuan menerima paket. Aplikasi menampilkan jejak hop setiap
pengiriman sehingga kesalahan rute terlihat tanpa perangkat fisik.

## Menjalankan

Prasyarat: Python 3.11 atau lebih baru.

```bash
cd src
python main.py
```

Basis data `jaringan.db` dibuat otomatis di folder kerja saat pertama dijalankan.
Data tetap ada setelah program ditutup.

Menjalankan unit test dari akar repository:

```bash
python -m unittest discover -s tests -v
```

## Daftar class

| Class | Tanggung jawab | Hubungan |
|---|---|---|
| `Perangkat` (ABC) | identitas perangkat, daftar interface, kontrak `proses_paket()` dan `info()` | induk `PC`, `Switch`, `Router` |
| `Router` | tabel routing, longest prefix match, penurunan TTL | turunan `Perangkat` |
| `Switch` | tabel MAC per port, forward atau flood tanpa mengubah TTL | turunan `Perangkat` |
| `PC` | penerimaan paket yang dialamatkan kepadanya | turunan `Perangkat` |
| `Interface` | nama, MAC, IP opsional, prefix, status, daftar tetangga | komposisi di `Perangkat` |
| `Koneksi` | dua ujung `Interface` dan bandwidth | komposisi di `Topologi` |
| `Paket` | sumber, tujuan, payload, TTL, jejak hop | dipakai service |
| `Topologi` | agregasi perangkat dan koneksi, validasi duplikat IP/MAC | agregasi `Perangkat` |

Pilar OOP yang dipakai:

- **Abstraksi** — `Perangkat(ABC)` dengan `@abstractmethod proses_paket()` dan `info()`;
  instansiasi langsung gagal dengan `TypeError`.
- **Enkapsulasi** — atribut `_nama`, `__ip`, `__mac`; property `nama`, `ip`, `mac`,
  `online` dengan setter yang memvalidasi; `mac` hanya punya getter.
- **Inheritance** — ketiga subclass memanggil `super().__init__()`.
- **Polimorfisme** — `proses_paket()` dijalankan lewat variabel `Perangkat`, termasuk di
  `Topologi` dan `JaringanService`.
- **Tambahan** — `@staticmethod validasi_ip()`/`validasi_mac()`, `@classmethod
  dari_tipe()` sebagai factory, `__str__`, `__eq__`.

## Struktur database

| Tabel | Isi |
|---|---|
| `perangkat` | id, nama unik, tipe (PC/Switch/Router), status online |
| `interface` | id, perangkat_id, nama, MAC unik, IP, prefix, status aktif |
| `koneksi` | id, iface_a, iface_b, bandwidth > 0 |
| `rute` | id, perangkat_id, network, prefix, next_hop, interface keluar |
| `log_paket` | id, waktu, sumber, tujuan, status, keterangan |

`PRAGMA foreign_keys = ON` diaktifkan pada setiap koneksi. Semua perintah SQL hanya
ada di `src/repository.py`; setiap operasi tulis memakai transaksi dengan
`commit()` saat sukses dan `rollback()` saat gagal, lalu koneksi ditutup di `finally`.

## Fitur

- CRUD perangkat (tambah, daftar, cari, ubah IP, ubah status, hapus).
- CRUD interface per perangkat, termasuk validasi port switch `port1`–`port24`.
- Menghubungkan dan memutus koneksi antar interface dengan bandwidth.
- Menambah, menampilkan, dan menghapus rute statis.
- Mengirim paket dengan jejak hop, lalu mencatat hasilnya ke `log_paket`.
- Riwayat N pengiriman terakhir.

Contoh keluaran pengiriman (data contoh):

```text
=== SIMULASI JARINGAN KOMPUTER ===
5. Kirim paket
Pilihan: IP sumber: IP tujuan: Payload: Kirim 10.0.0.1 -> 10.0.0.5  (GET /index.html)
  R1    : TTL 64 -> 63, rute via SW1 (eth0)
  SW1   : MAC AA:BB:CC:00:00:05 belum dikenal, flood
  PC-A  : paket diterima
Status: TERKIRIM
```

Pengiriman ke alamat yang tidak ada menampilkan pesan kesalahan yang terbaca,
bukan traceback:

```text
Kesalahan: Tujuan tidak ditemukan di topologi (ip=172.16.9.9)
```

## Penanganan kesalahan

Semua kesalahan domain mewarisi `JaringanError`: `InvalidAddressError`,
`DeviceOfflineError`, `PacketError` (dengan turunan `TTLExpiredError`),
`RoutingError`, `PortError`, dan `TopologyError`. Setiap kesalahan membawa konteks
nilai yang salah. Konversi `int()` yang gagal pada nomor port dibungkus menjadi
`PortError` dengan `raise ... from ...`, dan jalur pengiriman paket memakai re-raise
agar jejak hop tetap dapat ditampilkan.

## Struktur berkas

```text
src/
├── exceptions.py    hierarki custom exception
├── models.py        entitas domain, ABC, subclass
├── database.py      koneksi SQLite, skema, transaksi
├── repository.py    CRUD, satu-satunya tempat SQL
├── service.py       logika bisnis
└── main.py          menu TUI
tests/
└── test_validasi.py unit test validasi dan exception
```

## Pembagian tugas

| Anggota | Branch | Berkas | Commit inti |
|---|---|---|---|
| Anggota 1 | `feat/model` | `exceptions.py`, `models.py` | hierarki exception, ABC dan subclass, validasi IP/MAC |
| Anggota 2 | `feat/repository` | `database.py`, `repository.py` | skema SQLite, transaksi, CRUD |
| Anggota 3 | `feat/tui` | `service.py`, `main.py` | alur kirim paket, menu terminal |
| Anggota 4 | `feat/docs` | `README.md`, `tests/` | dokumentasi dan unit test |

Branch digabung melalui pull request, bukan commit langsung ke `main`, dengan pesan
commit bentuk Conventional Commits.
