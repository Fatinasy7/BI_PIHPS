# Jadwal Check-in dan Checklist Bug

## Jadwal Check-in Tim

Jadwal default tim adalah tiga kali seminggu, pukul **20.00–20.30 WIB**.
Tim dapat mengubah jam, tetapi hari dan frekuensi berikut menjadi batas minimum.

| Jadwal | Agenda | Bukti |
|---|---|---|
| Senin, 20.00 WIB | Tinjau todo, blocker, pembagian kerja, dan perubahan kontrak data | Catatan progress |
| Rabu, 20.00 WIB | Demo progres fitur oleh PIC dan konfirmasi bukti yang selesai | Screenshot atau rekaman |
| Jumat, 20.00 WIB | Integrasi lintas komponen, bug, UAT, dan prioritas minggu berikutnya | Issue/checklist dan bukti perbaikan |

## Lokasi dan Format

- Rapat: WhatsApp voice/group atau Google Meet sesuai kesepakatan tim.
- Dokumentasi: catat keputusan pada tabel laporan progress di dokumen ini.
- Git: gunakan branch/commit terpisah untuk perubahan lintas fitur.
- Satu PIC bertanggung jawab menutup setiap item yang masuk ke checklist.

## Rencana PIC

| Peran | Tanggung Jawab |
|---|---|
| Caryksha | Kebutuhan bisnis, event musiman, UAT, laporan bisnis |
| Fatin | ETL, kualitas data, loader, GeoJSON, export |
| Fito | PostgreSQL, OLAP, API, K-Means, forecasting opsional |

## Mekanisme Bug dan UAT

1. Temuan UAT dicatat pada tabel bug dengan skenario reproduksi.
2. Bug diberi PIC sesuai tabel peran.
3. Bug Tinggi harus memiliki status `Closed` sebelum live demo.
4. Bug yang masih `Open` atau `Fixed` dibahas pada check-in berikutnya.
5. Setelah diperbaiki, PIC melampirkan screenshot before/after dan mengubah status menjadi `Closed`.
6. Caryksha memvalidasi hasil perbaikan dan memperbarui status UAT.

## Template Laporan Progress

| Tanggal | Anggota | Pekerjaan Selesai | Sedang Dikerjakan | Blocker | Bukti/Link |
|---|---|---|---|---|---|
|  |  |  |  |  |  |

## Template Catatan Bug

| Bug ID | Tanggal | Skenario | Expected | Actual | Severity | PIC | Status | Bukti |
|---|---|---|---|---|---|---|---|---|
| BUG-001 |  |  |  |  | Tinggi/Sedang/Rendah |  | Open/Fixed/Closed |  |

## Definisi Prioritas

- **Tinggi:** sistem/error, data salah, atau fitur demo utama tidak berfungsi.
- **Sedang:** fitur berfungsi tetapi alur atau tampilan tidak sesuai.
- **Rendah:** perbaikan estetika atau teks non-kritis.

## Kriteria Selesai Bug

- Bug Tinggi: `Closed`.
- Bug Sedang: `Closed` atau ada workaround yang disetujui tim.
- Screenshot sebelum dan sesudah perbaikan tersedia untuk bug yang berdampak pada demo.
