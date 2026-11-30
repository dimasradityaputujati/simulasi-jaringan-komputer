# Brief Implementasi: Simulasi Jaringan Komputer (TUI + SQLite)

Dokumen ini adalah spesifikasi kerja. Bacalah seluruhnya sebelum menulis kode.

## 1. Tujuan

Bangun aplikasi **TUI (Text-based User Interface)** berbahasa Python yang mensimulasikan
topologi jaringan komputer: router, switch, dan PC dapat dihubungkan lalu saling mengirim
paket. Seluruh data perangkat disimpan di **SQLite**. Program berjalan penuh di terminal,
tanpa dependensi di luar standard library.

## 2. Batasan teknis (wajib)

- Python 3.11 atau lebih baru, standard library saja (`abc`, `sqlite3`, `re`, `typing`).
- Tidak memakai `rich`, `colorama`, `textual`, `flask`, atau paket eksternal lain.
- Satu entry point: `python main.py` dari dalam folder `src/`.
- Semua query SQL memakai parameter (`?`), tidak boleh ada string formatting ke dalam SQL.
- Tidak boleh memakai `sqlite3` di luar layer repository.
- Tidak boleh memakai `if tipe == "router"` di TUI untuk menentukan perilaku perangkat;
  perilaku wajib lewat polimorfisme method.

## 3. Pilar OOP yang harus terlihat (bobot 35)

| Pilar | Bukti konkret yang dicari |
|---|---|
| Abstraksi | `class Perangkat(ABC)` dengan minimal dua `@abstractmethod`: `proses_paket()` dan `info()`. `Perangkat` tidak boleh bisa diinstansiasi. |
| Encapsulation | Atribut privat/protected (`_nama`, `__ip`) dan minimal tiga `@property` dengan setter yang memvalidasi, serta satu getter read-only. |
| Inheritance | `Router`, `Switch`, `PC` mewarisi `Perangkat` dan memanggil `super().__init__()`. |
| Polimorfisme | Ketiga subclass mengoverride `proses_paket()` dengan perilaku berbeda, dipanggil lewat variabel bertipe `Perangkat`. |
| Tambahan | `@staticmethod` untuk validasi IP/MAC, `@classmethod` sebagai factory, `__str__`, `__eq__`. |

Perilaku `proses_paket()` yang diharapkan:

- `PC`: buang paket jika `destination_ip` bukan IP dirinya; terima dan catat payload jika cocok.
- `Switch`: tidak mengubah TTL; diteruskan ke port tempat MAC tujuan terdaftar; jika belum
  dikenal, flood ke semua port kecuali port masuk.
- `Router`: kurangi TTL; jika TTL habis lempar `TTLExpiredError`; cari rute terpanjang
  (longest prefix match) ke `next_hop`, jika tidak ada lempar `RoutingError`.

Semua perangkat menolak memproses paket saat status offline dengan `DeviceOfflineError`.

## 4. Model data

Class minimum (nama boleh disesuaikan, tanggung jawab tidak):

| Class | Tanggung jawab | Hubungan |
|---|---|---|
| `Perangkat` (ABC) | identitas perangkat, daftar interface, kontrak `proses_paket`/`info` | induk dari tiga class di bawah |
| `Router` | tabel routing, cari next hop | turunan `Perangkat` |
| `Switch` | tabel MAC per port, flood/forward | turunan `Perangkat` |
| `PC` | gateway, penerimaan paket | turunan `Perangkat` |
| `Interface` | nama, MAC, IP opsional, prefix, status, tetangga | komposisi di `Perangkat` (has-a, bukan warisan) |
| `Koneksi` | dua ujung `Interface` + bandwidth | komposisi di `Topologi` |
| `Paket` | sumber, tujuan, payload, TTL | dipakai service |
| `Topologi` | kumpulan perangkat dan koneksi, validasi duplikat IP/MAC | agregasi `Perangkat` |

Aturan validasi yang wajib melempar custom exception:

1. Format IP tidak valid (`a.b.c.d`, setiap oktet 0-255).
2. Format MAC tidak valid (`AA:BB:CC:DD:EE:FF`, huruf besar).
3. Hostname kosong.
4. IP atau MAC sudah dipakai perangkat lain dalam satu topologi.
5. Port switch di luar rentang atau sudah terpakai.
6. Perangkat dihubungkan ke dirinya sendiri.
7. Bandwidth <= 0.
8. TTL di luar 0-255.
9. Payload kosong.
10. Perangkat tujuan tidak ditemukan / offline.
11. Tidak ada rute ke tujuan.
12. TTL habis di router.

## 5. Struktur file

```
src/
├── exceptions.py    # hierarki custom exception
├── models.py        # entitas domain + ABC + subclass
├── database.py      # koneksi SQLite, create table, commit/rollback
├── repository.py    # CRUD, hanya di sini boleh ada SQL
├── service.py       # logika bisnis, memanggil repository
└── main.py          # menu TUI, tidak menyentuh SQL
```

`main.py` hanya boleh berisi: pembacaan input, pemanggilan service, penanganan exception,
dan pencetakan hasil.

## 6. Skema database

```sql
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
```

`PRAGMA foreign_keys = ON` wajib diaktifkan setiap kali koneksi dibuka.

## 7. Operasi CRUD yang wajib tersedia

- **Perangkat**: tambah, tampilkan semua, cari berdasarkan nama, ubah IP, hapus.
- **Interface**: tambah ke perangkat, tampilkan per perangkat, ubah IP/status, hapus.
- **Koneksi**: hubungkan dua interface, putuskan, tampilkan daftar.
- **Rute**: tambah, tampilkan, hapus.
- **Log**: catat setiap pengiriman paket, tampilkan N log terakhir.

Setiap operasi tulis dibungkus transaksi: `commit()` jika sukses, `rollback()` di blok
`except`, dan koneksi ditutup di `finally`.

## 8. Bentuk TUI

```
=== SIMULASI JARINGAN KOMPUTER ===
1. Perangkat  (tambah / daftar / ubah / hapus)
2. Interface  (tambah / daftar)
3. Koneksi    (hubungkan / putuskan / daftar)
4. Routing    (tambah rute / daftar rute)
5. Kirim paket
6. Riwayat pengiriman
0. Keluar
```

Ketentuan:

- Perulangan `while True`, opsi `0` keluar dengan pesan penutup.
- Setiap input divalidasi; input salah tidak boleh membuat program berhenti.
- Setelah setiap aksi, tekan Enter untuk kembali ke menu (`input()` sebagai penahan).
- Hasil pengiriman paket dicetak sebagai jejak hop, contoh:

```
Kirim 10.0.0.5 -> 192.168.10.10  (GET /index.html)
  R1   : TTL 64 -> 63, rute via SW1
  SW1  : MAC CC:CC:CC:00:00:10 ada di port 1
  PC-WEB: paket diterima
Status: TERKIRIM
```

## 9. Exception handling

- Satu base class `JaringanError(Exception)`.
- Minimal enam turunan: `InvalidAddressError`, `DeviceOfflineError`, `PacketError`
  (beserta `TTLExpiredError`), `RoutingError`, `PortError`, `TopologyError`.
- Setiap turunan menyimpan konteks (nilai yang salah, perangkat terkait) dan membentuk
  pesan yang bisa dibaca pengguna.
- Wajib ada contoh `raise ... from ...` (mengubah `ValueError` dari `int()` menjadi
  `PortError`) dan satu re-raise di jalur paket kritis.
- Menu utama menangkap `JaringanError` (bukan `except Exception` kosong) dan mencetak pesan.

## 10. Kriteria selesai

Program dinilai selesai jika semua poin ini terbukti:

1. `python main.py` berjalan tanpa error dari folder `src/`.
2. Menu `0` mengakhiri program dengan exit code 0.
3. Data yang ditambahkan tetap ada setelah program ditutup dan dibuka ulang.
4. Menambah perangkat dengan IP tidak valid menampilkan pesan kesalahan, bukan traceback.
5. Mengirim paket ke IP yang tidak ada menampilkan pesan `RoutingError`, bukan crash.
6. `grep -r "SELECT\|INSERT\|UPDATE\|DELETE" src/ | grep -v repository.py` tidak
   menemukan hasil.
7. `python -c "from abc import ABC; import models; models.Perangkat('X','1.1.1.1','AA:BB:CC:DD:EE:FF')"`
   gagal dengan `TypeError` karena class abstrak.
8. Ada minimal satu file unit test yang menguji validasi dan setiap custom exception.

## 11. README yang harus menyertai

File `README.md` di akar repository memuat: deskripsi aplikasi dan studi kasus, daftar
class beserta tanggung jawab dan hubungannya, struktur database, daftar fitur dengan
tangkapan layar, pembagian tugas tiap anggota, serta cara instalasi dan cara menjalankan.

## 12. Alur kerja Git

- Satu branch per anggota (`feat/model`, `feat/repository`, `feat/tui`, `feat/docs`).
- Setiap anggota minimal tiga commit bermakna pada branch-nya.
- Penggabungan lewat pull request, bukan commit langsung ke `main`.
- Pesan commit memakai bentuk Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`).

## 13. Yang tidak boleh dilakukan

- Menaruh seluruh kode dalam satu file `main.py`.
- Menyimpan data perangkat di list/variabel global sebagai sumber kebenaran.
- Menangani semua kesalahan dengan `except: pass` atau `except Exception: pass`.
- Memakai `import *`.
- Menulis nilai langsung ke dalam string SQL.
- Membuat animasi atau antarmuka grafis; ini aplikasi teks.
