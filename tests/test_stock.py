from concurrent.futures import ThreadPoolExecutor

from sqlmodel import Session

from core.database import engine
from core.soft_delete import select_active
from modules.product.models import ProductVariant
from tests.conftest import make_org, make_user
from tests.test_products import make_product

API = "/api/v1"


def stocked(client, headers, quantity=10):
    """A product with one variant; returns (product, variant uuid)."""
    product = make_product(client, headers, variants=[{"price": "1", "stock_quantity": quantity}])
    return product, product["variants"][0]["uuid"]


def move(client, headers, variant, type, quantity, note="reason"):
    body = {"variant_uuid": variant, "type": type, "quantity": quantity, "note": note}
    return client.post(f"{API}/stock/movements", headers=headers, json=body)


def history(client, headers, variant):
    url = f"{API}/stock/movements?variant_uuid={variant}"
    return [(m["type"], m["quantity"], m["balance_after"]) for m in client.get(url, headers=headers).json()["items"]]


def test_restock_damage_and_correction_are_recorded(client, superadmin):
    _, owner = make_org(client, superadmin, "alpha")
    _, variant = stocked(client, owner)

    assert move(client, owner, variant, "restock", 20, None).json()["stock_quantity"] == 30
    assert move(client, owner, variant, "damage", 2).json()["stock_quantity"] == 28
    assert move(client, owner, variant, "adjustment", 9).json()["stock_quantity"] == 9
    assert history(client, owner, variant) == [
        ("adjustment", -19, 9),
        ("damage", -2, 28),
        ("restock", 20, 30),
        ("opening", 10, 10),
    ]


def test_refused_changes_leave_no_trace(client, superadmin):
    _, owner = make_org(client, superadmin, "alpha")
    _, variant = stocked(client, owner)

    assert move(client, owner, variant, "damage", 11).status_code == 400
    assert move(client, owner, variant, "adjustment", 10).status_code == 400  # no change
    assert move(client, owner, variant, "damage", 1, "  ").status_code == 422  # reason needed
    assert move(client, owner, variant, "adjustment", 1, None).status_code == 422
    assert move(client, owner, variant, "restock", 0).status_code == 422
    assert move(client, owner, variant, "restock", -5).status_code == 422
    assert move(client, owner, variant, "sale", 1).status_code == 422  # only orders will sell
    assert history(client, owner, variant) == [("opening", 10, 10)]


def test_reserved_stock_cannot_be_removed(client, superadmin):
    _, owner = make_org(client, superadmin, "alpha")
    _, variant = stocked(client, owner)
    with Session(engine) as session:  # what an order will do
        row = session.exec(select_active(ProductVariant).where(ProductVariant.uuid == variant)).one()
        row.reserved_quantity = 7
        session.add(row)
        session.commit()

    refused = move(client, owner, variant, "damage", 4)
    assert refused.status_code == 400 and "7 reserved" in refused.json()["detail"]
    assert move(client, owner, variant, "adjustment", 6).status_code == 400
    assert move(client, owner, variant, "damage", 3).json()["available"] == 0


def test_stock_cannot_be_overwritten_through_the_product(client, superadmin):
    _, owner = make_org(client, superadmin, "alpha")
    product, variant = stocked(client, owner)
    url = f"{API}/products/{product['uuid']}/variants/{variant}"
    changed = client.patch(url, headers=owner, json={"stock_quantity": 999, "price": "2"})
    assert changed.json()["variants"][0]["stock_quantity"] == 10


def test_simultaneous_changes_are_all_counted(client, superadmin):
    _, owner = make_org(client, superadmin, "alpha")
    _, variant = stocked(client, owner, 5)
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: move(client, owner, variant, "damage", 1).status_code, range(8)))
    assert sorted(codes) == [201] * 5 + [400] * 3
    assert [balance for _, _, balance in history(client, owner, variant)] == [0, 1, 2, 3, 4, 5]


def test_low_stock_list_permissions_and_isolation(client, superadmin):
    _, alpha = make_org(client, superadmin, "alpha")
    _, beta = make_org(client, superadmin, "beta")
    _, variant = stocked(client, alpha, 10)
    _, staff = make_user(client, alpha, "Staff", "01700000001")

    low = f"{API}/stock?low_only=true"
    assert client.get(low, headers=alpha).json()["items"] == []
    url = f"{API}/stock/{variant}"
    assert client.patch(url, headers=alpha, json={"low_stock_threshold": 10}).json()["is_low"]
    assert client.get(low, headers=alpha).json()["meta"]["totalItems"] == 1

    assert client.get(f"{API}/stock", headers=staff).status_code == 200
    assert move(client, staff, variant, "restock", 1).status_code == 403
    assert client.patch(url, headers=staff, json={"low_stock_threshold": 1}).status_code == 403

    assert client.get(f"{API}/stock", headers=beta).json()["items"] == []
    assert client.get(f"{API}/stock/movements", headers=beta).json()["items"] == []
    assert client.get(f"{API}/stock/movements?variant_uuid={variant}", headers=beta).status_code == 404
    assert move(client, beta, variant, "restock", 1).status_code == 404
    assert client.patch(url, headers=beta, json={"low_stock_threshold": 1}).status_code == 404
