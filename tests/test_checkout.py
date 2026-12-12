from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest

from core.base_model import utcnow
from core.config import settings
from modules.conversation import crud as conversation_crud
from tests.conftest import bearer
from tests.test_conversations import messages, turn
from tests.test_facebook_pages import bot_secret, bot_token, connect  # noqa: F401  (fixture)
from tests.test_orders import move_to, order, shop
from tests.test_payments import method, pay

API = "/api/v1"


def link(client, headers, placed):
    """The signed token from a payment link, as the customer's page reads it."""
    response = client.post(f"{API}/orders/{placed['uuid']}/payments/link", headers=headers)
    assert response.status_code == 200, response.text
    url = response.json()["url"]
    assert url.startswith("http://localhost:5173/payment/gateway?t=")
    return parse_qs(urlparse(url).query)["t"][0]


def checkout(client, token, phone="01799999999"):
    started = client.post(f"{API}/checkout/{token}/start")
    assert started.status_code == 200, started.text
    return started.json(), client.post(f"{API}/checkout/finish", json={"payment_id": started.json()["payment_id"], "phone": phone})


def test_the_customer_pays_the_due_online_and_hears_back_in_the_chat(client, superadmin, monkeypatch):
    told = []

    def fake_ai(url, json, headers, timeout):
        told.append((url, json, headers["X-Bot-Secret"]))
        return httpx.Response(200, request=httpx.Request("POST", url))

    monkeypatch.setattr(conversation_crud.httpx, "post", fake_ai)
    owner, watch, _ = shop(client, superadmin)
    connect(client, owner)
    bot = bearer(bot_token(client).json())
    placed = order(client, bot, (watch, 1)).json()  # 90 + 60 delivery
    chat = turn(client, bot, "ha", ["Order placed"], order_uuid=placed["uuid"]).json()
    token = link(client, bot, placed)  # the bot may ask for a link

    # the public page sees the amount and shop, not who the customer is
    summary = client.get(f"{API}/checkout/{token}").json()
    assert summary == {"shop": "alpha", "order_number": "#" + placed["uuid"][:8].upper(), "amount": "150.00",
                       "closed": None, "waiting_for_approval": False}

    started, finished = checkout(client, token)
    assert started["amount"] == "150.00" and started["redirect_url"] is None
    assert finished.status_code == 200, finished.text
    trx = finished.json()["transaction_id"]

    paid = client.get(f"{API}/orders/{placed['uuid']}", headers=owner).json()
    assert (paid["due"], paid["payment_status"], paid["status"]) == ("0.00", "paid", "confirmed")
    record = paid["payments"][0]
    assert (record["status"], record["method_name"], record["transaction_id"], record["phone"]) == (
        "approved", "bKash Gateway", trx, "01799999999")
    assert record["created_by"] == record["reviewed_by"] == "Page Bot"

    text = f"✅ অর্ডার {summary['order_number']} এর ৳150.00 পেমেন্ট পেয়েছি। আপনার অর্ডারটি কনফার্ম করা হয়েছে। ধন্যবাদ!"
    assert told == [("http://localhost:8001/threads/notify", {"page_id": "1000000001", "sender_id": "cust-1", "text": text},
                     settings.bot_service_secret)]
    assert messages(client, owner, chat["uuid"]).json()["items"][0]["text"] == text

    # the gateway calling back twice records it once and messages once
    again = client.post(f"{API}/checkout/finish", json={"payment_id": started["payment_id"], "phone": "01799999999"})
    assert again.json()["transaction_id"] == trx and len(told) == 1
    assert len(client.get(f"{API}/orders/{placed['uuid']}", headers=owner).json()["payments"]) == 1
    assert client.get(f"{API}/checkout/{token}").json()["closed"] == "Nothing is due on this order"
    assert client.post(f"{API}/checkout/{token}/start").json()["detail"] == "Nothing is due on this order"
    assert client.post(f"{API}/orders/{placed['uuid']}/payments/link", headers=owner).status_code == 400


def test_links_are_signed_expire_and_are_made_only_by_the_shop(client, superadmin):
    owner, watch, _ = shop(client, superadmin)
    placed = order(client, owner, (watch, 1)).json()
    other_shop, _, _ = shop(client, superadmin, slug="beta")

    # the bare order uuid is not a link, and another shop cannot make one for this order
    assert client.get(f"{API}/checkout/{placed['uuid']}").status_code == 404
    assert client.post(f"{API}/orders/{placed['uuid']}/payments/link", headers=other_shop).status_code == 404
    assert client.post(f"{API}/orders/{placed['uuid']}/payments/link").status_code == 401

    def signed(**claims):
        return jwt.encode({"aud": "payment-link", "order": placed["uuid"], **claims}, settings.jwt_secret, algorithm="HS256")

    expired = signed(exp=utcnow() - timedelta(minutes=1))
    assert client.get(f"{API}/checkout/{expired}").status_code == 410
    assert client.post(f"{API}/checkout/{expired}/start").status_code == 410
    forged = jwt.encode({"aud": "payment-link", "order": placed["uuid"], "exp": utcnow() + timedelta(hours=1)}, "x" * 40, algorithm="HS256")
    assert client.get(f"{API}/checkout/{forged}").status_code == 404

    # neither a link nor a gateway payment id can sign anyone in
    token = link(client, owner, placed)
    started = client.post(f"{API}/checkout/{token}/start").json()
    for credential in (token, started["payment_id"]):
        assert client.get(f"{API}/orders", headers={"Authorization": f"Bearer {credential}"}).status_code == 401
    assert client.post(f"{API}/checkout/finish", json={"payment_id": "not-a-token"}).status_code == 400


@pytest.mark.parametrize("status", ["send_to_delivery", "delivered"])
def test_once_the_courier_has_it_cash_on_delivery_is_the_only_way(client, superadmin, status):
    owner, watch, _ = shop(client, superadmin)
    placed = order(client, owner, (watch, 1)).json()
    move_to(client, owner, placed, "confirmed")
    token = link(client, owner, placed)  # confirmed orders can still be paid
    started = client.post(f"{API}/checkout/{token}/start").json()

    # shipped while the customer was in the gateway: the payment is refused
    move_to(client, owner, placed, "send_to_delivery")
    if status == "delivered":
        move_to(client, owner, placed, "delivered")
    reason = "This order is already with the courier. Please pay the delivery person."
    late = client.post(f"{API}/checkout/finish", json={"payment_id": started["payment_id"], "phone": "01799999999"})
    assert (late.status_code, late.json()["detail"]) == (400, reason)
    assert client.get(f"{API}/checkout/{token}").json()["closed"] == reason
    assert client.post(f"{API}/checkout/{token}/start").status_code == 400
    assert client.post(f"{API}/orders/{placed['uuid']}/payments/link", headers=owner).json()["detail"] == reason
    assert client.get(f"{API}/orders/{placed['uuid']}", headers=owner).json()["payments"] == []


def test_checkout_refuses_what_it_should(client, superadmin):
    owner, watch, _ = shop(client, superadmin)
    placed = order(client, owner, (watch, 1)).json()
    token = link(client, owner, placed)

    # a manual payment waiting for approval leaves only the rest to pay online
    assert pay(client, owner, placed, method(client, owner), "100").status_code == 201
    summary = client.get(f"{API}/checkout/{token}").json()
    assert (summary["amount"], summary["waiting_for_approval"]) == ("50.00", True)

    # the amount is fixed when checkout starts: if more got paid meanwhile, the gateway's payment is refused
    started = client.post(f"{API}/checkout/{token}/start").json()
    assert pay(client, owner, placed, method(client, owner, name="Card"), "20").status_code == 201
    late = client.post(f"{API}/checkout/finish", json={"payment_id": started["payment_id"]})
    assert late.status_code == 400 and "30.00" in late.json()["detail"]

    # staff turning the gateway method off stops online payment
    _, done = checkout(client, link(client, owner, order(client, owner, (watch, 1)).json()))
    assert done.status_code == 200
    gateway_method = next(m for m in client.get(f"{API}/payment-methods", headers=owner).json() if m["name"] == "bKash Gateway")
    client.patch(f"{API}/payment-methods/{gateway_method['uuid']}", headers=owner, json={"is_active": False})
    another = order(client, owner, (watch, 1)).json()
    assert client.post(f"{API}/orders/{another['uuid']}/payments/link", headers=owner).status_code == 400

    move_to(client, owner, placed, "cancelled")
    assert client.get(f"{API}/checkout/{token}").json()["closed"] == "This order is cancelled"
    assert client.post(f"{API}/checkout/{token}/start").json()["detail"] == "This order is cancelled"


def test_the_fake_gateway_never_runs_outside_dev(client, superadmin, monkeypatch):
    owner, watch, _ = shop(client, superadmin)
    placed = order(client, owner, (watch, 1)).json()
    token = link(client, owner, placed)
    started = client.post(f"{API}/checkout/{token}/start").json()

    monkeypatch.setattr(settings, "env", "production")
    assert client.post(f"{API}/orders/{placed['uuid']}/payments/link", headers=owner).status_code == 503
    assert client.post(f"{API}/checkout/{token}/start").status_code == 503
    assert client.post(f"{API}/checkout/finish", json={"payment_id": started["payment_id"], "phone": "01799999999"}).status_code == 503
    assert client.get(f"{API}/orders/{placed['uuid']}", headers=owner).json()["payments"] == []


def test_only_a_full_online_payment_confirms_the_order(client, superadmin):
    owner, watch, _ = shop(client, superadmin)
    placed = order(client, owner, (watch, 1)).json()  # 150
    # 100 by hand, still waiting for approval: the online 50 does not pay the order in full
    manual = pay(client, owner, placed, method(client, owner), "100").json()["payments"][0]
    _, done = checkout(client, link(client, owner, placed))
    assert done.json()["amount"] == "50.00"
    assert client.get(f"{API}/orders/{placed['uuid']}", headers=owner).json()["status"] == "placed"

    # paid in full once staff approve it; that confirmation stays with staff
    client.post(f"{API}/orders/{placed['uuid']}/payments/{manual['uuid']}/approve", headers=owner)
    assert client.get(f"{API}/orders/{placed['uuid']}", headers=owner).json()["status"] == "placed"
