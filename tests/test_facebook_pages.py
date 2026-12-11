import pytest

from core.config import settings
from tests.conftest import bearer, login, make_user
from tests.test_orders import order, shop

API = "/api/v1"
SECRET = "s" * 40


@pytest.fixture(autouse=True)
def bot_secret(monkeypatch):
    monkeypatch.setattr(settings, "bot_service_secret", SECRET)


def setup(client, superadmin, slug="alpha", page_id="1000000001"):
    """A shop with a connected page; returns the owner's and the page bot's auth headers."""
    owner, _, _ = shop(client, superadmin, slug=slug)
    connect(client, owner, page_id=page_id)
    return owner, bearer(bot_token(client, page_id=page_id).json())


def connect(client, headers, page_id="1000000001", name="Alpha Gadgets"):
    return client.post(f"{API}/facebook-pages", headers=headers, json={"page_id": page_id, "name": name})


def bot_token(client, page_id="1000000001", secret=SECRET):
    return client.post(f"{API}/auth/bot-token", headers={"X-Bot-Secret": secret}, json={"page_id": page_id})


def test_connecting_a_page_makes_one_bot_user_per_organization(client, superadmin):
    owner, _, _ = shop(client, superadmin)
    assert connect(client, owner).status_code == 201
    assert connect(client, owner, page_id="1000000002", name="Alpha Outlet").status_code == 201
    pages = client.get(f"{API}/facebook-pages", headers=owner).json()
    assert [p["name"] for p in pages] == ["Alpha Gadgets", "Alpha Outlet"]

    users = client.get(f"{API}/users", headers=owner).json()["items"]
    bots = [u for u in users if u["name"] == "Page Bot"]
    assert len(bots) == 1
    roles = {r["name"]: r for r in client.get(f"{API}/roles", headers=owner).json()}
    assert set(roles["Page Bot"]["permissions"]) == {
        "organization.view", "category.view", "product.view", "stock.view", "order.view", "order.create",
        "conversation.create", "bot_prompt.view", "faq.view",
    }

    # a page belongs to one organization only
    other_owner, _, _ = shop(client, superadmin, slug="beta")
    assert connect(client, other_owner).status_code == 409


def test_the_agent_acts_as_the_bot_with_only_the_bot_permissions(client, superadmin):
    owner, watch, _ = shop(client, superadmin)
    connect(client, owner)

    assert bot_token(client, secret="wrong" * 8).status_code == 401
    assert client.post(f"{API}/auth/bot-token", json={"page_id": "1000000001"}).status_code == 401
    assert bot_token(client, page_id="9999999999").status_code == 404
    bot = bearer(bot_token(client).json())

    assert client.get(f"{API}/products", headers=bot).status_code == 200
    placed = order(client, bot, (watch, 1))
    assert placed.status_code == 201, placed.text
    assert placed.json()["created_by"] == "Page Bot"
    # the bot can take orders, never move money or change the shop
    assert client.post(f"{API}/orders/{placed.json()['uuid']}/confirm", headers=bot).status_code == 403
    assert client.post(f"{API}/products", headers=bot, json={"name": "x"}).status_code == 403
    assert client.get(f"{API}/facebook-pages", headers=bot).status_code == 403


def test_no_bot_token_once_the_page_is_gone_or_the_service_has_no_secret(client, superadmin, monkeypatch):
    owner, _, _ = shop(client, superadmin)
    page = connect(client, owner).json()
    assert bot_token(client).status_code == 200

    assert client.delete(f"{API}/facebook-pages/{page['uuid']}", headers=owner).status_code == 200
    assert bot_token(client).status_code == 404

    monkeypatch.setattr(settings, "bot_service_secret", None)
    assert bot_token(client, secret="").status_code == 401


def test_bot_users_cannot_sign_in_with_a_password(client, superadmin):
    owner, _, _ = shop(client, superadmin)
    connect(client, owner)
    users = client.get(f"{API}/users", headers=owner).json()["items"]
    bot = next(u for u in users if u["name"] == "Page Bot")
    # even if an owner sets the bot's password, the password route stays closed to it
    response = client.patch(f"{API}/users/{bot['uuid']}", headers=owner, json={"password": "known-password"})
    assert response.status_code == 200, response.text
    login_as_bot = {"identifier": bot["email"], "password": "known-password"}
    assert client.post(f"{API}/auth/login", json=login_as_bot).status_code == 401


def test_only_permitted_staff_manage_pages(client, superadmin):
    owner, _, _ = shop(client, superadmin)
    _, staff = make_user(client, owner, "Staff", "01700000001")
    _, manager = make_user(client, owner, "Manager", "01700000002")
    assert connect(client, staff).status_code == 403
    assert connect(client, manager).status_code == 403
    connect(client, owner)
    assert client.get(f"{API}/facebook-pages", headers=manager).status_code == 200


def test_orders_record_how_the_customer_pays(client, superadmin):
    owner, watch, _ = shop(client, superadmin)
    assert order(client, owner, (watch, 1)).json()["payment_mode"] == "cod"
    body = {
        "customer_name": "Rahim", "customer_phone": "01711111111", "district": "Dhaka", "thana": "Dhanmondi",
        "address": "House 1, Road 2", "payment_mode": "pay_now",
        "items": [{"variant_uuid": watch["variants"][0]["uuid"], "quantity": 1}],
    }
    assert client.post(f"{API}/orders", headers=owner, json=body).json()["payment_mode"] == "pay_now"
    body["payment_mode"] = "cheque"
    assert client.post(f"{API}/orders", headers=owner, json=body).status_code == 422
