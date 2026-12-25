"""Create any missing tables: python -m db.setup_db"""
from db.database import Base, engine
from db.models import Conversation  # noqa: F401  (registers the model)

if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    print("Database is ready.")
