import os
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

def make_engine(url):
    engine = create_engine(url, pool_pre_ping=True)
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
    return engine

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg://riskguard:riskguard@localhost:5432/riskguard")
engine = make_engine(DATABASE_URL)
Session = sessionmaker(engine, expire_on_commit=False)
