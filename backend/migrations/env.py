from alembic import context

from app.database import Base, make_engine

from app.profile import models  # register profile tables for migration comparison

engine = make_engine()
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
