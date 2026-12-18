"""Сквозные HTTP-тесты: запрос -> роутер -> сценарий -> фейковое хранилище -> ответ."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from app.domain.value_objects import Role
from tests.api.conftest import PASSWORD
from tests.fakes import NOW

ADMIN = "admin@example.com"
CLIENT = "client@example.com"


def money(value: str) -> Decimal:
    return Decimal(value)


def assert_error(response, status: int, code: str) -> dict:
    assert response.status_code == status, response.text
    body = response.json()
    assert body["code"] == code and isinstance(body["message"], str) and body["message"]
    return body


# ---------- служебное ----------
def test_openapi_schema_builds(api):
    response = api.client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    for path in ("/auth/register", "/auth/login", "/campaigns", "/promo-codes/{code}/redeem"):
        assert path in paths


# ---------- аутентификация ----------
def test_register_login_me_flow(api):
    response = api.client.post("/auth/register", json={"email": "new@example.com", "password": PASSWORD})
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "new@example.com" and body["role"] == "client"
    assert "password" not in body and "password_hash" not in body

    login = api.client.post("/auth/login", data={"username": "new@example.com", "password": PASSWORD})
    assert login.status_code == 200 and login.json()["token_type"] == "bearer"

    me = api.client.get("/auth/me", headers=api.headers("new@example.com"))
    assert me.status_code == 200 and me.json()["email"] == "new@example.com"


def test_register_ignores_role_in_request(api):
    response = api.client.post(
        "/auth/register", json={"email": "sneaky@example.com", "password": PASSWORD, "role": "admin"}
    )
    assert response.status_code == 201 and response.json()["role"] == "client"


def test_register_duplicate_email(api):
    payload = {"email": "dup@example.com", "password": PASSWORD}
    assert api.client.post("/auth/register", json=payload).status_code == 201
    assert_error(api.client.post("/auth/register", json=payload), 409, "email_already_exists")


def test_register_validation_error_has_unified_format(api):
    response = api.client.post("/auth/register", json={"email": "not-an-email", "password": "123"})
    body = assert_error(response, 422, "validation_error")
    fields = {item["field"] for item in body["details"]}
    assert {"body.email", "body.password"} <= fields


def test_login_wrong_password(api):
    api.make_user(CLIENT)
    response = api.client.post("/auth/login", data={"username": CLIENT, "password": "WrongPassword1"})
    assert_error(response, 401, "invalid_credentials")


def test_protected_endpoint_without_token(api):
    assert_error(api.client.get("/campaigns"), 401, "unauthorized")


def test_protected_endpoint_with_bad_token(api):
    response = api.client.get("/campaigns", headers={"Authorization": "Bearer garbage"})
    assert_error(response, 401, "invalid_credentials")


# ---------- права доступа ----------
def test_client_cannot_use_admin_endpoints(api):
    api.make_user(CLIENT)
    headers = api.headers(CLIENT)
    body = {"name": "X", "discount_type": "percent", "discount_value": "10"}
    assert_error(api.client.post("/campaigns", json=body, headers=headers), 403, "forbidden")
    assert_error(api.client.get("/campaigns", headers=headers), 403, "forbidden")
    assert_error(api.client.get("/promo-codes?campaign_id=1", headers=headers), 403, "forbidden")
    assert_error(api.client.post("/promo-codes/1/revoke", headers=headers), 403, "forbidden")


def test_admin_cannot_touch_foreign_campaign(api):
    api.make_user(ADMIN, Role.ADMIN)
    api.make_user("other@example.com", Role.ADMIN)
    campaign = api.create_campaign(ADMIN)
    other = api.headers("other@example.com")

    for response in (
        api.client.post(f"/campaigns/{campaign['id']}/codes", json={"count": 1}, headers=other),
        api.client.get(f"/campaigns/{campaign['id']}/stats", headers=other),
        api.client.get(f"/promo-codes?campaign_id={campaign['id']}", headers=other),
    ):
        assert_error(response, 403, "campaign_access_denied")
    assert_error(api.client.get("/campaigns/999/stats", headers=other), 404, "campaign_not_found")


# ---------- кампании и коды ----------
def test_campaign_validation(api):
    api.make_user(ADMIN, Role.ADMIN)
    headers = api.headers(ADMIN)
    bad = {"name": "X", "discount_type": "percent", "discount_value": "150"}
    assert_error(api.client.post("/campaigns", json=bad, headers=headers), 422, "invalid_parameters")
    naive_date = {"name": "X", "discount_type": "fixed", "discount_value": "5", "valid_until": "2030-01-01T00:00:00"}
    assert_error(api.client.post("/campaigns", json=naive_date, headers=headers), 422, "validation_error")


def test_campaign_codes_and_listing(api):
    api.make_user(ADMIN, Role.ADMIN)
    campaign = api.create_campaign(ADMIN, max_activations=3, min_order_amount="100")
    assert campaign["owner_id"] and money(campaign["discount_value"]) == 10

    codes = api.generate_codes(ADMIN, campaign["id"], count=5)
    assert len(codes) == 5 and len({c["code"] for c in codes}) == 5
    assert all(c["status"] == "active" and c["max_activations"] == 3 for c in codes)

    listed = api.client.get(f"/promo-codes?campaign_id={campaign['id']}&limit=2", headers=api.headers(ADMIN))
    assert listed.status_code == 200 and len(listed.json()) == 2
    mine = api.client.get("/campaigns", headers=api.headers(ADMIN))
    assert [c["id"] for c in mine.json()] == [campaign["id"]]


# ---------- активация ----------
def test_validate_and_redeem_full_flow(api):
    api.make_user(ADMIN, Role.ADMIN)
    api.make_user(CLIENT)
    campaign = api.create_campaign(ADMIN, max_activations=1)
    code = api.generate_codes(ADMIN, campaign["id"])[0]["code"]
    client_headers = api.headers(CLIENT)

    check = api.client.get(f"/promo-codes/{code}?amount=1000", headers=client_headers)
    assert check.status_code == 200
    assert money(check.json()["discount_amount"]) == 100 and money(check.json()["final_amount"]) == 900

    redeem = api.client.post(
        f"/promo-codes/{code}/redeem", json={"order_id": "order-1", "amount": "1000"}, headers=client_headers
    )
    assert redeem.status_code == 200, redeem.text
    body = redeem.json()
    assert money(body["discount_amount"]) == 100 and money(body["final_amount"]) == 900
    assert body["usage_count"] == 1 and body["code_status"] == "exhausted"

    again = api.client.post(
        f"/promo-codes/{code}/redeem", json={"order_id": "order-2", "amount": "500"}, headers=client_headers
    )
    assert_error(again, 409, "usage_limit_exceeded")

    stats = api.client.get(f"/campaigns/{campaign['id']}/stats", headers=api.headers(ADMIN)).json()
    assert stats["total_redemptions"] == 1 and money(stats["total_discount_amount"]) == 100
    assert stats["codes_by_status"]["exhausted"] == 1
    assert stats["top_codes"][0] == {"code": code, "usage_count": 1}


def test_redeem_same_order_twice(api):
    api.make_user(ADMIN, Role.ADMIN)
    api.make_user(CLIENT)
    code = api.generate_codes(ADMIN, api.create_campaign(ADMIN)["id"])[0]["code"]
    url, body = f"/promo-codes/{code}/redeem", {"order_id": "o-1", "amount": "100"}
    assert api.client.post(url, json=body, headers=api.headers(CLIENT)).status_code == 200
    assert_error(api.client.post(url, json=body, headers=api.headers(CLIENT)), 409, "order_already_redeemed")


def test_redeem_expired_code_returns_410(api):
    api.make_user(ADMIN, Role.ADMIN)
    api.make_user(CLIENT)
    campaign = api.create_campaign(
        ADMIN,
        valid_from=(NOW - timedelta(days=2)).isoformat(),
        valid_until=(NOW - timedelta(days=1)).isoformat(),
    )
    code = api.generate_codes(ADMIN, campaign["id"])[0]["code"]
    response = api.client.post(
        f"/promo-codes/{code}/redeem", json={"order_id": "o-1", "amount": "100"}, headers=api.headers(CLIENT)
    )
    assert_error(response, 410, "code_expired")


def test_redeem_min_order_amount(api):
    api.make_user(ADMIN, Role.ADMIN)
    api.make_user(CLIENT)
    code = api.generate_codes(ADMIN, api.create_campaign(ADMIN, min_order_amount="500")["id"])[0]["code"]
    response = api.client.post(
        f"/promo-codes/{code}/redeem", json={"order_id": "o-1", "amount": "499.99"}, headers=api.headers(CLIENT)
    )
    assert_error(response, 422, "min_order_amount_not_met")


def test_redeem_request_validation(api):
    api.make_user(CLIENT)
    headers = api.headers(CLIENT)
    for body in ({"order_id": "o-1", "amount": "abc"}, {"order_id": "o-1", "amount": "0"}, {"amount": "10"}):
        assert_error(api.client.post("/promo-codes/ANY/redeem", json=body, headers=headers), 422, "validation_error")


def test_unknown_code_returns_404(api):
    api.make_user(CLIENT)
    headers = api.headers(CLIENT)
    assert_error(api.client.get("/promo-codes/NOPE", headers=headers), 404, "code_not_found")
    response = api.client.post("/promo-codes/NOPE/redeem", json={"order_id": "o", "amount": "10"}, headers=headers)
    assert_error(response, 404, "code_not_found")


# ---------- отзыв ----------
def test_revoke_flow(api):
    api.make_user(ADMIN, Role.ADMIN)
    api.make_user(CLIENT)
    code = api.generate_codes(ADMIN, api.create_campaign(ADMIN)["id"])[0]
    admin_headers = api.headers(ADMIN)

    revoked = api.client.post(f"/promo-codes/{code['id']}/revoke", headers=admin_headers)
    assert revoked.status_code == 200 and revoked.json()["status"] == "revoked"

    redeem = api.client.post(
        f"/promo-codes/{code['code']}/redeem", json={"order_id": "o-1", "amount": "100"}, headers=api.headers(CLIENT)
    )
    assert_error(redeem, 410, "code_revoked")
    assert_error(api.client.post(f"/promo-codes/{code['id']}/revoke", headers=admin_headers), 409, "code_already_revoked")
    assert_error(api.client.post("/promo-codes/999/revoke", headers=admin_headers), 404, "code_not_found")


