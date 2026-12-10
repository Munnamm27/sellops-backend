from concurrent.futures import ThreadPoolExecutor

from tests.conftest import make_org, make_user
from tests.test_orders import move_to, order, shop

API = "/api/v1"
METHODS = f"{API}/payment-methods"


def method(client, headers, name="Cash", **fields):
    response = client.post(METHODS, headers=headers, json={"name": name, **fields})
    assert response.status_code == 201, response.text
    return response.json()


def pay(client, headers, placed, using, amount, **fields):
    body = {"method_uuid": using["uuid"], "amount": amount, **fields}
    return client.post(f"{API}/orders/{placed['uuid']}/payments", headers=headers, json=body)


def setup(client, superadmin):
    """An owner and an order with a total of 150: one watch at 90 plus 60 delivery."""
    owner, watch, _ = shop(client, superadmin)
    return owner, watch, order(client, owner, (watch, 1)).json()


def test_part_payments_add_up_and_never_exceed_the_total(client, superadmin):
    owner, _, placed = setup(client, superadmin)
    cash = method(client, owner)
    assert (placed["paid"], placed["due"], placed["payment_status"]) == ("0.00", "150.00", "unpaid")

    part = pay(client, owner, placed, cash, "60").json()
    assert (part["paid"], part["due"], part["payment_status"]) == ("60.00", "90.00", "partial")
    too_much = pay(client, owner, placed, cash, "90.01")
    assert too_much.status_code == 400 and "90.00" in too_much.json()["detail"]
    assert pay(client, owner, placed, cash, "0").status_code == 422
    assert pay(client, owner, placed, cash, "-5").status_code == 422
    full = pay(client, owner, placed, cash, "90").json()
    assert (full["due"], full["payment_status"], len(full["payments"])) == ("0.00", "paid", 2)

    url = f"{API}/orders/{placed['uuid']}/payments/{full['payments'][0]['uuid']}"
    assert client.delete(url, headers=owner).json()["due"] == "60.00"
    assert client.delete(url, headers=owner).status_code == 404


def test_a_method_can_require_transaction_id_and_phone(client, superadmin):
    owner, _, placed = setup(client, superadmin)
    bkash = method(client, owner, "bKash", requires_transaction_id=True, requires_phone=True)

    assert pay(client, owner, placed, bkash, "10", phone="01711111111").status_code == 422
    assert pay(client, owner, placed, bkash, "10", transaction_id="  ", phone="01711111111").status_code == 422
    assert pay(client, owner, placed, bkash, "10", transaction_id="ab12").status_code == 422
    paid = pay(client, owner, placed, bkash, "10", transaction_id="ab12", phone="01711111111")
    assert paid.status_code == 201 and paid.json()["payments"][0]["transaction_id"] == "AB12"

    again = pay(client, owner, placed, bkash, "10", transaction_id="AB12", phone="01711111111")
    assert again.status_code == 409
    # removing the wrong entry frees its transaction ID
    wrong = paid.json()["payments"][0]["uuid"]
    client.delete(f"{API}/orders/{placed['uuid']}/payments/{wrong}", headers=owner)
    assert pay(client, owner, placed, bkash, "10", transaction_id="AB12", phone="01711111111").status_code == 201


def test_method_changes_do_not_rewrite_old_payments(client, superadmin):
    owner, _, placed = setup(client, superadmin)
    cash = method(client, owner)
    pay(client, owner, placed, cash, "10")
    url = f"{METHODS}/{cash['uuid']}"

    assert client.post(METHODS, headers=owner, json={"name": "Cash"}).status_code == 409
    assert client.patch(url, headers=owner, json={"is_active": False}).status_code == 200
    assert pay(client, owner, placed, cash, "10").status_code == 400
    client.patch(url, headers=owner, json={"name": "Hand cash"})
    assert client.delete(url, headers=owner).status_code == 200
    assert client.get(METHODS, headers=owner).json() == []
    assert pay(client, owner, placed, cash, "10").status_code == 404
    old = client.get(f"{API}/orders/{placed['uuid']}", headers=owner).json()
    assert old["payments"][0]["method_name"] == "Cash"


def test_cancelled_orders_take_no_money(client, superadmin):
    owner, _, placed = setup(client, superadmin)
    cash = method(client, owner)
    move_to(client, owner, placed, "cancelled")
    assert pay(client, owner, placed, cash, "10").status_code == 400


def test_simultaneous_payments_cannot_overpay(client, superadmin):
    owner, _, placed = setup(client, superadmin)
    cash = method(client, owner)
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda _: pay(client, owner, placed, cash, "50").status_code, range(6)))
    assert sorted(codes) == [201] * 3 + [400] * 3


def test_payment_permissions_and_isolation(client, superadmin):
    owner, _, placed = setup(client, superadmin)
    cash = method(client, owner)
    _, staff = make_user(client, owner, "Staff", "01700000001")
    _, beta = make_org(client, superadmin, "beta")

    paid = pay(client, staff, placed, cash, "10")
    assert paid.status_code == 201
    url = f"{API}/orders/{placed['uuid']}/payments/{paid.json()['payments'][0]['uuid']}"
    assert client.delete(url, headers=staff).status_code == 403
    assert client.post(METHODS, headers=staff, json={"name": "x"}).status_code == 403
    assert client.patch(f"{METHODS}/{cash['uuid']}", headers=staff, json={"name": "x"}).status_code == 403
    assert client.delete(f"{METHODS}/{cash['uuid']}", headers=staff).status_code == 403

    assert client.get(METHODS, headers=beta).json() == []
    assert client.delete(f"{METHODS}/{cash['uuid']}", headers=beta).status_code == 404
    assert pay(client, beta, placed, method(client, beta), "10").status_code == 404
    assert client.delete(url, headers=beta).status_code == 404
