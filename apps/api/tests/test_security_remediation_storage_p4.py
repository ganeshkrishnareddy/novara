"""Security remediation tests for Phase 4 Task 3 & Task 4:
- Bounded chunked streaming upload enforcing MAX_UPLOAD_BYTES (25 MB default)
- Partial-file cleanup on oversized or interrupted uploads
- Workspace/ownership isolation on uploads
- Safe RFC 5987 Content-Disposition headers preventing CR/LF injection & handling Unicode/quotes
"""

from __future__ import annotations

import hashlib
import io
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from novara_core.modules import storage as storage_mod

from .conftest import auth, bootstrap


def _setup(client, name: str, email: str) -> tuple[str, dict]:
    tokens = bootstrap(client, name, email)
    return tokens["workspace_id"], auth(tokens["access_token"])


def _upload(client, wid: str, headers: dict, filename: str, data: bytes, mime: str = "application/octet-stream"):
    return client.post(
        f"/api/v1/workspaces/{wid}/storage/files",
        headers=headers,
        files={"file": (filename, io.BytesIO(data), mime)},
    )


def test_default_max_upload_bytes_is_25mb():
    assert storage_mod.MAX_UPLOAD_BYTES == 25 * 1024 * 1024


def test_upload_below_at_and_above_limit_with_cleanup(client, tmp_path, monkeypatch):
    monkeypatch.setattr(storage_mod, "STORAGE_ROOT", tmp_path)
    limit = 200 * 1024  # 200 KiB (> UPLOAD_CHUNK_SIZE of 64 KiB)
    monkeypatch.setattr(storage_mod, "MAX_UPLOAD_BYTES", limit)

    wid, headers = _setup(client, "Limit User", "limit@example.com")
    ws_dir = tmp_path / wid

    # Just below limit
    below = b"a" * (limit - 1)
    r_below = _upload(client, wid, headers, "below.bin", below)
    assert r_below.status_code == 201, r_below.text
    assert r_below.json()["size_bytes"] == limit - 1
    assert r_below.json()["checksum_sha256"] == hashlib.sha256(below).hexdigest()

    # Exactly at limit
    exact = b"b" * limit
    r_exact = _upload(client, wid, headers, "exact.bin", exact)
    assert r_exact.status_code == 201, r_exact.text
    assert r_exact.json()["size_bytes"] == limit

    files_before = set(ws_dir.iterdir())
    assert len(files_before) == 2

    # Above limit -> 413 and no partial file left behind
    above = b"c" * (limit + 1)
    r_above = _upload(client, wid, headers, "above.bin", above)
    assert r_above.status_code == 413
    assert set(ws_dir.iterdir()) == files_before


def test_large_chunked_upload_and_download_roundtrip(client, tmp_path, monkeypatch):
    monkeypatch.setattr(storage_mod, "STORAGE_ROOT", tmp_path)
    wid, headers = _setup(client, "Chunk User", "chunk@example.com")

    # 300 KiB spans multiple 64 KiB chunks
    payload = (b"0123456789abcdef" * 19200)
    assert len(payload) == 307200

    res = _upload(client, wid, headers, "large.bin", payload)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["size_bytes"] == len(payload)
    assert body["checksum_sha256"] == hashlib.sha256(payload).hexdigest()

    dl = client.get(
        f"/api/v1/workspaces/{wid}/storage/files/{body['id']}/download",
        headers=headers,
    )
    assert dl.status_code == 200
    assert dl.content == payload


@pytest.mark.anyio
async def test_interrupted_upload_cleans_up_partial_file(tmp_path, monkeypatch):
    monkeypatch.setattr(storage_mod, "STORAGE_ROOT", tmp_path)
    wid = "ws-interrupted"

    class BrokenUploadFile:
        def __init__(self):
            self.calls = 0

        async def read(self, size: int = -1) -> bytes:
            self.calls += 1
            if self.calls == 1:
                return b"partial-chunk-data"
            raise RuntimeError("simulated client disconnect")

    with pytest.raises(RuntimeError, match="simulated client disconnect"):
        await storage_mod._stream_upload(
            BrokenUploadFile(),  # type: ignore[arg-type]
            workspace_id=wid,
            safe_filename="broken.bin",
        )

    ws_dir = tmp_path / wid
    assert list(ws_dir.iterdir()) == []


def test_presigned_upload_enforces_limit_and_cleans_up(client, tmp_path, monkeypatch):
    monkeypatch.setattr(storage_mod, "STORAGE_ROOT", tmp_path)
    monkeypatch.setattr(storage_mod, "MAX_UPLOAD_BYTES", 1024)

    wid, headers = _setup(client, "Presign User", "presign@example.com")
    presign = client.post(
        f"/api/v1/workspaces/{wid}/storage/presign-upload",
        headers=headers,
        params={"filename": "test.txt", "content_type": "text/plain"},
    )
    assert presign.status_code == 200, presign.text
    token = presign.json()["upload_token"]

    oversized = b"x" * 2048
    res = client.put(
        f"/api/v1/workspaces/{wid}/storage/presigned-upload",
        params={"token": token},
        files={"file": ("test.txt", io.BytesIO(oversized), "text/plain")},
    )
    assert res.status_code == 413
    ws_dir = tmp_path / wid
    assert not ws_dir.exists() or list(ws_dir.iterdir()) == []


@pytest.mark.anyio
async def test_concurrent_uploads_succeed_without_collision(tmp_path, monkeypatch):
    import anyio

    monkeypatch.setattr(storage_mod, "STORAGE_ROOT", tmp_path)
    wid = "ws-concurrent"

    class MemUploadFile:
        def __init__(self, data: bytes):
            self._buf = io.BytesIO(data)

        async def read(self, size: int = -1) -> bytes:
            return self._buf.read(size)

    results: list[tuple[str, int, str, int, str]] = []

    async def do_upload(idx: int):
        data = f"payload-{idx}-".encode("utf-8") * 5000
        dest, size_bytes, checksum = await storage_mod._stream_upload(
            MemUploadFile(data),  # type: ignore[arg-type]
            workspace_id=wid,
            safe_filename=f"file_{idx}.txt",
        )
        results.append((dest, size_bytes, checksum, len(data), hashlib.sha256(data).hexdigest()))

    async with anyio.create_task_group() as tg:
        for i in range(6):
            tg.start_soon(do_upload, i)

    assert len(results) == 6
    for dest, size_bytes, checksum, expected_len, expected_sha in results:
        assert Path(dest).exists()
        assert size_bytes == expected_len
        assert checksum == expected_sha


def test_unauthorized_and_cross_workspace_uploads_rejected(client, tmp_path, monkeypatch):
    monkeypatch.setattr(storage_mod, "STORAGE_ROOT", tmp_path)
    wid_a, headers_a = _setup(client, "User A", "a@example.com")

    # Unauthenticated
    r_unauth = client.post(
        f"/api/v1/workspaces/{wid_a}/storage/files",
        files={"file": ("secret.txt", io.BytesIO(b"hi"), "text/plain")},
    )
    assert r_unauth.status_code in (401, 403)

    # Cross-workspace
    r_cross = _upload(client, "other-workspace-id", headers_a, "secret.txt", b"hi", mime="text/plain")
    assert r_cross.status_code in (403, 404)


def test_content_disposition_prevents_crlf_and_quote_injection(client, tmp_path, monkeypatch):
    monkeypatch.setattr(storage_mod, "STORAGE_ROOT", tmp_path)
    wid, headers = _setup(client, "Header User", "header@example.com")

    malicious_name = 'evil"\r\nX-Injected: pwned;filename="bad.txt'
    up = _upload(client, wid, headers, malicious_name, b"safe-body", mime="text/plain")
    assert up.status_code == 201, up.text
    file_id = up.json()["id"]

    dl = client.get(
        f"/api/v1/workspaces/{wid}/storage/files/{file_id}/download",
        headers=headers,
    )
    assert dl.status_code == 200
    cd = dl.headers["content-disposition"]
    assert "\r" not in cd and "\n" not in cd
    assert "X-Injected" not in dl.headers
    assert cd.startswith('attachment; filename="')
    assert "filename*=UTF-8''" in cd


def test_content_disposition_supports_international_filenames(client, tmp_path, monkeypatch):
    monkeypatch.setattr(storage_mod, "STORAGE_ROOT", tmp_path)
    wid, headers = _setup(client, "Intl User", "intl@example.com")

    intl_name = "résumé_日本語_2026.pdf"
    up = _upload(client, wid, headers, intl_name, b"%PDF-1.4", mime="application/pdf")
    assert up.status_code == 201, up.text
    file_id = up.json()["id"]

    dl = client.get(
        f"/api/v1/workspaces/{wid}/storage/files/{file_id}/download",
        headers=headers,
    )
    assert dl.status_code == 200
    cd = dl.headers["content-disposition"]
    assert 'filename="rsum__2026.pdf"' in cd
    assert "filename*=UTF-8''r%C3%A9sum%C3%A9_%E6%97%A5%E6%9C%AC%E8%AA%9E_2026.pdf" in cd
