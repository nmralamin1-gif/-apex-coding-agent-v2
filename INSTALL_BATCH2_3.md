# Instalasi Batch 2 + Batch 3

Arsip ini merupakan satu pohon proyek gabungan. Batch 3 sudah membawa seluruh perubahan Batch 2.

Di Termux, ekstrak isi folder `apex-coding-agent-v2` ke `~/apex-coding-agent-v2` setelah membuat backup folder lama. Jangan menimpa `~/apex-coding-agent`. Pertahankan `.env`, database, workspace, dan token lokal dari instalasi lama; jangan salin file rahasia ke arsip.

Setelah ekstraksi, aktifkan venv, pasang requirements, lalu jalankan compile dan `python tools/validate.py`. Jalankan server hanya setelah hasil validasi lokal diperiksa.
