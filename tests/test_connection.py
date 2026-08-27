import pytest
from unittest.mock import AsyncMock, patch

@pytest.mark.asyncio
async def test_get_pool_raises_before_init():
    from db import connection
    connection._pool = None
    with pytest.raises(RuntimeError, match="not initialized"):
        connection.get_pool()

@pytest.mark.asyncio
async def test_get_pool_returns_pool_after_init():
    from db import connection
    fake_pool = AsyncMock()
    connection._pool = fake_pool
    assert connection.get_pool() is fake_pool
    connection._pool = None  # cleanup
