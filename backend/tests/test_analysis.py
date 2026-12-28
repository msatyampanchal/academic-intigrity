"""Similarity checks through the API, with a synthetic library."""

import uuid

import pypdfium2 as pdfium
import pytest
from sqlalchemy import func, select

from app.core.db import new_session
from app.integrations import pmc
from app.models import AnalysisJob, AnalysisResult, Manuscript, Report, ReviewerAssignment, SourceDocument
from app.models.enums import AssignmentStatus, JobStatus
from app.services import pipeline, sources
from app.workers import tasks
from app.workers.tasks import resume_stalled, retention_sweep
from tests.conftest import stored_files
from tests.test_engines import words

SHARED = " ".join(words(40, 1))
OWN = " ".join(words(140, 2))
REFERENCE = " ".join(words(20, 3))


@pytest.fixture
def library(db):
    article = pmc.Article(
        external_id="PMC1.1",
        title="A synthetic source",
        authors=["A Rao"],
        published_on=None,
        doi="10.5555/x",
        url="https://example.org/x",
        licence="CC BY",
        is_retracted=True,
        passages=["Opening words of the source. " + SHARED + " and its end.", REFERENCE + " and more after it."],
    )
    sources.store(db, "pmc", article)
    db.commit()


def manuscript(body: str = f"{OWN} {SHARED}") -> bytes:
    return f"Introduction\n\n{body}\n\nReferences\n\n{REFERENCE}".encode()


def start(actor, m, key=None, **body):
    return actor.post(
        "/analysis/similarity",
        json={"version_id": m["latest_version"]["id"], **body},
        headers={"Idempotency-Key": key or uuid.uuid4().hex},
    )


def check(actor, m, **body) -> str:
    r = start(actor, m, **body)
    assert r.status_code == 202, r.text
    assert r.json()["status"] == "completed", r.json()
    return r.json()["id"]


def test_result_is_traceable_and_recalculated(user, library):
    a = user()
    m = a.upload(content=manuscript()).json()
    job = check(a, m)
    r = a.get(f"/analysis/{job}/similarity").json()
    assert r["outcome"] == "conclusive"
    assert r["total_words"] == 202 and r["words_in_scope"] == 181  # 20 references and their heading left out
    assert r["matched_words"] == 40 and r["percent"] == 22.1
    assert r["percent_before_exclusions"] == 29.7
    (source,) = r["sources"]
    assert source["is_retracted"] and source["doi"] == "10.5555/x" and source["licence"] == "CC BY"
    in_text, in_refs = r["matches"]
    assert source["matches"] == 1  # the one in the reference list is left out
    assert in_text["included"] and in_text["section"] == "introduction"
    assert not in_refs["included"] and in_refs["section"] == "references"
    text = a.get(f"/manuscripts/{m['id']}/versions/{m['latest_version']['id']}/text").json()["text"]
    assert text[in_text["char_start"] : in_text["char_end"]] == SHARED
    s = in_text["source"]
    assert [s["text"][x:y] for x, y in s["identical"]] == [SHARED]
    assert s["before"].endswith("Opening words of the source. ")

    everything = a.get(f"/analysis/{job}/similarity", params={"references": False}).json()
    assert everything["percent"] == 29.7
    none = a.get(f"/analysis/{job}/similarity", params={"sources": source["id"]}).json()
    assert none["percent"] == 0 and none["sources"][0]["excluded"]
    assert {x["code"] for x in r["limitations"]} >= {"library_only", "reworded"}
    assert r["coverage"]["library"][0]["documents"] == 1 and r["coverage"]["own_requested"] is False


def test_no_percentage_without_anything_to_compare(user):
    a = user()
    m = a.upload(content=manuscript()).json()
    r = a.get(f"/analysis/{check(a, m)}/similarity").json()
    assert r["outcome"] == "unavailable" and r["percent"] is None and r["percent_before_exclusions"] is None
    assert "no_sources" in {x["code"] for x in r["limitations"]}


def test_no_percentage_for_a_very_short_text(user, library):
    a = user()
    m = a.upload(content=SHARED.encode()).json()
    job = check(a, m)
    r = a.get(f"/analysis/{job}/similarity").json()
    assert r["outcome"] == "inconclusive" and r["percent"] is None and r["matches"] == []
    assert a.post("/reports", json={"job_id": job}).status_code == 409


def test_text_is_extracted_on_upload_and_only_stored_encrypted(user, db):
    a = user()
    m = a.upload(content=b"The unpublished finding is forty-two.").json()
    v = a.get(f"/manuscripts/{m['id']}").json()["latest_version"]
    assert v["extraction_status"] == "completed" and v["word_count"] == 5
    assert len(stored_files()) >= 2
    assert not any(b"unpublished" in p.read_bytes() for p in stored_files())


def test_unreadable_document_fails_with_a_reason(user, library):
    a = user()
    doc = pdfium.PdfDocument.new()
    doc.new_page(200, 200)
    import io

    buffer = io.BytesIO()
    doc.save(buffer)
    m = a.upload(content=buffer.getvalue(), filename="scan.pdf").json()
    r = start(a, m).json()
    assert (r["status"], r["error_code"], r["outcome"]) == ("failed", "no_text", None)
    assert a.get(f"/analysis/{r['id']}/similarity").status_code == 409
    assert a.get(f"/manuscripts/{m['id']}/versions/{m['latest_version']['id']}/text").status_code == 422
    assert a.post(f"/analysis/{r['id']}/retry").json()["status"] == "failed"


def test_repeated_request_returns_the_same_job(user, library, db):
    a = user()
    m = a.upload(content=manuscript()).json()
    first = start(a, m, key="the-same-key").json()["id"]
    assert start(a, m, key="the-same-key").json()["id"] == first
    assert db.scalar(select(func.count(AnalysisJob.id))) == 1


def test_own_manuscripts_are_compared_only_on_request(user, library):
    a = user()
    earlier = a.upload(title="Earlier paper", content=f"{OWN} {' '.join(words(50, 9))}".encode()).json()
    m = a.upload(content=manuscript()).json()
    a.post(f"/manuscripts/{m['id']}/versions", files={"file": ("v2.txt", manuscript() + b" revised")})
    assert len(a.get(f"/analysis/{check(a, m)}/similarity").json()["sources"]) == 1
    r = a.get(f"/analysis/{check(a, m, compare_own=True)}/similarity").json()
    own = next(s for s in r["sources"] if s["kind"] == "own")
    assert own["manuscript_id"] == earlier["id"] and own["words"] == 140
    assert r["coverage"]["own_compared"] == 1  # never the manuscript's own other version

    a.call("DELETE", f"/manuscripts/{earlier['id']}")
    job = a.get(f"/manuscripts/{m['id']}/analyses").json()[0]["id"]
    after = a.get(f"/analysis/{job}/similarity").json()
    assert after["hidden_matches"] == 1 and len(after["sources"]) == 1


def assign(db, m, reviewer_id):
    manuscript = db.get(Manuscript, uuid.UUID(m["id"]))
    db.add(
        ReviewerAssignment(
            organisation_id=manuscript.organisation_id,
            manuscript_id=manuscript.id,
            reviewer_id=uuid.UUID(reviewer_id),
            assigned_by_id=manuscript.owner_id,
            status=AssignmentStatus.accepted,
        )
    )
    db.commit()


def test_nobody_else_can_reach_an_analysis_or_report(institution, user, library, db):
    admin = institution()
    scholar = user("s@example.org").join(admin, "research_scholar")
    colleague = user("c@example.org").join(admin, "research_scholar")
    reviewer = user("r@example.org").join(admin, "peer_reviewer")
    outsider = user("o@example.org")
    scholar.upload(title="Private earlier paper", content=f"{OWN} {' '.join(words(50, 9))}".encode())
    m = scholar.upload(content=manuscript()).json()
    job = check(scholar, m, compare_own=True)
    report = scholar.post("/reports", json={"job_id": job}).json()["id"]
    version = m["latest_version"]["id"]
    for other in (colleague, reviewer, outsider, admin):
        denied = {403} if other is admin else {404}
        for method, path in (
            ("GET", f"/analysis/{job}"),
            ("GET", f"/analysis/{job}/similarity"),
            ("POST", f"/analysis/{job}/cancel"),
            ("POST", f"/analysis/{job}/retry"),
            ("GET", f"/manuscripts/{m['id']}/analyses"),
            ("GET", f"/manuscripts/{m['id']}/versions/{version}/text"),
            ("GET", f"/reports/{report}"),
            ("POST", f"/reports/{report}/export"),
        ):
            assert other.call(method, path).status_code in denied, (path, other.email)
        assert start(other, m).status_code in denied
        assert other.post("/reports", json={"job_id": job}).status_code in denied

    # An assigned reviewer sees the evidence, but not that the author has another manuscript.
    assign(db, m, reviewer.id)
    r = reviewer.get(f"/analysis/{job}/similarity")
    assert r.status_code == 200 and r.json()["hidden_matches"] == 1
    assert "Private earlier paper" not in r.text and OWN[:40] not in str(r.json()["matches"])
    assert start(reviewer, m, compare_own=True).status_code == 403
    assert reviewer.post(f"/analysis/{job}/cancel").status_code == 403
    assert reviewer.get("/reports").json()["total"] == 0


def test_report_and_public_verification(user, client, library):
    a = user(name="Asha <b>Rao</b> & Co")
    m = a.upload(title="Rivers <i>&</i> tests", content=manuscript()).json()
    r = a.post("/reports", json={"job_id": check(a, m), "exclusions": {"references": False}})
    assert r.status_code == 201, r.text
    report = r.json()
    assert report["percent"] == 29.7
    link = a.post(f"/reports/{report['id']}/export").json()["url"]
    file = client.get(link)
    assert file.headers["content-type"] == "application/pdf"
    text = "\n".join(p.get_textpage().get_text_bounded() for p in pdfium.PdfDocument(file.content))
    for expected in (
        "Rivers <i>&</i> tests",
        "Asha <b>Rao</b> & Co",
        "29.7%",
        report["verification_code"],
        "RETRACTED",
    ):
        assert expected in text
    assert "Nothing else was searched" in text
    assert not any(b"%PDF" in p.read_bytes() for p in stored_files())

    seen = client.get(f"/api/v1/verify/{report['verification_code'].lower()}").json()
    import hashlib

    assert seen["valid"] and seen["content_sha256"] == hashlib.sha256(file.content).hexdigest()
    assert set(seen) == {"valid", "issued_at", "content_sha256"}
    assert client.get("/api/v1/verify/AAAA-AAAA-AAAA-AAAA").json()["valid"] is False
    assert a.get("/reports").json()["total"] == 1 and a.get("/dashboard").json()["reports"] == 1

    hidden = a.post("/reports", json={"job_id": report and check(a, m), "include_author": False}).json()
    file = client.get(a.post(f"/reports/{hidden['id']}/export").json()["url"])
    assert "Asha" not in "".join(p.get_textpage().get_text_bounded() for p in pdfium.PdfDocument(file.content))


def test_deletion_removes_text_results_and_reports(user, client, library, db):
    a = user()
    before = set(stored_files())
    m = a.upload(content=manuscript()).json()
    code = a.post("/reports", json={"job_id": check(a, m)}).json()["verification_code"]
    assert len(set(stored_files()) - before) == 3
    assert a.call("DELETE", f"/manuscripts/{m['id']}").status_code == 204
    assert set(stored_files()) == before
    for model in (AnalysisJob, AnalysisResult, Report):
        assert db.scalar(select(func.count(model.id))) == 0
    assert client.get(f"/api/v1/verify/{code}").json()["valid"] is False


def test_deletion_while_a_check_is_running_leaves_nothing_behind(user, library, db, monkeypatch):
    a = user()
    m = a.upload(content=manuscript()).json()
    real = pipeline.engine.compare

    def compare(*args):
        result = real(*args)
        assert a.call("DELETE", f"/manuscripts/{m['id']}").status_code == 204
        return result

    monkeypatch.setattr(pipeline.engine, "compare", compare)
    start(a, m)
    assert db.scalar(select(func.count(AnalysisResult.id))) == 0
    retention_sweep()
    assert db.scalar(select(func.count(AnalysisJob.id))) == 0


def test_deletion_during_extraction_leaves_no_text(user, monkeypatch):
    a = user()
    before = set(stored_files())
    monkeypatch.setattr("app.services.manuscripts.dispatch", lambda task, *args: None)
    m = a.upload(content=manuscript()).json()
    monkeypatch.undo()
    real = pipeline.extract

    def extract(*args):
        assert a.call("DELETE", f"/manuscripts/{m['id']}").status_code == 204
        return real(*args)

    monkeypatch.setattr(pipeline, "extract", extract)
    tasks.extract_text(m["latest_version"]["id"])
    assert set(stored_files()) == before


def test_cancel_and_retry(user, library, monkeypatch):
    a = user()
    m = a.upload(content=manuscript()).json()
    with monkeypatch.context() as patch:
        patch.setattr("app.services.analysis.dispatch", lambda task, *args: None)
        job = start(a, m).json()
        assert job["status"] == "uploaded"
        assert start(a, m).json()["error"]["code"] == "analysis_running"
        assert a.post(f"/analysis/{job['id']}/cancel").json()["status"] == "cancelled"
    tasks.run_analysis(job["id"])  # the queued message arrives anyway
    assert a.get(f"/analysis/{job['id']}").json()["status"] == "cancelled"
    assert a.post(f"/analysis/{job['id']}/retry").json()["status"] == "completed"
    assert a.post(f"/analysis/{job['id']}/cancel").status_code == 409
    assert a.post(f"/analysis/{job['id']}/retry").status_code == 409


def test_a_job_is_never_run_twice_at_once(user, library, monkeypatch):
    a = user()
    m = a.upload(content=manuscript()).json()
    real, calls = pipeline.engine.compare, []

    def compare(*args):
        calls.append(1)
        with new_session() as other:  # the same message delivered to a second worker
            pipeline.run_analysis(other, other.scalar(select(AnalysisJob.id)))
        return real(*args)

    monkeypatch.setattr(pipeline.engine, "compare", compare)
    check(a, m)
    assert len(calls) == 1


def test_stalled_work_is_resumed_then_given_up(user, library, db, monkeypatch):
    a = user()
    m = a.upload(content=manuscript()).json()
    with monkeypatch.context() as patch:
        patch.setattr("app.services.analysis.dispatch", lambda task, *args: None)
        job = start(a, m).json()["id"]

    def age(attempts):
        db.execute(
            AnalysisJob.__table__.update().values(
                status=JobStatus.analysing_similarity,
                attempts=attempts,
                updated_at=func.now() - func.make_interval(0, 0, 0, 1),
            )
        )
        db.commit()

    age(1)
    resume_stalled()
    assert a.get(f"/analysis/{job}").json()["status"] == "completed"
    age(3)
    resume_stalled()
    r = a.get(f"/analysis/{job}").json()
    assert (r["status"], r["error_code"]) == ("failed", "worker_lost")


def test_unexpected_failure_is_reported_without_quoting_the_manuscript(user, library, monkeypatch, caplog):
    a = user()
    m = a.upload(content=manuscript()).json()

    def broken(*args):
        raise RuntimeError(SHARED)

    monkeypatch.setattr(pipeline.engine, "compare", broken)
    r = start(a, m).json()
    assert (r["status"], r["error_code"]) == ("failed", "internal_error")
    assert SHARED[:20] not in caplog.text


def test_library_search_ignores_other_organisations_sources(user, library, db):
    """Private collections are Phase 7; until then nothing with an organisation may be searched."""
    a = user()
    org = uuid.UUID(a.get("/me").json()["memberships"][0]["organisation_id"])
    db.execute(SourceDocument.__table__.update().values(organisation_id=org))
    db.commit()
    assert sources.find_candidates(db, SHARED.split()) == ([], False)


def test_a_rare_shared_passage_outranks_boilerplate(db, monkeypatch):
    boilerplate, rare = " ".join(words(60, 20)), " ".join(words(30, 21))

    def add(name, passage):
        sources.store(db, "pmc", pmc.Article(name, name, [], None, None, "https://x", "CC0", False, [passage]))

    for i in range(40):
        add(f"PMC{i}.1", boilerplate)
    add("PMC99.1", rare)
    db.commit()
    monkeypatch.setattr(sources, "MAX_CANDIDATES", 3)
    ids, cut = sources.find_candidates(db, f"{boilerplate} {rare}".split())
    assert cut and len(ids) == 3
    assert db.get(SourceDocument, ids[0]).title == "PMC99.1"


def test_ingesting_again_adds_nothing(db, monkeypatch, library):
    monkeypatch.setattr(pmc, "load", lambda i: pytest.fail("already stored"))
    assert sources.ingest_pmc(db, ["PMC1.1"])["already_stored"] == 1


def test_notification_carries_no_title(user, library):
    a = user()
    m = a.upload(title="Top secret title", content=manuscript()).json()
    check(a, m)
    r = a.get("/me/notifications")
    assert "Similarity check finished" in r.text and "Top secret" not in r.text
