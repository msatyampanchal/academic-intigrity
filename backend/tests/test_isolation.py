"""Who can see what. A failure here is a confidentiality breach."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.cli import create_admin
from app.core.config import get_settings
from app.main import app
from app.models import ManuscriptVersion, Organisation, ReviewerAssignment
from app.models.enums import AssignmentStatus
from tests.conftest import PASSWORD, Actor, mail_token

PUBLIC = {
    "/api/v1/auth/register",
    "/api/v1/auth/verify-email",
    "/api/v1/auth/resend-verification",
    "/api/v1/auth/login",
    "/api/v1/auth/login/mfa",
    "/api/v1/auth/refresh",
    "/api/v1/auth/logout",
    "/api/v1/auth/forgot-password",
    "/api/v1/auth/reset-password",
    "/api/v1/invitations/preview",
    "/api/v1/files/{token}",
    "/api/v1/files/reports/{token}",
    "/api/v1/verify/{code}",
    "/api/health/live",
    "/api/health/ready",
}


def test_every_endpoint_requires_sign_in_unless_listed(client):
    """A new endpoint is covered automatically: forgetting its auth dependency fails here."""
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        if path in PUBLIC:
            continue
        url = path
        for name in (
            "manuscript_id",
            "version_id",
            "member_id",
            "invitation_id",
            "department_id",
            "session_id",
            "user_id",
            "organisation_id",
        ):
            url = url.replace("{" + name + "}", "00000000-0000-0000-0000-000000000000")
        for method in methods:
            assert client.request(method, url).status_code == 401, f"{method} {path}"
            checked += 1
    assert checked > 25


def everything_on(actor: Actor, manuscript: dict) -> list[int]:
    base = f"/manuscripts/{manuscript['id']}"
    version = manuscript["latest_version"]["id"]
    return [
        actor.get(base).status_code,
        actor.post(f"{base}/versions/{version}/download-link").status_code,
        actor.post(f"{base}/versions", files={"file": ("x.txt", b"other text")}).status_code,
        actor.call("DELETE", base).status_code,
    ]


def test_strangers_cannot_reach_a_manuscript(user):
    owner, stranger = user("owner@example.org"), user("stranger@example.org")
    m = owner.upload().json()
    assert everything_on(stranger, m) == [404] * 4
    stranger.org = owner.get("/me").json()["memberships"][0]["organisation_id"]
    assert everything_on(stranger, m) == [404] * 4
    assert stranger.get("/manuscripts").status_code == 404


def test_roles_within_one_organisation(institution, user, db):
    admin = institution()
    author = user("author@example.org").join(admin, "research_scholar")
    colleague = user("colleague@example.org").join(admin, "research_scholar")
    editor = user("editor@example.org").join(admin, "journal_editor")
    reviewer = user("reviewer@example.org").join(admin, "peer_reviewer")
    m = author.upload(title="Unpublished result").json()

    assert everything_on(colleague, m) == [404] * 4
    assert colleague.get("/manuscripts").json()["total"] == 0
    # The institution's administrator sees counts, never titles or files.
    assert everything_on(admin, m) == [403] * 4
    dash = admin.get("/dashboard")
    assert dash.json()["manuscripts"] == 1 and "Unpublished result" not in dash.text
    # An editor reads everything but cannot alter an author's work.
    assert everything_on(editor, m) == [200, 200, 403, 403]
    # A reviewer sees only what they accepted.
    assert everything_on(reviewer, m) == [404, 404, 403, 403]
    row = ReviewerAssignment(
        organisation_id=admin.org,
        manuscript_id=m["id"],
        reviewer_id=reviewer.id,
        assigned_by_id=editor.id,
        status=AssignmentStatus.invited,
    )
    db.add(row)
    db.commit()
    assert reviewer.get(f"/manuscripts/{m['id']}").status_code == 404
    row.status = AssignmentStatus.accepted
    db.commit()
    assert reviewer.get(f"/manuscripts/{m['id']}").status_code == 200
    row.status = AssignmentStatus.revoked
    db.commit()
    assert reviewer.get(f"/manuscripts/{m['id']}").status_code == 404


def test_same_user_in_two_organisations(institution, user):
    admin = institution()
    author = user("author@example.org")
    private = author.upload(title="Private").json()
    author.join(admin, "research_scholar")
    assert author.get("/manuscripts").json()["total"] == 0
    assert everything_on(author, private) == [404] * 4
    author.org = None
    assert author.get("/manuscripts").json()["total"] == 1


def test_duplicate_check_does_not_reveal_a_colleagues_upload(institution, user):
    admin = institution()
    a = user("a@example.org").join(admin, "research_scholar")
    b = user("b@example.org").join(admin, "research_scholar")
    assert a.upload(content=b"identical text").status_code == 201
    assert b.upload(content=b"identical text").status_code == 201


def test_removed_member_and_suspended_organisation_lose_access(institution, user, db):
    admin = institution()
    author = user("author@example.org").join(admin, "research_scholar")
    author.upload()
    members = admin.get("/organisation/members").json()["items"]
    member = next(m for m in members if m["user"]["email"] == author.email)
    assert admin.call("DELETE", f"/organisation/members/{member['id']}").status_code == 204
    assert author.get("/manuscripts").status_code == 404
    db.execute(text("UPDATE organisations SET suspended_at = now() WHERE id = :id"), {"id": admin.org})
    db.commit()
    assert admin.get("/organisation/members").status_code == 404


def test_roles_cannot_be_escalated(institution, user):
    admin = institution()
    editor = user("editor@example.org").join(admin, "journal_editor")

    def invite(who, role):
        body = {"email": "x@example.org", "role": role}
        return who.post("/organisation/invitations", json=body).status_code

    assert invite(editor, "peer_reviewer") == 201
    assert invite(editor, "institution_admin") == 403
    assert invite(editor, "journal_editor") == 403
    assert invite(admin, "super_admin") == 403
    assert invite(admin, "workspace_owner") == 403
    members = {m["user"]["email"]: m["id"] for m in admin.get("/organisation/members").json()["items"]}
    # An editor can neither demote the administrator nor change their own roles.
    for target in (admin.email, editor.email):
        r = editor.call("PATCH", f"/organisation/members/{members[target]}", json={"roles": ["peer_reviewer"]})
        assert r.status_code in (403, 409)
    r = admin.call("PATCH", f"/organisation/members/{members[admin.email]}", json={"roles": ["peer_reviewer"]})
    assert r.status_code == 409


def test_members_cannot_be_managed_across_organisations(institution):
    one = institution()
    two = institution("Other University", "two@example.org")
    target = two.get("/organisation/members").json()["items"][0]["id"]
    assert one.call("DELETE", f"/organisation/members/{target}").status_code == 404
    dept = two.post("/organisation/departments", json={"name": "Physics"}).json()["id"]
    assert one.call("DELETE", f"/organisation/departments/{dept}").status_code == 404
    r = one.post(
        "/organisation/invitations",
        json={"email": "x@example.org", "role": "peer_reviewer", "department_id": dept},
    )
    assert r.status_code == 404


def test_invitations_only_work_for_the_invited_address(institution, user):
    admin = institution()
    admin.post("/organisation/invitations", json={"email": "invited@example.org", "role": "peer_reviewer"})
    token = mail_token("invited@example.org")
    thief = user("thief@example.org")
    r = thief.post("/invitations/accept", json={"token": token})
    assert r.status_code == 403
    preview = thief.post("/invitations/preview", json={"token": token}).json()
    assert preview["organisation"] == "Example University"
    # Re-inviting replaces the first link.
    admin.post("/organisation/invitations", json={"email": "invited@example.org", "role": "research_scholar"})
    invited = user("invited@example.org")
    assert invited.post("/invitations/accept", json={"token": token}).status_code == 400


def test_revoked_invitation(institution, user):
    admin = institution()
    invited = user("invited@example.org")
    i = admin.post("/organisation/invitations", json={"email": invited.email, "role": "peer_reviewer"}).json()
    token = mail_token(invited.email)
    assert admin.call("DELETE", f"/organisation/invitations/{i['id']}").status_code == 204
    assert invited.post("/invitations/accept", json={"token": token}).status_code == 400
    assert admin.get("/organisation/invitations").json() == []


def test_personal_workspaces_have_no_other_members(user):
    a = user()
    r = a.post("/organisation/invitations", json={"email": "x@example.org", "role": "research_scholar"})
    assert r.status_code == 403


@pytest.fixture
def super_admin(client, db, user, monkeypatch):
    create_admin(db, "root@example.org", "Root", PASSWORD)
    actor = Actor.__new__(Actor)
    actor.http, actor.email, actor.password, actor.org = client, "root@example.org", PASSWORD, None
    actor.login()
    return actor


def test_platform_admin_needs_mfa(super_admin):
    r = super_admin.get("/admin/users")
    assert r.status_code == 403 and r.json()["error"]["code"] == "mfa_required"


def test_platform_admin(super_admin, user, monkeypatch):
    monkeypatch.setattr(get_settings(), "require_admin_mfa", False)
    victim = user("scholar@example.org")
    m = victim.upload(title="Secret title").json()
    for path in ("users", "organisations", "audit-log", "system"):
        assert victim.get(f"/admin/{path}").status_code == 403
        r = super_admin.get(f"/admin/{path}")
        assert r.status_code == 200 and "Secret title" not in r.text
    # Platform staff cannot open manuscripts, even by naming the workspace.
    super_admin.org = victim.get("/me").json()["memberships"][0]["organisation_id"]
    assert everything_on(super_admin, m) == [404] * 4
    super_admin.org = None

    uid = victim.id
    assert super_admin.call("PATCH", f"/admin/users/{uid}", json={"suspended": True}).status_code == 200
    assert victim.get("/me").status_code == 401
    r = victim.http.post("/api/v1/auth/login", json={"email": victim.email, "password": PASSWORD})
    assert r.json()["error"]["code"] == "account_suspended"
    super_admin.call("PATCH", f"/admin/users/{uid}", json={"suspended": False})
    victim.login()
    assert super_admin.call("PATCH", f"/admin/users/{super_admin.id}", json={"suspended": True}).status_code == 409


def test_admin_creates_an_organisation(super_admin, user, monkeypatch):
    monkeypatch.setattr(get_settings(), "require_admin_mfa", False)
    r = super_admin.post(
        "/admin/organisations",
        json={"name": "Journal of Tests", "kind": "journal", "admin_email": "chief@example.org"},
    )
    assert r.status_code == 201
    chief = user("chief@example.org")
    # The registration mail came after the invitation, so read the token from the invitation itself.
    from tests.conftest import outbox

    mail = next(m for m in outbox("chief@example.org") if m["template"] == "invitation")
    token = mail["body"].split("#token=")[1].split()[0]
    assert chief.post("/invitations/accept", json={"token": token}).status_code == 200
    chief.org = r.json()["id"]
    assert chief.get("/organisation/members").json()["total"] == 1


# --- guarantees the database itself enforces ---


def test_audit_log_is_append_only(user, db):
    user()
    for statement in ("UPDATE audit_logs SET action = 'x'", "DELETE FROM audit_logs"):
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(text(statement))
        db.rollback()


def test_version_cannot_name_another_organisation(user, db):
    a = user()
    a.upload()
    other = Organisation(name="Elsewhere", kind="institution")
    db.add(other)
    db.flush()
    db.query(ManuscriptVersion).one().organisation_id = other.id
    with pytest.raises(IntegrityError):
        db.commit()
