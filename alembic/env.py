from logging.config import fileConfig

from alembic import context
from sqlmodel import SQLModel

import modules.models  # noqa: F401  registers all tables
from core.database import engine

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name)

# no offline mode: migrations always run against the database in DATABASE_URL
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=SQLModel.metadata)
    with context.begin_transaction():
        context.run_migrations()
