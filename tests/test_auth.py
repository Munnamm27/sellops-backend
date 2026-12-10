from tests.conftest import bearer, login

API = "/api/v1/auth"


def test_login_and_me(client):
    tokens = login(client, "ROOT@example.com", "root-password")
    me = client.get(f"{API}/me", headers=bearer(tokens)).json()
    assert me["is_superadmin"] is True
    assert "hashed_password" not in me


def test_wrong_password_and_bad_token(client):
    body = {"identifier": "root@example.com", "password": "wrong-password"}
    assert client.post(f"{API}/login", json=body).status_code == 401
    assert client.get(f"{API}/me", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_refresh_token_works_only_once(client):
    tokens = login(client, "root@example.com", "root-password")
    body = {"refresh_token": tokens["refresh_token"]}
    assert client.post(f"{API}/refresh", json=body).status_code == 200
    assert client.post(f"{API}/refresh", json=body).status_code == 401


def test_logout_and_change_password_revoke_refresh_tokens(client):
    first = login(client, "root@example.com", "root-password")
    second = login(client, "root@example.com", "root-password")

    client.post(f"{API}/logout", json={"refresh_token": first["refresh_token"]})
    assert client.post(f"{API}/refresh", json={"refresh_token": first["refresh_token"]}).status_code == 401

    changed = client.post(
        f"{API}/change-password",
        headers=bearer(second),
        json={"old_password": "root-password", "new_password": "new-password-1"},
    )
    assert changed.status_code == 200
    assert client.post(f"{API}/refresh", json={"refresh_token": second["refresh_token"]}).status_code == 401
    login(client, "root@example.com", "new-password-1")
