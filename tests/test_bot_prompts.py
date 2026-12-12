from tests.conftest import make_user
from tests.test_facebook_pages import bot_secret, bot_token, connect  # noqa: F401  (fixture)
from tests.test_facebook_pages import setup

API = "/api/v1/bot-prompts"


def prompts(client, headers):
    response = client.get(API, headers=headers)
    assert response.status_code == 200, response.text
    return {p["key"]: p for p in response.json()}


def test_each_shop_can_replace_a_default_prompt_and_only_its_own_bot_sees_it(client, superadmin):
    alpha_owner, alpha_bot = setup(client, superadmin)
    _, beta_bot = setup(client, superadmin, slug="beta", page_id="2000000002")
    default = prompts(client, alpha_bot)["reply"]
    assert not default["custom"] and default["text"].startswith("You are a friendly customer support assistant")
    assert {"router.classify", "products.answer", "order.extract", "order.ask", "orders.answer"} <= set(prompts(client, alpha_bot))

    changed = client.put(f"{API}/reply", headers=alpha_owner, json={"text": "You are Alpha's friendly helper."})
    assert changed.status_code == 200, changed.text
    assert prompts(client, alpha_bot)["reply"]["text"] == "You are Alpha's friendly helper."
    assert prompts(client, beta_bot)["reply"]["text"] == default["text"]  # other shops keep the default

    client.put(f"{API}/reply", headers=alpha_owner, json={"text": "Second version."})
    assert prompts(client, alpha_bot)["reply"]["text"] == "Second version."
    reset = client.delete(f"{API}/reply", headers=alpha_owner)
    assert reset.status_code == 200 and prompts(client, alpha_bot)["reply"] == default


def test_a_prompt_must_keep_the_placeholders_the_agent_fills_in(client, superadmin):
    owner, _ = setup(client, superadmin)
    ask = prompts(client, owner)["order.ask"]["text"]
    assert client.put(f"{API}/order.ask", headers=owner, json={"text": "Ask nicely."}).status_code == 422
    assert client.put(f"{API}/order.ask", headers=owner, json={"text": "Ask {missing} {"}).status_code == 422
    kept = client.put(f"{API}/order.ask", headers=owner, json={"text": "Ask for {missing}, in JSON {{like this}}."})
    assert kept.status_code == 200, kept.text
    assert prompts(client, owner)["order.ask"]["text"] != ask
    assert client.put(f"{API}/nope", headers=owner, json={"text": "x"}).status_code == 404


def test_the_bot_reads_prompts_but_cannot_change_them(client, superadmin):
    owner, bot = setup(client, superadmin)
    assert client.put(f"{API}/reply", headers=bot, json={"text": "hacked"}).status_code == 403
    _, staff = make_user(client, owner, "Staff", "01700000001")
    assert client.get(API, headers=staff).status_code == 403
