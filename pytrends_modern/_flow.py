"""
Drivers that run one browser flow against the sync or async Playwright API

A flow is a generator that yields the result of every Playwright call. The sync
API returns plain values and the async API returns awaitables, so the same flow
serves both clients.
"""

import inspect
from typing import Any, Generator, TypeVar, cast

T = TypeVar("T")
Flow = Generator[Any, Any, T]


def run_sync(flow: "Flow[T]") -> T:
    """
    Run a flow built on the sync Playwright API

    Args:
        flow: Generator yielding call results

    Returns:
        The value returned by the flow

    Example:
        >>> def flow():
        ...     title = yield "Trends"
        ...     return title.upper()
        >>> run_sync(flow())
        'TRENDS'
    """
    try:
        value = next(flow)
        while True:
            value = flow.send(value)
    except StopIteration as done:
        return cast(T, done.value)


async def run_async(flow: "Flow[T]") -> T:
    """
    Run a flow built on the async Playwright API

    Errors raised by an awaited call are thrown back into the flow at the point
    where the call was made, so its ``try`` blocks behave as in sync code.

    Args:
        flow: Generator yielding awaitables or plain values

    Returns:
        The value returned by the flow

    Example:
        >>> df = await run_async(client._browser_timeline())
    """
    try:
        step = next(flow)
        while True:
            try:
                value = await step if inspect.isawaitable(step) else step
            except BaseException as exc:
                step = flow.throw(exc)
            else:
                step = flow.send(value)
    except StopIteration as done:
        return cast(T, done.value)
