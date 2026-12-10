from tests.conftest import make_user
from tests.test_facebook_pages import bot_secret  # noqa: F401  (fixture)
from tests.test_handoffs import setup

API = "/api/v1"


def turn(client, bot, text, replies, sender="cust-1", page_id="1000000001", **extra):
    body = {"page_id": page_id, "sender_id": sender, "channel": "messenger", "customer": {"text": text}, "replies": replies, **extra}
    return client.post(f"{API}/conversations/turns", headers=bot, json=body)


def messages(client, headers, conversation_uuid, **params):
    return client.get(f"{API}/conversations/{conversation_uuid}/messages", headers=headers, params=params)


def test_the_bot_logs_each_turn_and_staff_read_the_chat_with_its_cost(client, superadmin):
    owner, bot = setup(client, superadmin)
    usage = {"model": "gpt-test", "input_tokens": 1200, "output_tokens": 80, "cost": "0.0015"}
    first = turn(client, bot, "watch ache?", ["Ache, ৳9,798"], intent="product_query", usage=usage)
    assert first.status_code == 201, first.text
    second = turn(client, bot, "nibo", ["Naam ar phone din"], customer_name="Rahim", customer_phone="01711111111", usage=usage)
    # a silent turn (a person has the chat): only the customer's message
    turn(client, bot, "hello?", [])

    conversation = second.json()
    assert conversation["uuid"] == first.json()["uuid"]  # one chat per customer per page
    listed = client.get(f"{API}/conversations", headers=owner).json()["items"]
    assert [c["uuid"] for c in listed] == [conversation["uuid"]]
    latest = listed[0]
    assert (latest["customer_name"], latest["last_message"], latest["page"]["name"]) == ("Rahim", "hello?", "Alpha Gadgets")
    assert (latest["input_tokens"], latest["output_tokens"], latest["cost"]) == (2400, 160, "0.003000")

    page = messages(client, owner, conversation["uuid"]).json()
    chat = list(reversed(page["items"]))  # newest first from the API
    assert [(m["role"], m["text"]) for m in chat] == [
        ("customer", "watch ache?"), ("bot", "Ache, ৳9,798"),
        ("customer", "nibo"), ("bot", "Naam ar phone din"),
        ("customer", "hello?"),
    ]
    assert chat[0]["intent"] == "product_query" and chat[0]["input_tokens"] == 0
    assert (chat[1]["model"], chat[1]["input_tokens"], chat[1]["output_tokens"], chat[1]["cost"]) == ("gpt-test", 1200, 80, "0.001500")
    assert messages(client, owner, conversation["uuid"], limit=2).json()["meta"]["totalPages"] == 3

    found = client.get(f"{API}/conversations", headers=owner, params={"search": "0171"}).json()["items"]
    assert len(found) == 1
    assert client.get(f"{API}/conversations", headers=owner, params={"search": "nobody"}).json()["items"] == []


def test_conversations_stay_inside_their_shop_and_need_permissions(client, superadmin):
    alpha_owner, alpha_bot = setup(client, superadmin)
    beta_owner, beta_bot = setup(client, superadmin, slug="beta", page_id="2000000002")
    conversation = turn(client, alpha_bot, "hi", ["Hello!"]).json()

    assert turn(client, beta_bot, "hi", ["Hello!"], page_id="1000000001").status_code == 404  # not beta's page
    assert client.get(f"{API}/conversations", headers=beta_owner).json()["items"] == []
    assert messages(client, beta_owner, conversation["uuid"]).status_code == 404
    # the bot writes chats but cannot read them back
    assert client.get(f"{API}/conversations", headers=alpha_bot).status_code == 403

    _, manager = make_user(client, alpha_owner, "Manager", "01700000002")
    assert len(client.get(f"{API}/conversations", headers=manager).json()["items"]) == 1
    _, staff = make_user(client, alpha_owner, "Staff", "01700000001")
    assert client.get(f"{API}/conversations", headers=staff).status_code == 403
    assert turn(client, staff, "hi", ["fake"]).status_code == 403
