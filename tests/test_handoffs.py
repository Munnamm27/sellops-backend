from sqlmodel import Session

from core.database import engine
from modules.role import crud as role_crud
from tests.conftest import bearer, make_user, role_uuid
from tests.test_facebook_pages import bot_secret, bot_token, connect  # noqa: F401  (fixture)
from tests.test_orders import shop

API = "/api/v1"


def setup(client, superadmin, slug="alpha", page_id="1000000001"):
    owner, _, _ = shop(client, superadmin, slug=slug)
    connect(client, owner, page_id=page_id)
    return owner, bearer(bot_token(client, page_id=page_id).json())


def hand_off(client, bot, sender="cust-1", page_id="1000000001", reason="wants a person"):
    body = {"page_id": page_id, "sender_id": sender, "reason": reason, "last_message": "manush chai"}
    return client.post(f"{API}/handoffs", headers=bot, json=body)


def open_for(client, headers, sender="cust-1"):
    return client.get(f"{API}/handoffs", headers=headers, params={"sender_id": sender}).json()["items"]


def test_the_bot_hands_a_chat_over_and_staff_give_it_back(client, superadmin):
    owner, bot = setup(client, superadmin)
    first = hand_off(client, bot)
    assert first.status_code == 201, first.text
    assert first.json()["status"] == "open" and first.json()["page"]["name"] == "Alpha Gadgets"
    # asking again while open changes nothing
    assert hand_off(client, bot, reason="again").json()["uuid"] == first.json()["uuid"]
    assert [h["uuid"] for h in open_for(client, bot)] == [first.json()["uuid"]]

    _, staff = make_user(client, owner, "Staff", "01700000001")
    resolved = client.post(f"{API}/handoffs/{first.json()['uuid']}/resolve", headers=staff).json()
    assert resolved["status"] == "resolved" and resolved["resolved_by"] == "Staff"
    assert open_for(client, bot) == []

    # the next request opens a new one
    assert hand_off(client, bot).json()["uuid"] != first.json()["uuid"]
    everything = client.get(f"{API}/handoffs", headers=owner, params={"status": "all"}).json()
    assert everything["meta"]["totalItems"] == 2


def test_handoffs_stay_inside_their_shop_and_need_permissions(client, superadmin):
    alpha_owner, alpha_bot = setup(client, superadmin)
    beta_owner, beta_bot = setup(client, superadmin, slug="beta", page_id="2000000002")
    handoff = hand_off(client, alpha_bot).json()

    assert hand_off(client, beta_bot, page_id="1000000001").status_code == 404  # not beta's page
    assert client.get(f"{API}/handoffs", headers=beta_owner).json()["items"] == []
    assert client.post(f"{API}/handoffs/{handoff['uuid']}/resolve", headers=beta_owner).status_code == 404
    assert client.post(f"{API}/handoffs/{handoff['uuid']}/resolve", headers=alpha_bot).status_code == 403

    _, delivery = make_user(client, alpha_owner, "Delivery Man", "01700000003")
    assert client.get(f"{API}/handoffs", headers=delivery).status_code == 403


def test_bot_roles_regain_what_the_agent_needs_on_startup(client, superadmin):
    owner, _ = setup(client, superadmin)
    bot_role = role_uuid(client, owner, "Page Bot")
    trimmed = client.put(f"{API}/roles/{bot_role}/permissions", headers=owner, json={"permissions": ["product.view"]})
    assert trimmed.status_code == 200, trimmed.text

    with Session(engine) as session:
        role_crud.sync_permissions(session)
    roles = {r["name"]: r for r in client.get(f"{API}/roles", headers=owner).json()}
    assert {"order.create", "handoff.create"} <= set(roles["Page Bot"]["permissions"])
