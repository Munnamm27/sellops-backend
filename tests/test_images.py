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


def test_an_uploaded_image_gets_an_embedding_that_follows_the_image(client, superadmin, monkeypatch):
    from sqlmodel import Session

    from core import embeddings
    from core.database import engine
    from core.soft_delete import select_active
    from modules.product.models import ProductImageEmbedding

    sent = []
    monkeypatch.setattr(storage, "is_configured", lambda: True)
    monkeypatch.setattr(storage, "_client", lambda: FakeBucket())
    monkeypatch.setattr(embeddings, "embed_image", lambda data: sent.append(data) or [0.5] * embeddings.DIMENSIONS)
    _, owner = make_org(client, superadmin, "alpha")
    product = make_product(client, owner)
    url = f"{API}/products/{product['uuid']}/image"

    def active():
        with Session(engine) as session:
            rows = session.exec(select_active(ProductImageEmbedding)).all()
            return sorted((r.image, r.view, r.model, len(r.embedding)) for r in rows)

    def views(image):
        return [(image, view, "openai/clip", 768) for view in sorted(embeddings.CATALOG_VIEWS)]

    first = client.put(url, headers=owner, files={"file": ("a.jpg", jpeg())}).json()["image"]
    assert active() == views(first) and len(sent) == 3
    second = client.put(url, headers=owner, files={"file": ("b.jpg", jpeg())}).json()["image"]
    assert active() == views(second)

    # one view failing stores none, so the backfill script retries the image
    full_size = Image.open(io.BytesIO(sent[0])).size
    monkeypatch.setattr(
        embeddings, "embed_image",
        lambda data: [0.5] * embeddings.DIMENSIONS if Image.open(io.BytesIO(data)).size == full_size else None,
    )
    assert client.put(url, headers=owner, files={"file": ("d.jpg", jpeg())}).status_code == 200
    assert active() == []

    monkeypatch.setattr(embeddings, "embed_image", lambda data: None)  # Replicate down
    assert client.put(url, headers=owner, files={"file": ("c.jpg", jpeg())}).status_code == 200
    assert active() == []
    client.delete(url, headers=owner)
    assert active() == []


def test_embedding_waits_out_the_rate_limit_and_gives_up_quietly(monkeypatch):
    from replicate.exceptions import ReplicateError

    from core import embeddings

    calls = []

    class Client:
        def __init__(self, api_token):
            pass

        def run(self, model, input):
            calls.append(model)
            if len(calls) < 3:
                raise ReplicateError(status=429)
            return {"embedding": [0.1] * embeddings.DIMENSIONS}

    monkeypatch.setattr(embeddings.settings, "replicate_api_token", "token")
    monkeypatch.setattr(embeddings.replicate, "Client", Client)
    monkeypatch.setattr(embeddings.time, "sleep", lambda seconds: None)
    assert len(embeddings.embed_image(b"png")) == 768 and calls == ["openai/clip"] * 3

    calls.clear()
    Client.run = lambda self, model, input: calls.append(model) or (_ for _ in ()).throw(ReplicateError(status=429))
    assert embeddings.embed_image(b"png") is None and len(calls) == 3


def test_screenshots_get_extra_views_and_catalog_photos_get_three():
    from core import embeddings

    square, tall, wide = (storage.to_png(jpeg(size)) for size in [(800, 800), (600, 1200), (1200, 600)])
    size = lambda views: [Image.open(io.BytesIO(v)).size for v in views]
    assert size(embeddings.photo_views(square)) == [(800, 800), (560, 560)]
    assert size(embeddings.photo_views(wide)) == [(1200, 600), (840, 420)]
    assert size(embeddings.photo_views(tall)) == [(600, 1200), (420, 840), (600, 600), (600, 720)]
    sizes = {k: Image.open(io.BytesIO(v)).size for k, v in embeddings.catalog_views(square).items()}
    assert sizes == {"full": (800, 800), "center": (560, 560), "top": (640, 520)}
