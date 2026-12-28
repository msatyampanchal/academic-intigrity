import io
import socket
import struct
import tempfile
import threading
import zipfile

import boto3
import pypdfium2 as pdfium
import pytest
from moto import mock_aws
from sqlalchemy import text

from app.core.config import get_settings
from app.core.crypto import DecryptionError, decrypt, encrypt
from app.integrations.storage import EncryptedStorage, LocalBackend, ObjectMissing, S3Backend
from app.models import AuditLog, Manuscript, ManuscriptVersion, Notification
from app.services.files import clean_filename, count_words
from app.workers.tasks import retention_sweep
from tests.conftest import stored_files


def pdf(pages=2) -> bytes:
    doc = pdfium.PdfDocument.new()
    for _ in range(pages):
        doc.new_page(200, 200)
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def archive(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buffer.getvalue()


DOCX = {"[Content_Types].xml": b"<Types/>", "word/document.xml": b"<w:document/>"}
ODT_MIME = b"application/vnd.oasis.opendocument.text"


@pytest.mark.parametrize(
    ("name", "data", "expected"),
    [
        ("a.pdf", pdf(3), {"format": "pdf", "page_count": 3, "word_count": None}),
        ("a.docx", archive(DOCX), {"format": "docx"}),
        ("a.odt", archive({"mimetype": ODT_MIME, "content.xml": b"<x/>"}), {"format": "odt"}),
        ("a.rtf", rb"{\rtf1 hello}", {"format": "rtf"}),
        ("a.tex", rb"\documentclass{article}", {"format": "tex", "word_count": None}),
        ("a.TXT", "Résumé — two words".encode(), {"format": "txt", "word_count": 3}),
        ("a.txt", "naïve café".encode("cp1252"), {"word_count": 2}),
        ("a.txt", "utf sixteen".encode("utf-16"), {"word_count": 2}),
    ],
)
def test_accepted_formats(user, name, data, expected):
    r = user().upload(content=data, filename=name)
    assert r.status_code == 201, r.text
    assert expected.items() <= r.json()["latest_version"].items()


@pytest.mark.parametrize(
    ("name", "data", "code"),
    [
        ("a.txt", b"", "empty_file"),
        ("a.txt", b"  \n ", "empty_file"),
        ("a.exe", b"MZ", "unsupported_format"),
        ("noextension", b"hello", "unsupported_format"),
        ("a.pdf", b"just text", "content_mismatch"),
        ("a.pdf", b"%PDF-1.7 truncated", "corrupt_file"),
        ("a.docx", b"PK\x03\x04broken", "corrupt_file"),
        ("a.docx", archive({"x": b"y"}), "content_mismatch"),
        ("a.docx", bytes.fromhex("d0cf11e0a1b11ae1") + b"0" * 100, "password_protected"),
        ("a.docx", archive({**DOCX, "word/vbaProject.bin": b"x"}), "macros_not_allowed"),
        ("a.docx", archive({**DOCX, **{f"n{i}": b"" for i in range(5001)}}), "suspicious_archive"),
        ("a.odt", archive({"mimetype": b"text/plain", "content.xml": b"<x/>"}), "content_mismatch"),
        (
            "a.odt",
            archive(
                {
                    "mimetype": ODT_MIME,
                    "content.xml": b"x",
                    "META-INF/manifest.xml": b"<manifest:encryption-data/>",
                }
            ),
            "password_protected",
        ),
        ("a.rtf", b"plain", "content_mismatch"),
        ("a.txt", b"\x00\x01\x02binary", "content_mismatch"),
    ],
)
def test_rejected_files(user, name, data, code):
    before = stored_files()
    r = user().upload(content=data, filename=name)
    assert r.status_code == 422 and r.json()["error"]["code"] == code
    assert stored_files() == before


def test_decompression_bomb_is_refused(user, monkeypatch):
    monkeypatch.setattr("app.services.files.MAX_UNZIPPED", 1024 * 1024)
    bomb = archive({**DOCX, "word/big.xml": b"0" * (2 * 1024 * 1024)})
    assert len(bomb) < 10_000
    assert user().upload(content=bomb, filename="a.docx").json()["error"]["code"] == "suspicious_archive"


def test_size_limits(user):
    a = user()
    assert a.upload(content=b"a" * (2 * 1024 * 1024 + 1)).status_code == 413  # over the file limit
    assert a.upload(content=b"a" * (4 * 1024 * 1024)).status_code == 413  # cut off while streaming


def test_pasted_text_and_exactly_one_source(user):
    a = user()
    r = a.post("/manuscripts", data={"title": "Pasted", "text": "Some pasted words"})
    assert r.status_code == 201 and r.json()["latest_version"]["word_count"] == 3
    assert a.post("/manuscripts", data={"title": "Nothing"}).status_code == 422
    r = a.post("/manuscripts", data={"title": "Both", "text": "x"}, files={"file": ("a.txt", b"y")})
    assert r.status_code == 422
    assert a.post("/manuscripts", data={"title": "  ", "text": "x"}).status_code == 422


def test_files_are_encrypted_at_rest_and_download_round_trips(user, client):
    a = user()
    secret = b"The unpublished finding is forty-two."
    before = set(stored_files())
    m = a.upload(content=secret, filename='my "paper"\r\nX: é.txt').json()
    created = set(stored_files()) - before
    assert len(created) == 2  # the file and its extracted text
    assert all(secret not in p.read_bytes() and p.stat().st_mode & 0o077 == 0 for p in created)

    link = a.post(f"/manuscripts/{m['id']}/versions/{m['latest_version']['id']}/download-link").json()["url"]
    r = client.get(link)
    assert r.content == secret
    assert r.headers["content-disposition"].startswith("attachment; filename*=UTF-8''")
    assert "x" not in r.headers and r.headers["x-content-type-options"] == "nosniff"
    assert client.get(link[:-3] + "abc").status_code == 410


def test_uploads_are_never_spooled_to_disk_unencrypted(user, monkeypatch):
    spilled = []
    rollover = tempfile.SpooledTemporaryFile.rollover
    monkeypatch.setattr(
        tempfile.SpooledTemporaryFile, "rollover", lambda self: (spilled.append(1), rollover(self))[1]
    )
    response = user().upload(content=b"synthetic text " * 100_000)  # 1.5 MB
    assert response.status_code == 201
    assert not spilled


def test_expired_link(user, client, monkeypatch):
    a = user()
    m = a.upload().json()
    monkeypatch.setattr(get_settings(), "download_url_seconds", -1)
    link = a.post(f"/manuscripts/{m['id']}/versions/{m['latest_version']['id']}/download-link").json()["url"]
    assert client.get(link).status_code == 410


def test_versions_and_duplicates(user):
    a = user()
    m = a.upload(content=b"first").json()
    path = f"/manuscripts/{m['id']}/versions"
    r = a.post(path, files={"file": ("v2.txt", b"second")}, data={"note": "Reviewer 2"})
    assert r.status_code == 201
    assert [v["version_number"] for v in r.json()["versions"]] == [2, 1]
    assert r.json()["latest_version"]["note"] == "Reviewer 2"
    dup = a.post(path, files={"file": ("again.txt", b"first")})
    assert dup.status_code == 409 and dup.json()["error"]["details"]["manuscript_id"] == m["id"]
    ok = a.post(path, files={"file": ("again.txt", b"first")}, data={"allow_duplicate": "true"})
    assert ok.status_code == 201 and ok.json()["version_count"] == 3


def test_search_and_pagination(user):
    a = user()
    for i in range(3):
        a.upload(title=f"Paper {i} 100%", content=f"text {i}".encode())
    a.upload(title="Other", content=b"something")
    assert a.get("/manuscripts", params={"q": "PAPER"}).json()["total"] == 3
    assert a.get("/manuscripts", params={"q": "100%"}).json()["total"] == 3
    assert a.get("/manuscripts", params={"q": "_"}).json()["total"] == 0  # wildcards are literal
    pages = [a.get("/manuscripts", params={"limit": 2, "offset": o}).json()["items"] for o in (0, 2)]
    assert len({m["id"] for p in pages for m in p}) == 4
    assert a.get("/manuscripts", params={"limit": 101}).status_code == 422


def test_delete_destroys_content(user, client, db):
    a = user()
    before = set(stored_files())
    m = a.upload(title="Sensitive title").json()
    link = a.post(f"/manuscripts/{m['id']}/versions/{m['latest_version']['id']}/download-link").json()["url"]
    assert a.call("DELETE", f"/manuscripts/{m['id']}").status_code == 204
    assert set(stored_files()) == before
    assert client.get(link).status_code == 410
    assert a.get(f"/manuscripts/{m['id']}").status_code == 404
    row, version = db.query(Manuscript).one(), db.query(ManuscriptVersion).one()
    assert (row.title, version.original_filename, version.sha256, version.storage_key) == ("", "", "", None)
    actions = [x.action for x in db.query(AuditLog).order_by(AuditLog.created_at)]
    assert actions[-2:] == ["manuscript.deleted", "manuscript.file_destroyed"]


def test_failed_purge_is_retried_by_the_sweep(user, db, monkeypatch):
    a = user()
    before = set(stored_files())
    m = a.upload().json()
    monkeypatch.setattr("app.services.manuscripts.dispatch", lambda *_: None)  # broker down
    a.call("DELETE", f"/manuscripts/{m['id']}")
    assert len(set(stored_files()) - before) == 2
    retention_sweep()
    assert set(stored_files()) == before


def test_retention_policy(user, db):
    a = user()
    old = a.upload(title="Old", content=b"old").json()
    a.upload(title="New", content=b"new")
    db.execute(
        text("UPDATE manuscripts SET updated_at = now() - interval '31 days' WHERE id = :i"), {"i": old["id"]}
    )
    db.commit()
    retention_sweep()
    assert a.get("/manuscripts").json()["total"] == 2  # no policy, nothing deleted
    r = a.call("PUT", "/organisation/retention", json={"manuscript_retention_days": 30})
    assert r.status_code == 200
    assert a.get(f"/manuscripts/{old['id']}").json()["expires_at"]
    retention_sweep()
    assert [m["title"] for m in a.get("/manuscripts").json()["items"]] == ["New"]
    note = db.query(Notification).one()
    assert "Old" in note.body
    assert a.get("/me/notifications").json()["unread"] == 1
    a.post("/me/notifications/read")
    assert a.get("/me/notifications").json()["unread"] == 0
    assert a.call("PUT", "/organisation/retention", json={"manuscript_retention_days": 0}).status_code == 422


def test_scholars_cannot_change_an_institutions_retention(institution, user):
    admin = institution()
    scholar = user("s@example.org").join(admin, "research_scholar")
    r = scholar.call("PUT", "/organisation/retention", json={"manuscript_retention_days": 1})
    assert r.status_code == 403
    assert scholar.get("/organisation/retention").status_code == 200


def test_storage_is_cleaned_up_when_the_database_write_fails(user, monkeypatch):
    a = user()
    before = set(stored_files())

    def boom(*_, **__):
        raise RuntimeError("database went away")

    monkeypatch.setattr("app.services.manuscripts.audit", boom)
    with pytest.raises(RuntimeError):
        a.upload()
    assert set(stored_files()) == before


def test_dashboard_counts_real_rows(user):
    a = user()
    empty = a.get("/dashboard").json()
    assert empty["manuscripts"] == 0 and len(empty["monthly_uploads"]) == 12
    m = a.upload(content=b"12345").json()
    a.post(f"/manuscripts/{m['id']}/versions", files={"file": ("b.txt", b"123")})
    d = a.get("/dashboard").json()
    assert (d["manuscripts"], d["versions"], d["storage_bytes"], d["credits"]) == (1, 2, 8, 0)
    assert d["monthly_uploads"][-1]["uploads"] == 2
    assert all(x["completed"] == x["pending"] == 0 for x in d["analyses"])
    assert d["recent_activity"][0]["action"] == "manuscript.version_added"


# --- encryption and storage ---


def test_ciphertext_is_bound_to_its_context():
    blob = encrypt(b"data", "org/one")
    assert decrypt(blob, "org/one") == b"data"
    with pytest.raises(DecryptionError):
        decrypt(blob, "org/two")
    with pytest.raises(DecryptionError):
        decrypt(blob[:-1] + bytes([blob[-1] ^ 1]), "org/one")


def test_master_key_rotation(monkeypatch):
    import base64

    from pydantic import SecretStr

    old = encrypt(b"data", "ctx")
    k1 = get_settings().master_keys.get_secret_value()
    k2 = "k2:" + base64.b64encode(b"2" * 32).decode()
    monkeypatch.setattr(get_settings(), "master_keys", SecretStr(f"{k2},{k1}"))
    assert decrypt(old, "ctx") == b"data"
    assert encrypt(b"x", "ctx")[5:7] == b"k2"
    monkeypatch.setattr(get_settings(), "master_keys", SecretStr(k2))
    with pytest.raises(DecryptionError):
        decrypt(old, "ctx")


def test_s3_backend(monkeypatch):
    for k in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(k, "test")
    with mock_aws():
        boto3.client("s3", region_name="ap-south-1").create_bucket(
            Bucket="docs", CreateBucketConfiguration={"LocationConstraint": "ap-south-1"}
        )
        backend = S3Backend("docs", "ap-south-1", None)
        storage = EncryptedStorage(backend)
        storage.put("a/b", b"plain")
        assert b"plain" not in backend.read("a/b") and storage.get("a/b") == b"plain"
        storage.delete("a/b")
        storage.delete("a/b")
        with pytest.raises(ObjectMissing):
            storage.get("a/b")


def test_local_backend_refuses_path_traversal(tmp_path):
    with pytest.raises(ValueError):
        LocalBackend(tmp_path / "root").write("../escape", b"x")


def fake_clamd(reply: bytes) -> int:
    server = socket.create_server(("127.0.0.1", 0))

    def serve():
        conn, _ = server.accept()
        with conn, server:
            stream = conn.makefile("rb")
            assert stream.read(10) == b"zINSTREAM\0"
            while size := struct.unpack("!I", stream.read(4))[0]:
                stream.read(size)
            conn.sendall(reply)

    threading.Thread(target=serve, daemon=True).start()
    return server.getsockname()[1]


@pytest.mark.parametrize(
    ("reply", "status", "result"),
    [
        (b"stream: OK\0", 201, "clean"),
        (b"stream: Eicar-Test-Signature FOUND\0", 422, "malware_detected"),
        (b"INSTREAM size limit exceeded. ERROR\0", 503, "scanner_unavailable"),
        (None, 503, "scanner_unavailable"),
    ],
)
def test_malware_scanning(user, monkeypatch, reply, status, result):
    a = user()
    monkeypatch.setattr(get_settings(), "clamav_host", "127.0.0.1")
    monkeypatch.setattr(get_settings(), "clamav_port", fake_clamd(reply) if reply else 1)
    r = a.upload()
    assert r.status_code == status
    body = r.json()
    assert (body["latest_version"]["scan_status"] if status == 201 else body["error"]["code"]) == result


def test_helpers():
    assert clean_filename("../../etc/passwd.txt") == "passwd.txt"
    assert clean_filename("C:\\Users\\me\\thesis.docx") == "thesis.docx"
    assert count_words("one — two, 3 ...") == 3


def test_blank_optional_form_fields(user):
    a = user()
    m = a.upload(discipline="")
    assert m.status_code == 201 and m.json()["discipline"] is None
    path = f"/manuscripts/{m.json()['id']}/versions"
    r = a.post(path, files={"file": ("b.txt", b"b")}, data={"note": ""})
    assert r.status_code == 201 and r.json()["latest_version"]["note"] is None
    assert a.upload(content=b"c", discipline="x" * 121).status_code == 422
