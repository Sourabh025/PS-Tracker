"""
database.py - Async SQLite database manager.

Persists stock scan results for historical analysis and prevents
duplicate notifications by tracking state transitions.
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, AsyncIterator, Optional

import aiosqlite
from loguru import logger

from constants import DB_CREATE_TABLE_SQL
from exceptions import DatabaseError
from models import SiteResult, StockStatus


class Database:
    """
    Async SQLite wrapper for stock tracking events.

    Usage::

        db = Database("database/tracker.db")
        await db.initialize()
        await db.insert_result(result)
        await db.close()
    """

    def __init__(self, db_path: str = "database/tracker.db") -> None:
        self._path = Path(db_path)
        self._conn: Optional[aiosqlite.Connection] = None
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        """Create the database directory, open a connection, and apply schema."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._conn = await aiosqlite.connect(str(self._path))
            self._conn.row_factory = aiosqlite.Row
            await self._conn.executescript(DB_CREATE_TABLE_SQL)
            await self._conn.commit()
            logger.info("Database initialised at {}", self._path)
        except Exception as exc:
            raise DatabaseError(f"Failed to initialise database: {exc}") from exc

    async def close(self) -> None:
        """Close the underlying database connection."""
        if self._conn is not None:
            await self._conn.close()
            self._conn = None
            logger.debug("Database connection closed")

    @asynccontextmanager
    async def _transaction(self) -> AsyncIterator[aiosqlite.Connection]:
        """Context manager that yields the connection inside a locked transaction."""
        if self._conn is None:
            raise DatabaseError("Database not initialised. Call initialize() first.")
        async with self._lock:
            try:
                yield self._conn
                await self._conn.commit()
            except Exception as exc:
                await self._conn.rollback()
                raise DatabaseError(f"Transaction failed: {exc}") from exc

    async def insert_result(self, result: SiteResult) -> int:
        """
        Persist a single SiteResult into the stock_events table.

        Args:
            result: The site check result to store.

        Returns:
            Row ID of the inserted record.
        """
        sql = """
            INSERT INTO stock_events (
                timestamp, website, product_name, status, available,
                price, delivery, latency, status_message, error, url
            ) VALUES (
                :timestamp, :website, :product_name, :status, :available,
                :price, :delivery, :latency, :status_message, :error, :url
            )
        """
        data = result.to_dict()
        async with self._transaction() as conn:
            cursor = await conn.execute(sql, data)
            row_id: int = cursor.lastrowid  # type: ignore[assignment]
        logger.debug("Inserted stock event id={} site={}", row_id, result.website)
        return row_id

    async def insert_results(self, results: list[SiteResult]) -> None:
        """Bulk-insert a list of SiteResult objects in one transaction."""
        if not results:
            return
        sql = """
            INSERT INTO stock_events (
                timestamp, website, product_name, status, available,
                price, delivery, latency, status_message, error, url
            ) VALUES (
                :timestamp, :website, :product_name, :status, :available,
                :price, :delivery, :latency, :status_message, :error, :url
            )
        """
        data = [r.to_dict() for r in results]
        async with self._transaction() as conn:
            await conn.executemany(sql, data)
        logger.debug("Bulk-inserted {} stock events", len(results))

    async def get_last_status(
        self, website: str, product_name: str
    ) -> Optional[StockStatus]:
        """
        Retrieve the most recent recorded StockStatus for a site+product pair.

        Returns None if no prior record exists (first scan for this product).
        """
        if self._conn is None:
            raise DatabaseError("Database not initialised.")
        sql = """
            SELECT status FROM stock_events
            WHERE website = ? AND product_name = ?
            ORDER BY timestamp DESC
            LIMIT 1
        """
        async with self._lock:
            async with self._conn.execute(sql, (website, product_name)) as cursor:
                row = await cursor.fetchone()
        if row is None:
            return None
        return StockStatus(row["status"])

    async def get_recent_events(
        self,
        limit: int = 50,
        website: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """
        Return the most recent stock events, optionally filtered by retailer.

        Args:
            limit: Maximum number of rows to return.
            website: Optional retailer name filter.

        Returns:
            List of row dicts ordered by timestamp descending.
        """
        if self._conn is None:
            raise DatabaseError("Database not initialised.")
        if website:
            sql = """
                SELECT * FROM stock_events
                WHERE website = ?
                ORDER BY timestamp DESC LIMIT ?
            """
            params: tuple = (website, limit)
        else:
            sql = "SELECT * FROM stock_events ORDER BY timestamp DESC LIMIT ?"
            params = (limit,)
        async with self._lock:
            async with self._conn.execute(sql, params) as cursor:
                rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def get_in_stock_history(
        self,
        product_name: Optional[str] = None,
        since: Optional[datetime] = None,
    ) -> list[dict[str, Any]]:
        """Return all historically in-stock events, optionally filtered."""
        if self._conn is None:
            raise DatabaseError("Database not initialised.")
        conditions: list[str] = ["available = 1"]
        params: list[Any] = []
        if product_name:
            conditions.append("product_name = ?")
            params.append(product_name)
        if since:
            conditions.append("timestamp >= ?")
            params.append(since.isoformat())
        where = " AND ".join(conditions)
        sql = f"SELECT * FROM stock_events WHERE {where} ORDER BY timestamp DESC"
        async with self._lock:
            async with self._conn.execute(sql, params) as cursor:
                rows = await cursor.fetchall()
        return [dict(row) for row in rows]
