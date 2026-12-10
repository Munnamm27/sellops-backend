"""Creates the database named in DATABASE_URL if it does not exist."""

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from core.config import settings


def create_database(database_url: str) -> None:
    url = make_url(database_url)
    server = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        exists = connection.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
        ).first()
        if not exists:
            connection.execute(text(f'CREATE DATABASE "{url.database}"'))
            print(f"Created database {url.database}")
    server.dispose()


if __name__ == "__main__":
    create_database(settings.database_url)
