# Apex V2 — Autonomous Workflow + E2E Integration Patch

Patch ini dibuat terhadap arsip `apex-coding-agent-v2-latest.zip` yang diberikan dalam percakapan.

## Isi

- `apex/core/autonomous_workflow.py` — eksekusi plan berurutan dengan child task terpisah, state SQLite, pause/resume approval.
- `apex/core/e2e_pipeline.py` — wrapper workflow + pemeriksaan unit test melalui runner Apex yang sudah ada.
- `apex/verification/sandbox.py` — facade allowlist di atas `SafeTestRunner`; bukan sandbox OS.
- `apex/api/workflow_routes.py` — API start/status/resume approval.
- `apex/memory/schema.sql` — tabel durable `autonomous_workflows`.
- `apex/memory/recovery.py` — recovery konservatif; workflow yang tidak dapat dibuktikan aman untuk dilanjutkan ditandai gagal, bukan dieksekusi ulang.
- `apex/api/server.py` — wiring pipeline dan router.
- `tools/validate.py` — menambahkan modul baru ke pemeriksaan import.
- `tests/unit/test_autonomous_workflow.py` — tes urutan child task, terminal replay, dan approval pause/resume.

## Instalasi

1. Backup folder proyek terlebih dahulu.
2. Ekstrak ZIP ini dari root `~/apex-coding-agent-v2` dengan mempertahankan struktur folder.
3. Jalankan:

```bash
cd ~/apex-coding-agent-v2
python -m compileall -q apex tests
python tools/validate.py
```

Jangan menyalin `schema.sql` ke database secara manual. Startup Apex menjalankan `initialize_database()` dan membuat tabel tambahan secara idempotent.

## API

Semua endpoint memakai `Authorization: Bearer <APEX_API_TOKEN>`.

- `POST /api/workflows` — body `{"request":"...","title":"opsional","model":"opsional"}`.
- `GET /api/workflows/{task_id}` — status dan hasil per langkah.
- `POST /api/workflows/{task_id}/resolve-approval` — body `{"approval_id":"...","decision":"approve"}` atau `reject`.

Gunakan endpoint resolve workflow untuk approval child task. Endpoint approval task biasa tetap tersedia untuk task biasa.

## Batasan yang disengaja

- Setiap plan step berjalan sebagai child task terpisah. Ini mengikuti kontrak `AgentOrchestrator.run()` yang menolak memulai task yang bukan `pending`.
- Saat restart, workflow aktif yang tidak sedang menunggu approval tervalidasi ditandai gagal secara konservatif. Sistem tidak otomatis mengulang langkah coding yang mungkin sudah menjalankan tool sebelum proses mati.
- `ExecutionSandbox` bukan isolasi OS atau filesystem. Ia hanya membatasi target ke test runner Apex yang sudah ada. Kode test tetap berjalan dengan hak akses user Apex.
- Pemeriksaan unit test otomatis hanya berjalan jika `workspace/tests/unit` tersedia. Status `not_configured` bukan kegagalan.
- Validasi di paket ini dilakukan di lingkungan build Linux/Python 3.13, bukan pada perangkat Termux pengguna. Jalankan `tools/validate.py` di Termux setelah instalasi.
