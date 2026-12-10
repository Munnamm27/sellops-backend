import io
import re

from PIL import Image

from core import storage
from tests.conftest import make_org, make_user
from tests.test_products import make_product

API = "/api/v1"


def jpeg(size=(2000, 1000)):
    out = io.BytesIO()
    Image.new("RGB", size, "red").save(out, "JPEG")
    return out.getvalue()


class FakeBucket:
    def __init__(self):
        self.files = {}

    def put_object(self, Bucket, Key, Body, ContentType):
        self.files[Key] = Body

    def generate_presigned_url(self, method, Params, ExpiresIn):
        return f"https://bucket.test/{Params['Key']}?signed"


def test_upload_stores_only_the_file_name(client, superadmin, monkeypatch):
    bucket = FakeBucket()
    monkeypatch.setattr(storage, "is_configured", lambda: True)
    monkeypatch.setattr(storage, "_client", lambda: bucket)
    _, owner = make_org(client, superadmin, "alpha")
    url = f"{API}/products/{make_product(client, owner)['uuid']}/image"

    response = client.put(url, headers=owner, files={"file": ("photo.jpg", jpeg())})
    assert response.status_code == 200, response.text
    name = response.json()["image"]
    assert re.fullmatch(r"[0-9a-f-]{36}\.png", name)
    assert response.json()["image_url"] == f"https://bucket.test/{name}?signed"
    saved = Image.open(io.BytesIO(bucket.files[name]))
    assert saved.format == "PNG" and saved.size == (1200, 600)

    assert client.delete(url, headers=owner).json()["image"] is None


def test_bad_uploads_are_refused(client, superadmin, monkeypatch):
    bucket = FakeBucket()
    monkeypatch.setattr(storage, "is_configured", lambda: True)
    monkeypatch.setattr(storage, "_client", lambda: bucket)
    _, alpha = make_org(client, superadmin, "alpha")
    _, beta = make_org(client, superadmin, "beta")
    _, staff = make_user(client, alpha, "Staff", "01700000001")
    url = f"{API}/products/{make_product(client, alpha)['uuid']}/image"

    def put(headers, data):
        return client.put(url, headers=headers, files={"file": ("x.png", data)}).status_code

    assert put(alpha, b"<svg onload=alert(1)>") == 422
    assert put(alpha, b"0" * (storage.MAX_BYTES + 1)) == 413
    assert put(staff, jpeg()) == 403
    assert put(beta, jpeg()) == 404
    assert bucket.files == {}


def test_upload_without_storage_configured(client, superadmin):
    _, owner = make_org(client, superadmin, "alpha")
    url = f"{API}/products/{make_product(client, owner)['uuid']}/image"
    assert client.put(url, headers=owner, files={"file": ("x.jpg", jpeg())}).status_code == 503
