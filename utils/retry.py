"""
utils/retry.py - Exponential back-off retry utilities.

Provides both a decorator and a standalone coroutine runner with configurable
retries, delays, and exception filtering.
"""
from __future__ import annotations

import asyncio
import functools
from typing import Any, Callable, Coroutine, Optional, Sequence, Type

from loguru import logger

from exceptions import RetryExhaustedError


async def retry_async(
    coro_fn: Callable[..., Coroutine],
    *args: Any,
    max_attempts: int = 3,
    base_delay: float = 1.0,
    delays: Optional[Sequence[float]] = None,
    exceptions: tuple[Type[Exception], ...] = (Exception,),
    label: str = "",
    **kwargs: Any,
) -> Any:
    """
    Retry an async function with exponential back-off.

    Args:
        coro_fn: The async callable to retry.
        *args: Positional arguments to pass to *coro_fn*.
        max_attempts: Maximum number of attempts before raising.
        base_delay: Base delay for exponential back-off (seconds).
                    Actual delays are: base_delay, base_delay*2, base_delay*4 …
        delays: If provided, use this explicit list of delay values instead of
                exponential back-off (e.g. [1.0, 2.0, 5.0]).
        exceptions: Tuple of exception types to catch and retry on.
        label: Human-readable label for log messages.
        **kwargs: Keyword arguments to pass to *coro_fn*.

    Returns:
        The return value of the first successful call.

    Raises:
        RetryExhaustedError: If all attempts fail.
    """
    name = label or getattr(coro_fn, "__name__", str(coro_fn))
    last_exc: Optional[Exception] = None

    for attempt in range(1, max_attempts + 1):
        try:
            return await coro_fn(*args, **kwargs)
        except exceptions as exc:
            last_exc = exc
            if attempt == max_attempts:
                break

            if delays is not None:
                delay = delays[min(attempt - 1, len(delays) - 1)]
            else:
                delay = base_delay * (2 ** (attempt - 1))

            logger.warning(
                "Retry {}/{} for '{}' after {:.1f}s — {}",
                attempt,
                max_attempts,
                name,
                delay,
                exc,
            )
            await asyncio.sleep(delay)

    logger.error(
        "All {} attempts exhausted for '{}'", max_attempts, name
    )
    raise RetryExhaustedError(name, max_attempts) from last_exc


def with_retry(
    max_attempts: int = 3,
    base_delay: float = 1.0,
    delays: Optional[Sequence[float]] = None,
    exceptions: tuple[Type[Exception], ...] = (Exception,),
) -> Callable:
    """
    Decorator that wraps an async method with retry logic.

    Usage::

        @with_retry(max_attempts=3, delays=[1, 2, 5])
        async def fetch(self) -> str:
            ...
    """
    def decorator(fn: Callable) -> Callable:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            return await retry_async(
                fn,
                *args,
                max_attempts=max_attempts,
                base_delay=base_delay,
                delays=delays,
                exceptions=exceptions,
                label=fn.__name__,
                **kwargs,
            )
        return wrapper
    return decorator
