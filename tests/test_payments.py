from concurrent.futures import ThreadPoolExecutor

from tests.conftest import make_org, make_user, role_uuid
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


def review(client, headers, placed, payment, action):
    url = f"{API}/orders/{placed['uuid']}/payments/{payment}/{action}"
    return client.post(url, headers=headers)


def edit(client, headers, placed, payment, using, amount, **fields):
    body = {"method_uuid": using["uuid"], "amount": amount, **fields}
    url = f"{API}/orders/{placed['uuid']}/payments/{payment}/edit"
    return client.put(url, headers=headers, json=body)


def pay_and_approve(client, headers, placed, using, amount):
    recorded = pay(client, headers, placed, using, amount).json()
    return review(client, headers, placed, recorded["payments"][-1]["uuid"], "approve").json()


def setup(client, superadmin):
    """An owner and an order with a total of 150: one watch at 90 plus 60 delivery."""
    owner, watch, _ = shop(client, superadmin)
    return owner, watch, order(client, owner, (watch, 1)).json()


def test_part_payments_add_up_and_never_exceed_the_total(client, superadmin):
    owner, _, placed = setup(client, superadmin)
    cash = method(client, owner)
    assert (placed["paid"], placed["due"], placed["payment_status"]) == ("0.00", "150.00", "unpaid")

    part = pay_and_approve(client, owner, placed, cash, "60")
    assert (part["paid"], part["due"], part["payment_status"]) == ("60.00", "90.00", "partial")
    too_much = pay(client, owner, placed, cash, "90.01")
    assert too_much.status_code == 400 and "90.00" in too_much.json()["detail"]
    assert pay(client, owner, placed, cash, "0").status_code == 422
    assert pay(client, owner, placed, cash, "-5").status_code == 422
    full = pay_and_approve(client, owner, placed, cash, "90")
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


def test_a_payment_counts_only_after_approval(client, superadmin):
    owner, _, placed = setup(client, superadmin)
    cash = method(client, owner)

    waiting = pay(client, owner, placed, cash, "100").json()
    assert (waiting["paid"], waiting["pending"], waiting["due"]) == ("0.00", "100.00", "150.00")
    assert waiting["payment_status"] == "unpaid" and waiting["payments"][0]["status"] == "pending"
    # the pending amount is spoken for
    assert pay(client, owner, placed, cash, "51").status_code == 400

    first = waiting["payments"][0]["uuid"]
    done = review(client, owner, placed, first, "approve").json()
    assert (done["paid"], done["pending"], done["payment_status"]) == ("100.00", "0.00", "partial")
    assert done["payments"][0]["reviewed_by"] == "Owner"
    # decided once
    assert review(client, owner, placed, first, "approve").status_code == 400
    assert review(client, owner, placed, first, "reject").status_code == 400
    assert edit(client, owner, placed, first, cash, "1").status_code == 400


def test_rejected_payment_is_not_counted_and_frees_its_transaction_id(client, superadmin):
    owner, _, placed = setup(client, superadmin)
    bkash = method(client, owner, "bKash", requires_transaction_id=True)
    waiting = pay(client, owner, placed, bkash, "150", transaction_id="T1").json()

    rejected = review(client, owner, placed, waiting["payments"][0]["uuid"], "reject").json()
    assert (rejected["paid"], rejected["pending"], rejected["due"]) == ("0.00", "0.00", "150.00")
    assert rejected["payments"][0]["status"] == "rejected"
    assert review(client, owner, placed, waiting["payments"][0]["uuid"], "approve").status_code == 400
    assert pay(client, owner, placed, bkash, "150", transaction_id="T1").status_code == 201


def test_a_pending_payment_can_be_edited_with_the_same_checks(client, superadmin):
    owner, _, placed = setup(client, superadmin)
    cash = method(client, owner)
    bkash = method(client, owner, "bKash", requires_transaction_id=True)
    pay(client, owner, placed, bkash, "10", transaction_id="USED")
    payment = pay(client, owner, placed, cash, "20").json()["payments"][1]["uuid"]

    assert edit(client, owner, placed, payment, cash, "141").status_code == 400  # 10 is taken
    assert edit(client, owner, placed, payment, bkash, "20").status_code == 422
    assert edit(client, owner, placed, payment, bkash, "20", transaction_id="used").status_code == 409
    changed = edit(client, owner, placed, payment, bkash, "140", transaction_id="new").json()
    row = changed["payments"][1]
    assert (row["amount"], row["method_name"], row["transaction_id"], row["status"]) == (
        "140.00", "bKash", "NEW", "pending",
    )
    # saving again with its own transaction ID is not a repeat
    assert edit(client, owner, placed, payment, bkash, "140", transaction_id="new").status_code == 200


def test_cancelled_order_payments_can_only_be_rejected(client, superadmin):
    owner, _, placed = setup(client, superadmin)
    cash = method(client, owner)
    payment = pay(client, owner, placed, cash, "10").json()["payments"][0]["uuid"]
    move_to(client, owner, placed, "cancelled")

    assert review(client, owner, placed, payment, "approve").status_code == 400
    assert edit(client, owner, placed, payment, cash, "5").status_code == 400
    assert review(client, owner, placed, payment, "reject").status_code == 200


def test_approve_reject_and_edit_need_their_own_permission(client, superadmin):
    owner, _, placed = setup(client, superadmin)
    cash = method(client, owner)
    _, staff = make_user(client, owner, "Staff", "01700000001")
    role = f"{API}/roles/{role_uuid(client, owner, 'Staff')}/permissions"
    actions = {
        "approve": lambda who, p: review(client, who, placed, p, "approve"),
        "reject": lambda who, p: review(client, who, placed, p, "reject"),
        "edit": lambda who, p: edit(client, who, placed, p, cash, "1"),
    }
    for name, act in actions.items():
        payment = pay(client, owner, placed, cash, "1").json()["payments"][-1]["uuid"]
        others = [f"payment.{other}" for other in actions if other != name]
        client.put(role, headers=owner, json={"permissions": ["order.view", *others]})
        assert act(staff, payment).status_code == 403
        client.put(role, headers=owner, json={"permissions": ["order.view", f"payment.{name}"]})
        assert act(staff, payment).status_code == 200


def test_payment_queues_list_orders_awaiting_approval_or_collection(client, superadmin):
    owner, watch, placed = setup(client, superadmin)
    cash = method(client, owner)
    other = order(client, owner, (watch, 1)).json()

    def queue(name):
        listed = client.get(f"{API}/orders?payment={name}", headers=owner).json()["items"]
        return [o["uuid"] for o in listed]

    assert queue("needs_approval") == [] and queue("to_collect") == []
    for status in ("confirmed", "send_to_delivery", "delivered"):
        move_to(client, owner, placed, status)
    assert queue("to_collect") == [placed["uuid"]]

    waiting = pay(client, owner, placed, cash, "150").json()
    assert queue("needs_approval") == [placed["uuid"]] and queue("to_collect") == []
    review(client, owner, placed, waiting["payments"][0]["uuid"], "reject")
    assert queue("needs_approval") == [] and queue("to_collect") == [placed["uuid"]]

    pay_and_approve(client, owner, placed, cash, "150")
    pay(client, owner, other, cash, "10")
    assert queue("needs_approval") == [other["uuid"]] and queue("to_collect") == []
    assert client.get(f"{API}/orders?payment=other", headers=owner).status_code == 422
