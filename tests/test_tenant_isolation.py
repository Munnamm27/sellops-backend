from tests.conftest import make_org, make_user, role_uuid

API = "/api/v1"


def test_one_organization_cannot_see_or_touch_another(client, superadmin):
    _, alpha = make_org(client, superadmin, "alpha")
    _, beta = make_org(client, superadmin, "beta")
    beta_user, _ = make_user(client, beta, "Staff", "01800000001")
    beta_role = role_uuid(client, beta, "Staff")

    assert client.get(f"{API}/users", headers=alpha).json()["meta"]["totalItems"] == 1

    user_url = f"{API}/users/{beta_user['uuid']}"
    assert client.get(user_url, headers=alpha).status_code == 404
    assert client.patch(user_url, headers=alpha, json={"name": "x"}).status_code == 404
    assert client.delete(user_url, headers=alpha).status_code == 404

    role_url = f"{API}/roles/{beta_role}"
    assert client.get(role_url, headers=alpha).status_code == 404
    assert client.delete(role_url, headers=alpha).status_code == 404

    stolen_role = {"name": "x", "phone": "01800000002", "password": "user-password", "role_uuid": beta_role}
    assert client.post(f"{API}/users", headers=alpha, json=stolen_role).status_code == 404


def test_duplicate_owner_email_creates_nothing(client, superadmin):
    make_org(client, superadmin, "alpha")
    body = {
        "name": "second",
        "owner": {"name": "o", "email": "owner@alpha.com", "password": "owner-password"},
    }
    assert client.post(f"{API}/organizations", headers=superadmin, json=body).status_code == 409
    assert client.get(f"{API}/organizations", headers=superadmin).json()["meta"]["totalItems"] == 1
