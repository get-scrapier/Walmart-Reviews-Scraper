"""Request payload builders, shared by the sync and async clients.

The method signatures are duplicated between the two clients on purpose
- that is the public surface, and editors need it spelled out - but the
payload each one sends is built here exactly once, so the two can never
drift apart.

Every client-argument to wire-parameter rename lives in this module and
nowhere else:

* ``url`` -> ``urls``
"""
from __future__ import annotations

from typing import Any, Dict, Optional, Sequence, Union

from ._http import normalize_inputs as _inputs
from .errors import ScrapierError

__all__ = ["require", "build", "bulk_build"]


def require(value: Any, cursor: Optional[str], method_name: str) -> None:
    """Fail early when the input is missing and there is no cursor.

    Raising beats sending a request that is certain to come back 400: a
    rejected request still costs a round trip and reads like a server
    fault.
    """
    if not value and not cursor:
        raise ScrapierError(
            f"{method_name}() needs url (or a cursor)."
        )


def build(
    url: Any = None,
    reviews_sort_type: Optional[str] = None,
    rating_filter: Optional[str] = None,
    max_products: Optional[int] = None,
    cursor: Optional[str] = None,
    use_proxy: Optional[bool] = None,
    raw_data: Optional[bool] = None,
) -> Dict[str, Any]:
    """The payload for one page."""
    return {
        "urls": url,
        "reviews_sort_type": reviews_sort_type,
        "rating_filter": rating_filter,
        "max_products": max_products,
        "cursor": cursor,
        "use_proxy": use_proxy,
        "raw_data": raw_data,
    }


def bulk_build(
    urls: Union[Any, Sequence[Any]],
    reviews_sort_type: Optional[str] = None,
    rating_filter: Optional[str] = None,
    max_products: Optional[int] = None,
    max_items: Optional[int] = None,
    use_proxy: Optional[bool] = None,
) -> Dict[str, Any]:
    """The payload for one v1 job submission."""
    return {
        "urls": _inputs(urls),
        "reviews_sort_type": reviews_sort_type,
        "rating_filter": rating_filter,
        "max_products": max_products,
        "max_items": max_items,
        "use_proxy": use_proxy,
    }
