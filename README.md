# Simulasi Jaringan Komputer (TUI + SQLite)

Aplikasi terminal berbahasa Python untuk menyimulasikan topologi jaringan kecil:
router, switch, dan PC dihubungkan lalu saling mengirim paket. Seluruh data
perangkat, interface, koneksi, rute, dan riwayat paket disimpan di SQLite.
Antarmuka TUI memakai library `rich` dengan tema Dracula sederhana; bagian
lain aplikasi memakai standard library.

## Studi kasus

Sebuah laboratorium memiliki satu router (R1), satu switch (SW1), dan beberapa PC.
Administrator ingin menguji jalur paket sebelum konfigurasi diterapkan ke perangkat
asli: apakah TTL berkurang di router, apakah switch meneruskan ke port yang benar,
dan apakah PC tujuan menerima paket. Aplikasi menampilkan jejak hop setiap
pengiriman sehingga kesalahan rute terlihat tanpa perangkat fisik.

## Menjalankan

Prasyarat: Python 3.11 atau lebih baru dan library `rich`.

```bash
pip install rich
cd src
python main.py
```

Jika `rich` belum terpasang, program berhenti dengan pesan untuk menjalankan
`pip install rich`.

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

- TUI `rich` layar penuh dengan header tab, panel ringkasan, menu per kategori,
  tabel, panel hasil, dan tema Dracula.
- Perintah `kembali` atau `Ctrl+C` pada isian mana pun untuk membatalkan aksi
  dan kembali ke menu.
- Validasi tambahan di TUI sebelum input dikirim ke service: MAC ganda, port
  yang sudah tersambung, interface yang masih dipakai rute, dan sinkronisasi
  data koneksi dengan basis data.
- CRUD perangkat (tambah, daftar, cari, ubah IP, ubah status, hapus).
- CRUD interface per perangkat, termasuk validasi port switch `port1`–`port24`.
- Menghubungkan dan memutus koneksi antar interface dengan bandwidth.
- Menambah, menampilkan, dan menghapus rute statis.
- Mengirim paket dengan jejak hop, lalu mencatat hasilnya ke `log_paket`.
- Riwayat N pengiriman terakhir.

Contoh isi panel jejak pengiriman (data contoh):

```text
Jejak paket
10.0.0.1 → 10.0.0.5   payload GET /index.html

#  Perangkat  Keterangan
1  R1         TTL 64 → 63, rute via SW1 (eth0)
2  SW1        MAC AA:BB:CC:00:00:05 belum dikenal, flood
3  PC-A       paket diterima

10.0.0.1 ─▶ R1 ─▶ SW1 ─▶ PC-A                 ✓ TERKIRIM
```

Pengiriman ke alamat yang tidak ada menampilkan pesan kesalahan yang terbaca,
bukan traceback:

```text
✗ Kesalahan: Tujuan tidak ditemukan di topologi (ip=172.16.9.9)
```

## Penanganan kesalahan

Semua kesalahan domain mewarisi `JaringanError`: `InvalidAddressError`,
`DeviceOfflineError`, `PacketError` (dengan turunan `TTLExpiredError`),
`RoutingError`, `PortError`, dan `TopologyError`. Setiap exception memiliki
`KODE` stabil, `PESAN_BAWAAN`, konteks nilai yang salah, atribut khusus sesuai
jenisnya, `tambah_konteks()`, `to_dict()`, dan atribut `jejak` untuk menyimpan
jejak hop paket. Konversi `int()` yang gagal pada nomor port dibungkus menjadi
`PortError` dengan `raise ... from ...`, dan jalur pengiriman paket memakai
re-raise agar jejak hop tetap dapat ditampilkan.

TUI juga memakai dua exception alur di `main.py`: `Kembali` untuk membatalkan
isian dan `InputDitolak` untuk menolak input sebelum diproses service. Keduanya
ditangani bersama `JaringanError` sehingga kesalahan tampil sebagai pesan yang
terbaca tanpa traceback.

## Struktur berkas

```text
src/
├── exceptions.py    hierarki custom exception
├── models.py        entitas domain, ABC, subclass
├── database.py      koneksi SQLite, skema, transaksi
├── repository.py    CRUD, satu-satunya tempat SQL
├── service.py       logika bisnis
├── tampilan.py      komponen tampilan Rich tema Dracula
└── main.py          menu TUI Rich dan penanganan input/exception
tests/
└── test_validasi.py unit test validasi dan exception
```

## Kontributor

| Kontributor | Branch | Berkas | Kontribusi utama |
|---|---|---|---|
| dimasradityaputujati | `main` | `models.py`, `database.py`, `repository.py`, `service.py`, `main.py` awal, `tests/`, `README.md`, `Implementasi.md` | kerangka awal dan logika aplikasi |
| PetengSz | `feat/model` | `src/exceptions.py` | melengkapi hierarki custom exception (`KODE`, `PESAN_BAWAAN`, konteks, `jejak`, `tambah_konteks()`, `to_dict()`) |
| balaqiang | `bala/tui-rich` | `src/main.py`, `src/tampilan.py` | TUI Rich tema Dracula, menu layar penuh, perintah kembali, validasi input TUI |

Branch `feat/model` dan `bala/tui-rich` digabung ke `main` melalui pull request
dengan pesan commit bentuk Conventional Commits.
