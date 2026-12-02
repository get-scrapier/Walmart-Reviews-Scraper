"""Asynchronous client for ``walmart-reviews``.

A mirror of :mod:`scrapier_walmart_reviews.client`: same method names,
same arguments, same return shapes, awaited. The two send byte-identical
payloads because both build them through
:mod:`scrapier_walmart_reviews._params`, and a test asserts the two
surfaces stay in step.
"""
from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator, Dict, List, Optional, Sequence, Union

import httpx

from . import _endpoints as ep
from . import _http
from . import _params as p
from .jobs import AsyncJob
from .models import Page
from .client import _UNLOCKED

__all__ = ["AsyncWalmartReviews"]


class AsyncWalmartReviews:
    """Scrape a Walmart product's reviews with photos and verified flags.

    Walks a product's reviews, ten a page, with the rating, the text, the
    helpful votes, any photos, and whether the purchase was verified.

    Also tells you whether a review came from Walmart or was syndicated in
    from the manufacturer -- which matters more than it sounds.

    Every call is authenticated with your Scrapier API key, sent in the
    ``X-API-Key`` header. The key is read from the ``api_key`` argument
    or, failing that, the ``SCRAPIER_API_KEY`` environment variable.

    ::

        async with AsyncWalmartReviews() as client:
            url = "https://www.walmart.com/ip/Apple-AirPods-4/11381374703"
            print(await client.total_reviews(url), await client.total_pages(url))

            for review in await client.iter_reviews(url, max_items=100):
                if review["syndication_source"]:
                    continue          # not a Walmart customer
                if review["verified_purchase"]:
                    print(review["rating"], review["text"][:70])

    Worth knowing before you parse the output:

    * **``syndication_source`` is the field people miss.** Walmart displays
      reviews syndicated from manufacturers alongside its own, so a product can
      show hundreds of reviews that were never written by a Walmart customer.
      For a read on actual Walmart buyers, filter on it together with
      ``verified_purchase``.

    * **``max_products`` is a product cap, not a review cap.** Bound the
      reviews with ``max_items``; ``max_products`` only matters when your input
      resolves to more than one product.

    * **Only ten reviews a page**, so a well-reviewed product costs real
      requests. Check :meth:`total_reviews` and :meth:`total_pages` first --
      Walmart caps the pages it will serve, so the total is usually not
      reachable.

    * **``productUrl`` and ``product_url`` are both present**, carrying the
      same value in camelCase and snake_case, as is ``itemType`` amid otherwise
      snake_case fields.

    * ``features`` holds per-aspect ratings when the product has them, which is
      a more useful signal than the overall star count.

    Args:
        api_key: Your Scrapier key. Defaults to ``$SCRAPIER_API_KEY``.
        base_url: API root. Defaults to ``$SCRAPIER_BASE_URL`` or
            ``https://proxy.scrapier.io``.
        timeout: Per-request read timeout in seconds. The server allows
            itself 45s for this endpoint.
        max_retries: Retries for 429/503/5xx and transport failures, with
            jittered backoff that honours ``Retry-After``.
        http_client: An ``httpx.AsyncClient`` to reuse.
            When given, the caller owns closing it; otherwise this client
            manages its own.

    Raises:
        ConfigurationError: No API key was found.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: float = 120.0,
        max_retries: int = 3,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self._config = _http.Config.build(api_key, base_url, timeout, max_retries)
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            timeout=self._config.http_timeout()
        )

    # ── lifecycle ─────────────────────────────────────────────────────────
    @property
    def base_url(self) -> str:
        return self._config.base_url

    async def aclose(self) -> None:
        """Close the underlying connection pool, if this client owns it."""
        if self._owns_client:
            await self._client.aclose()

    async def __aenter__(self) -> "AsyncWalmartReviews":
        return self

    async def __aexit__(self, *exc_info: Any) -> None:
        await self.aclose()

    def __repr__(self) -> str:  # pragma: no cover - cosmetic
        return f"<AsyncWalmartReviews base_url={self._config.base_url!r}>"

    # ── transport ─────────────────────────────────────────────────────────
    async def _send(self, endpoint: str, request: Dict[str, Any]) -> Dict[str, Any]:
        """Send one request, retrying what is worth retrying."""
        headers = dict(self._config.headers())
        headers.update(request.pop("headers", None) or {})
        attempt = 0
        while True:
            response: Optional[httpx.Response] = None
            try:
                response = await self._client.request(
                    headers=headers, timeout=self._config.http_timeout(), **request
                )
            except httpx.HTTPError as exc:
                if not _http.should_retry(None, attempt, self._config.max_retries):
                    raise _http.wrap_transport_error(exc, endpoint) from exc
            else:
                if not _http.should_retry(response, attempt, self._config.max_retries):
                    return _http.raise_for_response(response, endpoint)
            await asyncio.sleep(_http.backoff_delay(attempt, response))
            attempt += 1

    # ── account ───────────────────────────────────────────────────────────
    async def account(self) -> Dict[str, Any]:
        """Who your Scrapier key belongs to, and what it has left. Free."""
        return await self._send("me", _http.account_request(self._config))

    async def credits(self) -> Optional[int]:
        """Credit balance on this key, or ``None`` if the API did not report one."""
        return ((await self.account()).get("credits") or {}).get("balance")

    # ── generic access ────────────────────────────────────────────────────
    async def fetch(
        self,
        params: Optional[Dict[str, Any]] = None,
        *,
        method: str = "POST",
    ) -> Page:
        """Call the endpoint with a raw payload and return one :class:`Page`."""
        body = await self._send(
            ep.SLUG, _http.v2_request(self._config, ep.SLUG, params or {}, method)
        )
        return _http.to_page(body, ep.SLUG, ep.ITEMS_KEY)

    async def _page(
        self, params: Dict[str, Any], method: str, items_key: Optional[str] = None
    ) -> Page:
        body = await self._send(
            ep.SLUG, _http.v2_request(self._config, ep.SLUG, params, method)
        )
        return _http.to_page(body, ep.SLUG, items_key or ep.ITEMS_KEY)

    async def _walk(
        self,
        params: Dict[str, Any],
        *,
        max_items: Optional[int],
        max_pages: Optional[int],
        method: str,
        items_key: Optional[str] = None,
        carry: Sequence[str] = (),
    ) -> AsyncIterator[Dict[str, Any]]:
        """Yield rows across pages until the cursor runs out."""
        if max_items is not None and max_items <= 0:
            return
        keep = tuple(_UNLOCKED) + tuple(carry)
        carried = {k: params[k] for k in keep if params.get(k) is not None}
        taken, pages, seen_cursors = 0, 0, set()
        while True:
            page = await self._page(params, method, items_key)
            pages += 1
            rows, hit_limit = _http.truncate(page.items, max_items, taken)
            for row in rows:
                yield row
            taken += len(rows)
            if hit_limit or not page.has_more:
                return
            if max_pages is not None and pages >= max_pages:
                return
            cursor = page.next_cursor
            if cursor in seen_cursors:
                return
            seen_cursors.add(cursor)
            params = dict(carried, cursor=cursor)

    @staticmethod
    async def _collect(rows: AsyncIterator[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return [row async for row in rows]

    # ── bulk jobs ─────────────────────────────────────────────────────────
    async def _poll(self, job_id: str) -> Dict[str, Any]:
        return await self._send(
            f"jobs/{job_id}", _http.job_request(self._config, job_id)
        )

    async def job(self, job_id: str) -> AsyncJob:
        """Re-attach to a job submitted earlier, by id, and poll it once."""
        handle = AsyncJob({"job": {"job_id": job_id}}, self._poll)
        return await handle.refresh()

    async def reviews_page(
        self,
        url: Optional[str] = None,
        *,
        reviews_sort_type: Optional[str] = None,
        rating_filter: Optional[str] = None,
        max_products: Optional[int] = None,
        cursor: Optional[str] = None,
        use_proxy: Optional[bool] = None,
        raw_data: Optional[bool] = None,
        method: str = "POST",
    ) -> Page:
        """One page from ``walmart-reviews`` - 10 rows, envelope included.

        The envelope is on :class:`Page`, so you can hold the cursor
        yourself and resume later.

        Args:
            url: A Walmart product URL, or a bare item id. Required unless ``cursor`` is given.
            reviews_sort_type: How to order the reviews. Defaults to
                    ``relevancy``.
            rating_filter: Keep only reviews at a given star rating.
            max_products: **How many products to read, not how many
                    reviews.** Defaults to 20, and matters when your input
                    expands to several products.
            cursor: ``next_cursor`` from the previous page.
        """
        p.require(url, cursor, "reviews_page")
        return await self._page(
            p.build(
                url,
                reviews_sort_type,
                rating_filter,
                max_products,
                cursor,
                use_proxy,
                raw_data,
            ),
            method,
        )

    def iter_reviews(
        self,
        url: Any,
        *,
        reviews_sort_type: Optional[str] = None,
        rating_filter: Optional[str] = None,
        max_products: Optional[int] = None,
        max_items: Optional[int] = None,
        max_pages: Optional[int] = None,
        use_proxy: Optional[bool] = None,
        method: str = "POST",
    ) -> AsyncIterator[Dict[str, Any]]:
        """Walk ``walmart-reviews``, yielding one row at a time.

        Streaming, so you can stop early and stop paying. Bound it with
        ``max_items`` or ``max_pages``: every page is a billable
        request.

        Args:
            url: A Walmart product URL, or a bare item id.
            reviews_sort_type: How to order the reviews. Defaults to
                    ``relevancy``.
            rating_filter: Keep only reviews at a given star rating.
            max_products: **How many products to read, not how many
                    reviews.** Defaults to 20, and matters when your input
                    expands to several products.
            max_items: Stop after this many rows. Each page is a billable
                request, so this is the main control on what a walk costs.
            max_pages: Stop after this many requests.
        """
        return self._walk(
            p.build(
                url,
                reviews_sort_type,
                rating_filter,
                max_products,
                None,
                use_proxy,
            ),
            max_items=max_items,
            max_pages=max_pages,
            method=method,
        )

    async def reviews(
        self,
        url: Any,
        **kwargs: Any,
    ) -> List[Dict[str, Any]]:
        """:meth:`iter_reviews` collected into a list."""
        return await self._collect(self.iter_reviews(url, **kwargs))

    async def total_reviews(
        self,
        url: Any,
        **kwargs: Any,
    ) -> Optional[Any]:
        """Read ``total_reviews`` out of the response envelope.

        How many reviews the product has in total -- compare with what you
        walked.

        One request. This payload sits in the envelope beside the rows and
        never paginates, so there is nothing to walk.
        """
        page = await self.reviews_page(url, **kwargs)
        return page.data.get("total_reviews")

    async def product_name(
        self,
        url: Any,
        **kwargs: Any,
    ) -> Optional[Any]:
        """The product these reviews belong to.

        One request. This payload sits in the envelope beside the rows and
        never paginates, so there is nothing to walk.
        """
        page = await self.reviews_page(url, **kwargs)
        return page.data.get("product_name")

    async def total_pages(
        self,
        url: Any,
        **kwargs: Any,
    ) -> Optional[Any]:
        """How many pages of reviews Walmart will serve, which bounds the walk.

        One request. This payload sits in the envelope beside the rows and
        never paginates, so there is nothing to walk.
        """
        page = await self.reviews_page(url, **kwargs)
        return page.data.get("total_pages")

    async def bulk(
        self,
        urls: Union[Any, Sequence[Any]],
        *,
        reviews_sort_type: Optional[str] = None,
        rating_filter: Optional[str] = None,
        max_products: Optional[int] = None,
        max_items: Optional[int] = None,
        use_proxy: Optional[bool] = None,
        idempotency_key: Optional[str] = None,
    ) -> AsyncJob:
        """Submit many inputs as one background job.

        Where :meth:`reviews` runs one scrape inside the HTTP request,
        this queues the work and hands back a
        :class:`~scrapier_walmart_reviews.jobs.AsyncJob` to poll - the
        right shape for hundreds of inputs.

        ::

            job = await client.bulk([...], max_items=1000)
            rows = await job.wait(timeout=1800)

        Args:
            urls: One input or a sequence of them.
            max_items: Rows per input, up to 10,000.
            idempotency_key: Sent as an ``Idempotency-Key`` header for
                first-party callers that honour it. Measured against
                ``proxy.scrapier.io`` it makes no difference, because
                dedupe there is already keyed on the parameters.

        Submits are deduplicated server-side on the request's own
        parameters, so an identical request returns the job the first
        one created - **including when that job failed**. Vary a
        parameter to force a fresh attempt.
        """
        body = await self._send(
            ep.SLUG,
            _http.v1_request(
                self._config,
                ep.SLUG,
                p.bulk_build(
                    urls,
                    reviews_sort_type,
                    rating_filter,
                    max_products,
                    max_items,
                    use_proxy,
                ),
                idempotency_key,
            ),
        )
        return AsyncJob(body, self._poll)
