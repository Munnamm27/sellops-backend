from datetime import datetime, timedelta, timezone

from tests.conftest import bearer, make_user
from tests.test_facebook_pages import bot_secret, bot_token, connect  # noqa: F401  (fixture)
from tests.test_facebook_pages import setup
from tests.test_orders import order, shop

API = "/api/v1"


def turn(client, bot, text, replies, sender="cust-1", page_id="1000000001", **extra):
    body = {"page_id": page_id, "sender_id": sender, "channel": "messenger", "customer": {"text": text}, "replies": replies, **extra}
    return client.post(f"{API}/conversations/turns", headers=bot, json=body)


def messages(client, headers, conversation_uuid, **params):
    return client.get(f"{API}/conversations/{conversation_uuid}/messages", headers=headers, params=params)


def test_the_bot_logs_each_turn_and_staff_read_the_chat_with_its_cost(client, superadmin):
    owner, bot = setup(client, superadmin)
    usage = {"model": "gpt-test", "input_tokens": 1200, "output_tokens": 80, "cost": "0.0015"}
    first = turn(client, bot, "watch ache?", ["Ache, ৳9,798"], intent="product_query", usage=usage, profile_name="Rahim Uddin")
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
    # the Facebook name is kept when later turns don't send it; no order placed yet
    assert (latest["profile_name"], latest["has_order"]) == ("Rahim Uddin", False)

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
    assert len(client.get(f"{API}/conversations", headers=owner, params={"search": "uddin"}).json()["items"]) == 1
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


def stats(client, headers, date_from, date_to):
    return client.get(f"{API}/conversations/stats", headers=headers, params={"date_from": date_from, "date_to": date_to})


def test_scorecard_counts_chats_and_the_ones_the_ai_turned_into_orders(client, superadmin):
    owner, watch, _ = shop(client, superadmin)
    connect(client, owner)
    bot = bearer(bot_token(client).json())
    placed = order(client, bot, (watch, 1)).json()
    assert placed["by_ai"] is True

    turn(client, bot, "watch nibo", ["Naam din"], sender="rahim")
    assert turn(client, bot, "ha", ["Order placed"], sender="rahim", order_uuid=placed["uuid"]).status_code == 201
    turn(client, bot, "hi", ["Hello!"], sender="karim")
    assert turn(client, bot, "ha", ["x"], sender="karim", order_uuid="00000000-0000-0000-0000-000000000000").status_code == 404

    now = datetime.now(timezone.utc)
    today = stats(client, owner, (now - timedelta(hours=1)).isoformat(), (now + timedelta(hours=1)).isoformat())
    assert today.json() == {"conversations": 2, "converted": 1, "orders": 1}
    yesterday = stats(client, owner, (now - timedelta(days=2)).isoformat(), (now - timedelta(days=1)).isoformat())
    assert yesterday.json() == {"conversations": 0, "converted": 0, "orders": 0}

    # the thread shows which reply placed the order
    rahim = client.get(f"{API}/conversations", headers=owner, params={"search": "rahim"}).json()["items"][0]
    assert messages(client, owner, rahim["uuid"]).json()["items"][0]["order_uuid"] == placed["uuid"]
    listed = {c["sender_id"]: c["has_order"] for c in client.get(f"{API}/conversations", headers=owner).json()["items"]}
    assert listed == {"rahim": True, "karim": False}

    assert stats(client, owner, "2026-12-01T00:00:00", "2026-12-02T00:00:00").status_code == 422  # no timezone
    assert stats(client, owner, now.isoformat(), (now - timedelta(days=1)).isoformat()).status_code == 422
    assert stats(client, bot, now.isoformat(), (now + timedelta(days=1)).isoformat()).status_code == 403


def test_product_photos_sent_with_a_reply_are_saved_and_the_test_chat_can_upload_one(client, superadmin, monkeypatch):
    from core import storage
    from tests.test_images import FakeBucket, jpeg
    from tests.test_products import make_product

    monkeypatch.setattr(storage, "is_configured", lambda: True)
    monkeypatch.setattr(storage, "_client", lambda bucket=FakeBucket(): bucket)
    owner, bot = setup(client, superadmin)
    beta_owner, _ = setup(client, superadmin, slug="beta", page_id="2000000002")

    def photo_of(headers):
        product = make_product(client, headers)
        return client.put(f"{API}/products/{product['uuid']}/image", headers=headers, files={"file": ("p.jpg", jpeg())}).json()["image"]

    ours, theirs = photo_of(owner), photo_of(beta_owner)
    saved = turn(client, bot, "watch ache?", ["Ache!"], reply_images=[ours, theirs, "made-up.png"])
    assert saved.status_code == 201, saved.text
    chat = list(reversed(messages(client, owner, saved.json()["uuid"]).json()["items"]))
    # another shop's photo and unknown names are dropped; the link is made when the chat is read
    assert [(m["role"], m["text"], m["image_url"]) for m in chat] == [
        ("customer", "watch ache?", None), ("bot", "Ache!", None), ("bot", None, f"https://bucket.test/{ours}?signed"),
    ]

    uploaded = client.post(f"{API}/conversations/photos", headers=owner, files={"file": ("me.jpg", jpeg())})
    assert uploaded.status_code == 201, uploaded.text
    assert uploaded.json()["image_url"].startswith("https://bucket.test/")
    assert client.post(f"{API}/conversations/photos", headers=owner, files={"file": ("x.png", b"not an image")}).status_code == 422
    _, staff = make_user(client, owner, "Staff", "01700000001")
    assert client.post(f"{API}/conversations/photos", headers=staff, files={"file": ("me.jpg", jpeg())}).status_code == 403


def test_voice_notes_are_saved_as_their_transcript_and_the_test_chat_can_upload_one(client, superadmin, monkeypatch):
    from core import storage
    from tests.test_images import FakeBucket

    bucket = FakeBucket()
    monkeypatch.setattr(storage, "is_configured", lambda: True)
    monkeypatch.setattr(storage, "_client", lambda: bucket)
    owner, bot = setup(client, superadmin)

    saved = turn(client, bot, "power bank ache?", ["Ache!"], customer={"text": "power bank ache?", "voice": True})
    assert saved.status_code == 201, saved.text
    typed = turn(client, bot, "dam koto?", ["৳3,800"])
    chat = list(reversed(messages(client, owner, typed.json()["uuid"]).json()["items"]))
    assert [(m["role"], m["text"], m["voice"]) for m in chat] == [
        ("customer", "power bank ache?", True), ("bot", "Ache!", False), ("customer", "dam koto?", False), ("bot", "৳3,800", False),
    ]

    webm = b"\x1aE\xdf\xa3" + b"\x00" * 100  # what Chrome's recorder makes
    uploaded = client.post(f"{API}/conversations/voice", headers=owner, files={"file": ("voice.webm", webm)})
    assert uploaded.status_code == 201, uploaded.text
    assert uploaded.json()["audio_url"].endswith(".webm?signed") and list(bucket.files.values()) == [webm]
    mp4 = b"\x00\x00\x00\x1cftypM4A " + b"\x00" * 100  # Safari's
    assert client.post(f"{API}/conversations/voice", headers=owner, files={"file": ("voice.m4a", mp4)}).json()["audio_url"].endswith(".m4a?signed")
    assert client.post(f"{API}/conversations/voice", headers=owner, files={"file": ("x.webm", b"<script>")}).status_code == 422
    too_big = webm + b"\x00" * storage.MAX_AUDIO_BYTES
    assert client.post(f"{API}/conversations/voice", headers=owner, files={"file": ("x.webm", too_big)}).status_code == 413
    _, staff = make_user(client, owner, "Staff", "01700000001")
    assert client.post(f"{API}/conversations/voice", headers=staff, files={"file": ("voice.webm", webm)}).status_code == 403


def test_deleting_a_chat_hides_it_and_makes_the_ai_forget_but_erases_nothing(client, superadmin, monkeypatch):
    import httpx
    from sqlmodel import Session, select

    from core.config import settings
    from core.database import engine

    from modules.conversation import crud
    from modules.conversation.models import Conversation, ConversationMessage

    owner, bot = setup(client, superadmin)
    chat = turn(client, bot, "watch ache?", ["Ache"]).json()
    told = []
    ai_up = True

    def fake_ai(url, json, headers, timeout):
        told.append((url, json, headers["X-Bot-Secret"]))
        return httpx.Response(200 if ai_up else 503, request=httpx.Request("POST", url))

    monkeypatch.setattr(crud.httpx, "post", fake_ai)
    _, manager = make_user(client, owner, "Manager", "01700000002")
    assert client.delete(f"{API}/conversations/{chat['uuid']}", headers=manager).status_code == 403  # owners only by default

    # the AI can't be reached: nothing is deleted, staff are told to try again
    ai_up = False
    assert client.delete(f"{API}/conversations/{chat['uuid']}", headers=owner).status_code == 502
    assert len(client.get(f"{API}/conversations", headers=owner).json()["items"]) == 1

    ai_up = True
    assert client.delete(f"{API}/conversations/{chat['uuid']}", headers=owner).status_code == 200
    assert told[-1] == ("http://localhost:8001/threads/forget", {"page_id": "1000000001", "sender_id": "cust-1"}, settings.bot_service_secret)
    assert client.get(f"{API}/conversations", headers=owner).json()["items"] == []
    assert messages(client, owner, chat["uuid"]).status_code == 404
    assert client.delete(f"{API}/conversations/{chat['uuid']}", headers=owner).status_code == 404

    # soft-deleted, not erased
    with Session(engine) as session:
        row = session.exec(select(Conversation).where(Conversation.uuid == chat["uuid"])).one()
        kept = session.exec(select(ConversationMessage).where(ConversationMessage.conversation_id == row.id)).all()
        assert row.deleted_at is not None and len(kept) == 2 and all(m.deleted_at for m in kept)
    # the customer writing again starts a new chat
    again = turn(client, bot, "hello", ["Hi!"]).json()
    assert again["uuid"] != chat["uuid"] and again["last_message"] == "Hi!"
