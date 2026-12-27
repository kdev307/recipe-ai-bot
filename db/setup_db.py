"""Create or update the database: python -m db.setup_db"""
from db.migrate import migrate

if __name__ == "__main__":
    migrate()
    print("Database is ready.")
