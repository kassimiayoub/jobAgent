from alembic import context

from app.database import Base, make_engine

from app.profile import models  # register profile tables for migration comparison

from app.discovery import models as discovery_models  # register discovery metadata

from app.documents import models as document_models
from app.documents import knowledge as document_knowledge

from app.applications import models as application_models

from app.gmail import models as gmail_models
from app.calendar import models as calendar_models
from app.telegram import models as telegram_models
from app.agent import models as agent_models

engine = make_engine()
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
