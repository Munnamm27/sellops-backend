from tests.conftest import make_org, make_user, role_uuid

API = "/api/v1"


def test_me_lists_permissions_and_endpoints_enforce_them(client, superadmin):
    _, owner = make_org(client, superadmin, "alpha")
    _, staff = make_user(client, owner, "Staff", "01700000001")

    assert "user.create" in client.get(f"{API}/auth/me", headers=owner).json()["permissions"]
    assert client.get(f"{API}/auth/me", headers=staff).json()["permissions"] == [
        "category.view",
        "faq.view",
        "handoff.resolve",
        "handoff.view",
        "order.create",
        "order.view",
        "organization.view",
        "payment.create",
        "product.view",
        "stock.view",
    ]

    assert client.get(f"{API}/users", headers=owner).status_code == 200
    assert client.get(f"{API}/users", headers=staff).status_code == 403
    assert client.get(f"{API}/organizations", headers=owner).status_code == 403
    assert client.get(f"{API}/users", headers=superadmin).status_code == 403


def test_role_change_applies_on_the_next_request(client, superadmin):
    _, owner = make_org(client, superadmin, "alpha")
    _, staff = make_user(client, owner, "Staff", "01700000001")
    url = f"{API}/roles/{role_uuid(client, owner, 'Staff')}/permissions"

    assert client.put(url, headers=owner, json={"permissions": ["user.view"]}).status_code == 200
    assert client.get(f"{API}/users", headers=staff).status_code == 200

    # removing and re-adding works although old rows are only soft-deleted
    assert client.put(url, headers=owner, json={"permissions": []}).status_code == 200
    assert client.get(f"{API}/users", headers=staff).status_code == 403
    assert client.put(url, headers=owner, json={"permissions": ["user.view"]}).status_code == 200


def test_manager_cannot_gain_more_access(client, superadmin):
    _, owner = make_org(client, superadmin, "alpha")
    _, manager = make_user(client, owner, "Manager", "01700000002")
    owner_uuid = client.get(f"{API}/auth/me", headers=owner).json()["uuid"]

    new_owner = {
        "name": "x",
        "phone": "01700000003",
        "password": "user-password",
        "role_uuid": role_uuid(client, owner, "Owner"),
    }
    assert client.post(f"{API}/users", headers=manager, json=new_owner).status_code == 403

    takeover = {"password": "hijacked-password"}
    assert client.patch(f"{API}/users/{owner_uuid}", headers=manager, json=takeover).status_code == 403


def test_owner_cannot_lock_the_organization_out(client, superadmin):
    _, owner = make_org(client, superadmin, "alpha")
    owner_uuid = client.get(f"{API}/auth/me", headers=owner).json()["uuid"]
    url = f"{API}/users/{owner_uuid}"

    assert client.delete(url, headers=owner).status_code == 400
    assert client.patch(url, headers=owner, json={"is_active": False}).status_code == 400
    demote = {"role_uuid": role_uuid(client, owner, "Staff")}
    assert client.patch(url, headers=owner, json=demote).status_code == 400

    owner_role = f"{API}/roles/{role_uuid(client, owner, 'Owner')}"
    assert client.delete(owner_role, headers=owner).status_code == 400


def test_deleted_user_is_blocked_and_the_phone_can_be_reused(client, superadmin):
    _, owner = make_org(client, superadmin, "alpha")
    user, staff = make_user(client, owner, "Staff", "01700000001")

    staff_role = f"{API}/roles/{role_uuid(client, owner, 'Staff')}"
    assert client.delete(staff_role, headers=owner).status_code == 400  # still in use

    assert client.delete(f"{API}/users/{user['uuid']}", headers=owner).status_code == 200
    assert client.get(f"{API}/auth/me", headers=staff).status_code == 401
    assert client.delete(staff_role, headers=owner).status_code == 200
    make_user(client, owner, "Manager", "01700000001")


def test_inactive_organization_blocks_its_users(client, superadmin):
    organization, owner = make_org(client, superadmin, "alpha")
    url = f"{API}/organizations/{organization['uuid']}"

    assert client.patch(url, headers=superadmin, json={"is_active": False}).status_code == 200
    assert client.get(f"{API}/auth/me", headers=owner).status_code == 401
