from concurrent.futures import ThreadPoolExecutor

from tests.conftest import make_org, make_user, role_uuid
from tests.test_products import make_product
from tests.test_stock import history

API = "/api/v1"
ACTIONS = {
    "confirmed": "confirm",
    "send_to_delivery": "send-to-delivery",
    "delivered": "deliver",
    "cancelled": "cancel",
}


def set_charges(client, headers, **charges):
    return client.put(f"{API}/delivery-charges", headers=headers, json={"charges": charges})


def shop(client, superadmin, slug="alpha", stock=10):
    """An organization with delivery charges and two items: 100 less 10%, and 50."""
    _, owner = make_org(client, superadmin, slug)
    assert set_charges(client, owner, Dhaka="60", default="120").status_code == 200
    first = make_product(
        client, owner, name="Watch",
        variants=[{"price": "100", "discount_percent": "10", "stock_quantity": stock}],
    )
    second = make_product(client, owner, name="Cable", variants=[{"price": "50", "stock_quantity": stock}])
    return owner, first, second


def order(client, headers, *lines, district="Dhaka"):
    body = {
        "customer_name": "Rahim",
        "customer_phone": "01711111111",
        "district": district,
        "thana": "Dhanmondi",
        "address": "House 1, Road 2",
        "items": [{"variant_uuid": p["variants"][0]["uuid"], "quantity": q} for p, q in lines],
    }
    return client.post(f"{API}/orders", headers=headers, json=body)


def move_to(client, headers, placed, status):
    return client.post(f"{API}/orders/{placed['uuid']}/{ACTIONS[status]}", headers=headers)


def levels(client, headers, product):
    items = client.get(f"{API}/stock?limit=100", headers=headers).json()["items"]
    item = next(i for i in items if i["uuid"] == product["variants"][0]["uuid"])
    return item["stock_quantity"], item["reserved_quantity"]


def test_order_totals_reserve_ship_and_deliver(client, superadmin):
    owner, watch, cable = shop(client, superadmin)

    placed = order(client, owner, (watch, 2), (cable, 3)).json()
    assert (placed["subtotal"], placed["delivery_charge"], placed["total"]) == ("330.00", "60.00", "390.00")
    assert placed["status"] == "placed" and len(placed["items"]) == 2 and placed["by_ai"] is False
    assert levels(client, owner, watch) == (10, 2)

    assert move_to(client, owner, placed, "delivered").status_code == 400  # no skipping
    assert move_to(client, owner, placed, "confirmed").status_code == 200
    assert levels(client, owner, watch) == (10, 2)
    assert move_to(client, owner, placed, "send_to_delivery").status_code == 200
    assert levels(client, owner, watch) == (8, 0)
    assert levels(client, owner, cable) == (7, 0)
    done = move_to(client, owner, placed, "delivered").json()
    assert done["next_statuses"] == []
    assert move_to(client, owner, placed, "cancelled").status_code == 400
    assert history(client, owner, watch["variants"][0]["uuid"])[0] == ("sale", -2, 8)


def test_cancelling_gives_stock_back(client, superadmin):
    owner, watch, _ = shop(client, superadmin)

    unsent = order(client, owner, (watch, 4)).json()
    assert move_to(client, owner, unsent, "cancelled").status_code == 200
    assert levels(client, owner, watch) == (10, 0)
    assert move_to(client, owner, unsent, "cancelled").status_code == 400  # only once

    sent = order(client, owner, (watch, 4)).json()
    move_to(client, owner, sent, "confirmed")
    move_to(client, owner, sent, "send_to_delivery")
    assert move_to(client, owner, sent, "cancelled").status_code == 200
    assert levels(client, owner, watch) == (10, 0)
    assert history(client, owner, watch["variants"][0]["uuid"])[0] == ("return", 4, 10)


def test_a_refused_order_changes_nothing(client, superadmin):
    owner, watch, cable = shop(client, superadmin)

    too_many = order(client, owner, (watch, 1), (cable, 11))
    assert too_many.status_code == 400 and "Only 10" in too_many.json()["detail"]
    assert order(client, owner).status_code == 422
    assert order(client, owner, (watch, 0)).status_code == 422
    assert order(client, owner, (watch, 1), (watch, 1)).status_code == 422
    assert order(client, owner, (watch, 1), district="Atlantis").status_code == 422
    assert levels(client, owner, watch) == (10, 0)
    assert client.get(f"{API}/orders", headers=owner).json()["items"] == []


def test_delivery_charge_by_district_is_kept_on_the_order(client, superadmin):
    owner, watch, _ = shop(client, superadmin)

    elsewhere = order(client, owner, (watch, 1), district="Sylhet").json()
    assert elsewhere["delivery_charge"] == "120.00"
    changed = set_charges(client, owner, Sylhet="150", default=None).json()
    assert changed["default_charge"] is None and len(changed["districts"]) == 64
    assert order(client, owner, (watch, 1), district="Sylhet").json()["delivery_charge"] == "150.00"
    missing = order(client, owner, (watch, 1), district="Feni")
    assert missing.status_code == 400 and "delivery charge" in missing.json()["detail"]
    assert levels(client, owner, watch) == (10, 2)  # the refused one reserved nothing
    old = client.get(f"{API}/orders/{elsewhere['uuid']}", headers=owner).json()
    assert old["total"] == "210.00"
    assert set_charges(client, owner, Dhaka="-1").status_code == 422
    assert set_charges(client, owner, Atlantis="1").status_code == 422


def test_reserved_items_cannot_be_deleted(client, superadmin):
    owner, watch, _ = shop(client, superadmin)
    placed = order(client, owner, (watch, 1)).json()
    url = f"{API}/products/{watch['uuid']}"

    assert client.delete(url, headers=owner).status_code == 400
    variants = f"{url}/variants"
    client.post(variants, headers=owner, json={"name": "Black", "price": "1"})
    assert client.delete(f"{variants}/{watch['variants'][0]['uuid']}", headers=owner).status_code == 400
    move_to(client, owner, placed, "cancelled")
    assert client.delete(url, headers=owner).status_code == 200
    assert order(client, owner, (watch, 1)).status_code == 404


def test_simultaneous_orders_never_oversell(client, superadmin):
    owner, watch, cable = shop(client, superadmin, stock=5)
    with ThreadPoolExecutor(8) as pool:
        # half list the items the other way round, which must not deadlock
        codes = list(
            pool.map(
                lambda i: order(client, owner, *[(watch, 1), (cable, 1)][:: 1 if i % 2 else -1]).status_code,
                range(8),
            )
        )
    assert sorted(codes) == [201] * 5 + [400] * 3
    assert levels(client, owner, watch) == (5, 5)


def test_order_permissions_and_isolation(client, superadmin):
    owner, watch, _ = shop(client, superadmin)
    beta, _, _ = shop(client, superadmin, "beta")
    _, staff = make_user(client, owner, "Staff", "01700000001")

    placed = order(client, staff, (watch, 1))
    assert placed.status_code == 201
    placed = placed.json()
    assert move_to(client, staff, placed, "confirmed").status_code == 403
    assert set_charges(client, staff, Dhaka="1").status_code == 403

    assert client.get(f"{API}/orders", headers=beta).json()["items"] == []
    assert client.get(f"{API}/orders/{placed['uuid']}", headers=beta).status_code == 404
    assert move_to(client, beta, placed, "confirmed").status_code == 404
    assert order(client, beta, (watch, 1)).status_code == 404

    found = client.get(f"{API}/orders?search=0171111&status=placed", headers=owner).json()
    assert found["meta"]["totalItems"] == 1
    assert client.get(f"{API}/orders?status=delivered", headers=owner).json()["items"] == []


def test_each_status_step_needs_its_own_permission(client, superadmin):
    owner, watch, _ = shop(client, superadmin)
    _, staff = make_user(client, owner, "Staff", "01700000001")
    role = f"{API}/roles/{role_uuid(client, owner, 'Staff')}/permissions"

    for status in ACTIONS:
        placed = order(client, owner, (watch, 1)).json()
        # get the order to where this step is allowed
        for earlier in {"send_to_delivery": ["confirmed"], "delivered": ["confirmed", "send_to_delivery"]}.get(status, []):
            assert move_to(client, owner, placed, earlier).status_code == 200
        code = "order." + {"confirmed": "confirm", "delivered": "deliver", "cancelled": "cancel"}.get(status, status)
        others = [f"order.{name}" for name in ("confirm", "send_to_delivery", "deliver", "cancel")]
        others.remove(code)

        client.put(role, headers=owner, json={"permissions": ["order.view", *others]})
        assert move_to(client, staff, placed, status).status_code == 403
        client.put(role, headers=owner, json={"permissions": ["order.view", code]})
        assert move_to(client, staff, placed, status).json()["status"] == status


def test_an_order_is_expected_in_3_days_in_dhaka_and_5_elsewhere(client, superadmin, monkeypatch):
    from datetime import datetime, timezone

    from modules.order import crud

    owner, watch, _ = shop(client, superadmin)
    # 20:00 UTC on 10 Dec is already 11 Dec in Bangladesh: the order date is the local one
    monkeypatch.setattr(crud, "utcnow", lambda: datetime(2026, 12, 10, 20, 0, tzinfo=timezone.utc))
    dhaka = order(client, owner, (watch, 1)).json()
    assert dhaka["estimated_delivery_date"] == "2026-12-14"
    assert order(client, owner, (watch, 1), district="Sylhet").json()["estimated_delivery_date"] == "2026-12-16"
    listed = client.get(f"{API}/orders", headers=owner).json()["items"]
    assert {o["estimated_delivery_date"] for o in listed} == {"2026-12-14", "2026-12-16"}


def test_stats_count_orders_by_status_and_leave_cancelled_out_of_revenue(client, superadmin):
    from datetime import datetime, timedelta, timezone

    owner, watch, cable = shop(client, superadmin)
    beta_owner, beta_watch, _ = shop(client, superadmin, slug="beta")
    order(client, beta_owner, (beta_watch, 1))  # another shop's order is not counted
    kept = order(client, owner, (watch, 2), (cable, 3)).json()  # 390
    move_to(client, owner, kept, "confirmed")
    dropped = order(client, owner, (cable, 1)).json()
    move_to(client, owner, dropped, "cancelled")

    now = datetime.now(timezone.utc)
    window = lambda start, end: client.get(
        f"{API}/orders/stats", headers=owner, params={"date_from": start.isoformat(), "date_to": end.isoformat()}
    )
    today = window(now - timedelta(hours=1), now + timedelta(hours=1)).json()
    assert today == {
        "orders": 2,
        "revenue": "390.00",
        "by_status": {"placed": 0, "confirmed": 1, "send_to_delivery": 0, "delivered": 0, "cancelled": 1},
    }
    assert window(now - timedelta(days=2), now - timedelta(days=1)).json()["orders"] == 0
    assert window(now, now - timedelta(days=1)).status_code == 422
