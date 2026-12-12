from tests.conftest import make_user
from tests.test_facebook_pages import bot_secret, bot_token, connect  # noqa: F401  (fixture)
from tests.test_facebook_pages import setup

API = "/api/v1/faqs"
DELIVERY = {"question": "Delivery koto din lage?", "answer": "Dhaka-y 1-2 din, Dhakar baire 3-5 din."}


def test_staff_keep_the_faq_and_the_bot_reads_only_its_own_shops(client, superadmin):
    owner, bot = setup(client, superadmin)
    beta_owner, beta_bot = setup(client, superadmin, slug="beta", page_id="2000000002")

    added = client.post(API, headers=owner, json=DELIVERY)
    assert added.status_code == 201, added.text
    faq = added.json()
    assert [f["question"] for f in client.get(API, headers=bot).json()] == ["Delivery koto din lage?"]
    assert client.get(API, headers=beta_bot).json() == []

    edited = client.put(f"{API}/{faq['uuid']}", headers=owner, json={**DELIVERY, "answer": "Sob jaygay 2-4 din."})
    assert edited.status_code == 200 and edited.json()["answer"] == "Sob jaygay 2-4 din."
    assert client.put(f"{API}/{faq['uuid']}", headers=beta_owner, json=DELIVERY).status_code == 404
    assert client.delete(f"{API}/{faq['uuid']}", headers=beta_owner).status_code == 404

    assert client.delete(f"{API}/{faq['uuid']}", headers=owner).status_code == 200
    assert client.get(API, headers=bot).json() == []


def test_who_may_change_the_faq_and_what_it_accepts(client, superadmin):
    owner, bot = setup(client, superadmin)
    assert client.post(API, headers=bot, json=DELIVERY).status_code == 403  # the bot only reads
    _, staff = make_user(client, owner, "Staff", "01700000001")
    assert client.get(API, headers=staff).status_code == 200
    assert client.post(API, headers=staff, json=DELIVERY).status_code == 403
    _, manager = make_user(client, owner, "Manager", "01700000002")
    assert client.post(API, headers=manager, json=DELIVERY).status_code == 201
    assert client.post(API, headers=owner, json={"question": "  ", "answer": "x"}).status_code == 422


def test_the_faq_prompt_is_a_default_prompt_and_the_router_knows_the_faq_intent(client, superadmin):
    owner, bot = setup(client, superadmin)
    prompts = {p["key"]: p["text"] for p in client.get("/api/v1/bot-prompts", headers=bot).json()}
    assert prompts["faq.answer"].startswith("You are a friendly customer support assistant") and "shop's FAQ" in prompts["faq.answer"]
    assert "- faq:" in prompts["router.classify"]
