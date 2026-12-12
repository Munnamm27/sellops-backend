"""Embeds product images missing any view, e.g. ones uploaded before embeddings or views existed.

Run: python -m scripts.embed_images
"""

from sqlmodel import Session, func, select

from core import embeddings, storage
from core.config import settings
from core.database import engine
from core.soft_delete import select_active
from modules.product.crud import save_embedding
from modules.product.models import Product, ProductImageEmbedding


def main() -> None:
    done = (
        select(ProductImageEmbedding.product_id)
        .where(ProductImageEmbedding.deleted_at.is_(None))
        .group_by(ProductImageEmbedding.product_id)
        .having(func.count() == len(embeddings.CATALOG_VIEWS))
    )
    with Session(engine) as session:
        products = session.exec(
            select_active(Product).where(Product.image.is_not(None), Product.id.not_in(done))
        ).all()
    for product in products:
        body = storage._client().get_object(Bucket=settings.r2_bucket, Key=product.image)["Body"]
        ok = save_embedding(product.id, product.image, body.read())
        print(f"{product.name}: {'done' if ok else 'failed, run again later'}")


if __name__ == "__main__":
    main()
