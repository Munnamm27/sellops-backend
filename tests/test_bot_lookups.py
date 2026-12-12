"""The lookups the AI agent uses: products by photo or description, orders by phone or number."""

import io

from PIL import Image

from core import embeddings, storage
from tests.conftest import make_org
from tests.test_images import FakeBucket
from tests.test_orders import order, shop
from tests.test_products import make_product

API = "/api/v1"
RED, BLUE = (220, 30, 30), (30, 30, 220)


def photo(colour):
    out = io.BytesIO()
    Image.new("RGB", (300, 300), colour).save(out, "JPEG")
    return out.getvalue()


def axis(index):
    return [1.0 if i == index else 0.0 for i in range(embeddings.DIMENSIONS)]


def fake_clip(data):
    """Red photos point one way, blue ones another, like CLIP would keep them apart."""
    red, green, blue = Image.open(io.BytesIO(data)).convert("RGB").getpixel((0, 0))
    if max(red, green, blue) - min(red, green, blue) < 30:
        return axis(2)  # grey: page clutter, like no product at all
    return axis(0) if red > blue else axis(1)


def catalogue(client, superadmin, monkeypatch, slug="alpha"):
    monkeypatch.setattr(storage, "is_configured", lambda: True)
    monkeypatch.setattr(storage, "_client", lambda: FakeBucket())
    monkeypatch.setattr(embeddings, "embed_image", fake_clip)
    monkeypatch.setattr(embeddings, "embed_text", lambda text: axis(0) if "red" in text else axis(1))
    _, owner = make_org(client, superadmin, slug)
    products = {}
    for name, colour in (("Red Watch", RED), ("Blue Cable", BLUE)):
        product = make_product(client, owner, name=name)
        client.put(f"{API}/products/{product['uuid']}/image", headers=owner, files={"file": ("p.jpg", photo(colour))})
        products[name] = product
    make_product(client, owner, name="No Photo")
    return owner, products


def search_image(client, headers, data, **params):
    return client.post(f"{API}/products/search/image", headers=headers, params=params, files={"file": ("c.jpg", data)})


def test_a_customer_photo_finds_the_closest_products(client, superadmin, monkeypatch):
    owner, _ = catalogue(client, superadmin, monkeypatch)
    matches = search_image(client, owner, photo(RED)).json()
    assert [(m["product"]["name"], m["similarity"]) for m in matches] == [("Red Watch", 1.0), ("Blue Cable", 0.0)]
    assert matches[0]["product"]["variants"][0]["discounted_price"]
    assert len(search_image(client, owner, photo(BLUE), limit=1).json()) == 1
    assert search_image(client, owner, b"not an image").status_code == 422


def test_a_tall_screenshot_finds_the_product_below_the_caption(client, superadmin, monkeypatch):
    owner, _ = catalogue(client, superadmin, monkeypatch)
    shot = Image.new("RGB", (300, 600), (36, 37, 38))  # dark page with a caption on top
    shot.paste(Image.new("RGB", (300, 300), RED), (0, 300))
    out = io.BytesIO()
    shot.save(out, "PNG")
    matches = search_image(client, owner, out.getvalue()).json()
    assert [(m["product"]["name"], m["similarity"]) for m in matches] == [("Red Watch", 1.0), ("Blue Cable", 0.0)]


def test_a_description_finds_products_by_their_photo(client, superadmin, monkeypatch):
    owner, _ = catalogue(client, superadmin, monkeypatch)
    names = [m["product"]["name"] for m in client.get(f"{API}/products/search/text", headers=owner, params={"q": "red smart watch"}).json()]
    assert names == ["Red Watch", "Blue Cable"]


def test_photo_search_skips_other_shops_and_products_off_sale(client, superadmin, monkeypatch):
    owner, products = catalogue(client, superadmin, monkeypatch)
    other, _ = catalogue(client, superadmin, monkeypatch, slug="beta")
    client.patch(f"{API}/products/{products['Red Watch']['uuid']}", headers=owner, json={"is_active": False})
    assert [m["product"]["name"] for m in search_image(client, owner, photo(RED)).json()] == ["Blue Cable"]
    assert len(search_image(client, other, photo(RED)).json()) == 2


def test_photo_search_says_so_when_replicate_is_down(client, superadmin, monkeypatch):
    owner, _ = catalogue(client, superadmin, monkeypatch)
    monkeypatch.setattr(embeddings, "embed_image", lambda data: None)
    assert search_image(client, owner, photo(RED)).status_code == 503


def test_orders_by_phone_in_any_format_or_by_order_number(client, superadmin):
    owner, watch, _ = shop(client, superadmin)
    placed = order(client, owner, (watch, 1)).json()  # customer phone 01711111111

    def find(**params):
        return [o["uuid"] for o in client.get(f"{API}/orders", headers=owner, params=params).json()["items"]]

    for phone in ("01711111111", "8801711111111", "+8801711111111"):
        assert find(phone=phone) == [placed["uuid"]]
    assert find(phone="01799999999") == []
    assert find(number="#" + placed["uuid"][:8].upper()) == [placed["uuid"]]
    assert client.get(f"{API}/orders", headers=owner, params={"number": "2e5"}).status_code == 422
    assert client.get(f"{API}/orders", headers=owner, params={"phone": "1711"}).status_code == 422
