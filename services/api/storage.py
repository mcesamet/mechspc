"""Shared transaction boundary for local SQLite and Compose PostgreSQL."""

import os
import sqlite3
from contextlib import closing, contextmanager

import psycopg


@contextmanager
def database():
    url = os.getenv("DATABASE_URL")
    conn = (
        psycopg.connect(url)
        if url
        else sqlite3.connect(os.getenv("DB_PATH", "designs.db"))
    )
    with closing(conn), conn:
        yield conn, "%s" if url else "?"
