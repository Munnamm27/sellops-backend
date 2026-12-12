from concurrent.futures import ThreadPoolExecutor

from tests.conftest import make_org, make_user

API = "/api/v1"


def make_category(client, headers, name="Clothing"):
    response = client.post(f"{API}/categories", headers=headers, json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


def make_subcategory(client, headers, category, name="Shirts"):
    body = {"name": name, "category_uuid": category["uuid"]}
    response = client.post(f"{API}/subcategories", headers=headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def make_product(client, headers, variants=None, **fields):
    body = {"name": "T-Shirt", "variants": variants or [{"price": "500"}], **fields}
    response = client.post(f"{API}/products", headers=headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def total_products(client, headers):
    return client.get(f"{API}/products", headers=headers).json()["meta"]["totalItems"]


def test_product_lifecycle_with_discount(client, superadmin):
    _, owner = make_org(client, superadmin, "alpha")
    category = make_category(client, owner)
    subcategory = make_subcategory(client, owner, category)
    product = make_product(
        client,
        owner,
        subcategory_uuid=subcategory["uuid"],
        variants=[{"name": "M", "sku": "TS-M", "price": "999.99", "discount_percent": "15"}],
    )
    assert product["category"]["uuid"] == category["uuid"]  # taken from the subcategory
    assert product["variants"][0]["discounted_price"] == "849.99"

    url = f"{API}/products/{product['uuid']}"
    variant_url = f"{url}/variants/{product['variants'][0]['uuid']}"
    changed = client.patch(variant_url, headers=owner, json={"discount_percent": "0", "sku": ""})
    assert changed.json()["variants"][0]["discounted_price"] == "999.99"
    assert changed.json()["variants"][0]["sku"] is None

    for bad in ({"discount_percent": "101"}, {"price": "-1"}, {"price": None}):
        assert client.patch(variant_url, headers=owner, json=bad).status_code == 422, bad

    assert client.delete(variant_url, headers=owner).status_code == 400  # the last one

    category_url = f"{API}/categories/{category['uuid']}"
    subcategory_url = f"{API}/subcategories/{subcategory['uuid']}"
    assert client.delete(category_url, headers=owner).status_code == 400
    assert client.delete(subcategory_url, headers=owner).status_code == 400
    assert client.delete(url, headers=owner).status_code == 200
    assert client.delete(subcategory_url, headers=owner).status_code == 200
    assert client.delete(category_url, headers=owner).status_code == 200
    assert total_products(client, owner) == 0


def test_moving_a_product(client, superadmin):
    _, owner = make_org(client, superadmin, "alpha")
    clothing = make_category(client, owner)
    shirts = make_subcategory(client, owner, clothing)
    food = make_category(client, owner, "Food")
    product = make_product(client, owner, subcategory_uuid=shirts["uuid"])
    url = f"{API}/products/{product['uuid']}"

    renamed = client.patch(url, headers=owner, json={"name": "Tee"}).json()
    assert renamed["subcategory"]["uuid"] == shirts["uuid"]
    wrong = {"category_uuid": food["uuid"], "subcategory_uuid": shirts["uuid"]}
    assert client.patch(url, headers=owner, json=wrong).status_code == 422
    moved = client.patch(url, headers=owner, json={"category_uuid": food["uuid"]}).json()
    assert moved["category"]["uuid"] == food["uuid"] and moved["subcategory"] is None
    cleared = client.patch(url, headers=owner, json={"category_uuid": None}).json()
    assert cleared["category"] is None


def test_failed_create_saves_nothing(client, superadmin):
    _, owner = make_org(client, superadmin, "alpha")
    body = {
        "name": "T-Shirt",
        "variants": [
            {"name": "M", "sku": "SAME", "price": "1"},
            {"name": "L", "sku": "SAME", "price": "1"},
        ],
    }
    assert client.post(f"{API}/products", headers=owner, json=body).status_code == 409
    assert total_products(client, owner) == 0
    # the first variant's SKU was rolled back too, so it is still free
    make_product(client, owner, variants=[{"sku": "SAME", "price": "1"}])


def test_two_requests_cannot_delete_both_last_variants(client, superadmin):
    _, owner = make_org(client, superadmin, "alpha")
    for attempt in range(5):
        product = make_product(
            client, owner, variants=[{"name": "M", "price": "1"}, {"name": "L", "price": "1"}]
        )
        url = f"{API}/products/{product['uuid']}"
        with ThreadPoolExecutor(2) as pool:
            codes = pool.map(
                lambda v: client.delete(f"{url}/variants/{v['uuid']}", headers=owner).status_code,
                product["variants"],
            )
            assert sorted(codes) == [200, 400], attempt
        assert len(client.get(url, headers=owner).json()["variants"]) == 1


def test_category_delete_and_product_create_cannot_both_win(client, superadmin):
    _, owner = make_org(client, superadmin, "alpha")
    for attempt in range(5):
        category = make_category(client, owner, f"c{attempt}")
        body = {"name": "p", "category_uuid": category["uuid"], "variants": [{"price": "1"}]}
        with ThreadPoolExecutor(2) as pool:
            created = pool.submit(client.post, f"{API}/products", headers=owner, json=body)
            deleted = pool.submit(client.delete, f"{API}/categories/{category['uuid']}", headers=owner)
            codes = (created.result().status_code, deleted.result().status_code)
        assert codes in [(201, 400), (404, 200)], codes


def test_permissions_and_tenant_isolation(client, superadmin):
    _, alpha = make_org(client, superadmin, "alpha")
    _, beta = make_org(client, superadmin, "beta")
    category = make_category(client, beta)
    subcategory = make_subcategory(client, beta, category)
    product = make_product(client, beta)
    _, staff = make_user(client, beta, "Staff", "01800000001")

    assert total_products(client, staff) == 1
    body = {"name": "x", "variants": [{"price": "1"}]}
    assert client.post(f"{API}/products", headers=staff, json=body).status_code == 403
    assert client.delete(f"{API}/products/{product['uuid']}", headers=staff).status_code == 403

    assert total_products(client, alpha) == 0
    assert client.get(f"{API}/categories", headers=alpha).json() == []
    for url in (
        f"{API}/products/{product['uuid']}",
        f"{API}/categories/{category['uuid']}",
        f"{API}/subcategories/{subcategory['uuid']}",
    ):
        assert client.get(url, headers=alpha).status_code == 404
        assert client.delete(url, headers=alpha).status_code == 404
    for placement in ({"category_uuid": category["uuid"]}, {"subcategory_uuid": subcategory["uuid"]}):
        assert client.post(f"{API}/products", headers=alpha, json={**body, **placement}).status_code == 404


def test_search_matches_every_word_in_any_order(client, superadmin):
    _, owner = make_org(client, superadmin, "alpha")
    make_product(client, owner, name="Anker Soundcore R50i Earbuds")
    make_product(client, owner, name="Anker Zolo Power Bank")

    def found(search):
        return [p["name"] for p in client.get(f"{API}/products", headers=owner, params={"search": search}).json()["items"]]

    assert found("anker earbuds") == ["Anker Soundcore R50i Earbuds"]
    assert found("earbuds  Anker") == ["Anker Soundcore R50i Earbuds"]
    assert len(found("anker")) == 2 and len(found("")) == 2
    assert found("anker speaker") == []
