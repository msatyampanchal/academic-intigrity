from datetime import timedelta

import pyotp
import pytest
from sqlalchemy import update

from app.core.security import sign_token, utcnow
from app.models import ConsentRecord, User, UserSession
from app.services import auth as auth_service
from tests.conftest import PASSWORD, Actor, mail_token, outbox

REGISTER = {"email": "New@Example.org", "password": PASSWORD, "full_name": "Ada", "accept_terms": True}


def code(response):
    return response.json()["error"]["code"]


def test_registration_requires_verification_and_records_consent(client, db):
    assert client.post("/api/v1/auth/register", json=REGISTER).status_code == 202
    login = {"email": "new@example.org", "password": PASSWORD}
    assert code(client.post("/api/v1/auth/login", json=login)) == "email_not_verified"
    token = mail_token("new@example.org")
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    assert code(client.post("/api/v1/auth/verify-email", json={"token": token})) == "invalid_token"
    assert client.post("/api/v1/auth/login", json=login).status_code == 200
    assert {c.consent_type.value for c in db.query(ConsentRecord)} == {"terms_of_service", "privacy_policy"}


def test_registration_does_not_reveal_existing_accounts(client, user):
    fresh = client.post("/api/v1/auth/register", json=REGISTER)
    user("taken@example.org")
    taken = client.post("/api/v1/auth/register", json={**REGISTER, "email": "taken@example.org"})
    assert (fresh.status_code, fresh.json()) == (taken.status_code, taken.json())
    assert outbox("taken@example.org")[-1]["template"] == "already_registered"


@pytest.mark.parametrize(
    "change",
    [
        {"password": "short"},
        {"password": "aaaaaaaaaaaaaaaa"},
        {"email": "nope"},
        {"accept_terms": False},
        {"full_name": "  "},
        {"role": "super_admin"},
    ],
)
def test_registration_validation(client, change):
    r = client.post("/api/v1/auth/register", json={**REGISTER, **change})
    assert r.status_code == 422
    assert "aaaaaaaa" not in r.text  # submitted values are not echoed back


def test_wrong_password_and_unknown_user_look_the_same(client, user):
    user()
    a = client.post("/api/v1/auth/login", json={"email": "scholar@example.org", "password": "wrong"})
    b = client.post("/api/v1/auth/login", json={"email": "ghost@example.org", "password": "wrong"})
    assert a.status_code == b.status_code == 401
    assert a.json()["error"]["message"] == b.json()["error"]["message"]


def test_repeated_failures_are_throttled_per_account(client, user):
    user()
    body = {"email": "scholar@example.org", "password": "wrong"}
    statuses = [client.post("/api/v1/auth/login", json=body).status_code for _ in range(21)]
    assert statuses[:20] == [401] * 20 and statuses[20] == 429


def test_refresh_rotates_and_reuse_ends_the_session(user, db):
    a = user()
    first = a.http.cookies["aip_refresh"]
    assert a.http.post("/api/v1/auth/refresh").status_code == 200
    second = a.http.cookies["aip_refresh"]
    assert second != first

    def refresh_with(cookie):
        a.http.cookies.clear()
        return a.http.post("/api/v1/auth/refresh", headers={"Cookie": f"aip_refresh={cookie}"})

    # Within the grace period a second tab gets an access token but no new cookie.
    r = refresh_with(first)
    assert r.status_code == 200 and "set-cookie" not in r.headers
    db.execute(update(UserSession).values(rotated_at=utcnow() - timedelta(minutes=5)))
    db.commit()
    assert refresh_with(first).status_code == 401
    assert refresh_with(second).status_code == 401
    assert a.get("/me").status_code == 401  # the access token dies with the session


def test_refresh_cookie_attributes(client, user):
    user()
    r = client.post("/api/v1/auth/login", json={"email": "scholar@example.org", "password": PASSWORD})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api/v1/auth" in cookie


def test_logout_revokes_immediately(user):
    a = user()
    assert a.http.post("/api/v1/auth/logout").status_code == 200
    assert a.get("/me").status_code == 401


def test_password_reset_signs_out_every_device(user, client):
    a = user()
    assert client.post("/api/v1/auth/forgot-password", json={"email": a.email}).status_code == 202
    token = mail_token(a.email)
    new = "another long passphrase"
    assert client.post("/api/v1/auth/reset-password", json={"token": token, "password": new}).status_code == 200
    assert a.get("/me").status_code == 401
    assert client.post("/api/v1/auth/reset-password", json={"token": token, "password": new}).status_code == 400
    a.password = new
    a.login()


def test_forgot_password_is_silent_for_unknown_addresses(client):
    r = client.post("/api/v1/auth/forgot-password", json={"email": "ghost@example.org"})
    assert r.status_code == 202 and outbox() == []


def test_change_password_keeps_only_this_session(user):
    a = user()
    old = a.token
    a.login()
    body = {"current_password": "wrong", "new_password": "a brand new passphrase"}
    assert a.post("/me/password", json=body).status_code == 400
    assert a.post("/me/password", json={**body, "current_password": PASSWORD}).status_code == 200
    assert a.get("/me").status_code == 200
    a.token = old
    assert a.get("/me").status_code == 401


def enable_mfa(a: Actor) -> tuple[pyotp.TOTP, list[str]]:
    totp = pyotp.parse_uri(a.post("/me/mfa/setup").json()["otpauth_uri"])
    r = a.post("/me/mfa/enable", json={"code": totp.now()})
    assert r.status_code == 200, r.text
    return totp, r.json()["recovery_codes"]


def test_mfa_sign_in(user, client, db):
    a = user()
    totp, recovery = enable_mfa(a)
    assert db.query(User).one().mfa_secret_encrypted.find(totp.secret.encode()) == -1

    def start():
        r = client.post("/api/v1/auth/login", json={"email": a.email, "password": PASSWORD}).json()
        assert r["mfa_required"] and r["session"] is None
        return r["ticket"]

    def finish(value):
        return client.post("/api/v1/auth/login/mfa", json={"ticket": start(), "code": value})

    assert finish("000000").status_code == 401
    assert finish(totp.now()).status_code == 401  # already used to enable: codes are single-use
    assert finish(totp.at(utcnow() + timedelta(seconds=30))).status_code == 200
    assert finish(recovery[0]).status_code == 200
    assert finish(recovery[0]).status_code == 401
    assert client.get("/api/v1/me", headers={"Authorization": f"Bearer {start()}"}).status_code == 401


def test_mfa_disable_needs_password_and_code(user):
    a = user()
    _, recovery = enable_mfa(a)
    assert a.post("/me/mfa/disable", json={"password": "wrong", "code": recovery[1]}).status_code == 400
    assert a.post("/me/mfa/disable", json={"password": PASSWORD, "code": recovery[1]}).status_code == 200
    a.login()


def test_mfa_attempts_are_throttled(user, client):
    a = user()
    enable_mfa(a)
    ticket = client.post("/api/v1/auth/login", json={"email": a.email, "password": PASSWORD}).json()["ticket"]
    seen = [
        client.post("/api/v1/auth/login/mfa", json={"ticket": ticket, "code": "000000"}).status_code
        for _ in range(11)
    ]
    assert seen[-1] == 429


@pytest.mark.parametrize("token", ["", "garbage", sign_token("download", {"sub": "x"}, timedelta(minutes=1))])
def test_bad_access_tokens(client, token):
    assert client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_devices_can_be_listed_and_revoked(user):
    a = user()
    first = a.token
    a.login()
    devices = a.get("/me/sessions").json()
    assert len(devices) == 2 and sum(d["current"] for d in devices) == 1
    other = next(d for d in devices if not d["current"])
    assert user("other@example.org").call("DELETE", f"/me/sessions/{other['id']}").status_code == 404
    assert a.call("DELETE", f"/me/sessions/{other['id']}").status_code == 204
    a.token = first
    assert a.get("/me").status_code == 401


def test_optional_consents_default_off_and_keep_history(user, db):
    a = user()
    assert [c["granted"] for c in a.get("/me/consents").json()] == [False, False, False]
    for granted in (True, False, True):
        r = a.call("PUT", "/me/consents", json={"consent_type": "model_training", "granted": granted})
        assert next(c for c in r.json() if c["consent_type"] == "model_training")["granted"] is granted
    assert db.query(ConsentRecord).filter_by(consent_type="model_training").count() == 3
    r = a.call("PUT", "/me/consents", json={"consent_type": "terms_of_service", "granted": False})
    assert r.status_code == 422


def test_orcid_checksum(user):
    a = user()
    body = {"full_name": "Ada"}
    ok = a.call("PATCH", "/me", json={**body, "orcid": "https://orcid.org/0000-0002-1825-0097"})
    assert ok.json()["orcid"] == "0000-0002-1825-0097"
    assert a.call("PATCH", "/me", json={**body, "orcid": "0000-0002-1825-0098"}).status_code == 422


def test_account_email_survives_broker_outage(client, monkeypatch):
    def down(*_):
        raise ConnectionError("broker is down")

    monkeypatch.setattr(auth_service.send_email, "delay", down)
    assert client.post("/api/v1/auth/register", json=REGISTER).status_code == 202


def test_blank_optional_fields_are_accepted(client, user):
    """Browsers submit empty inputs as empty strings."""
    assert client.post("/api/v1/auth/register", json={**REGISTER, "affiliation": ""}).status_code == 202
    a = user("blank@example.org")
    r = a.call("PATCH", "/me", json={"full_name": "Ada", "affiliation": " ", "orcid": ""})
    assert r.status_code == 200 and r.json()["affiliation"] is None
    r = a.call("PATCH", "/me", json={"full_name": "Ada", "affiliation": "x" * 301})
    assert r.status_code == 422
