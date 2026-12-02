# Changelog

All notable changes to `scrapier-walmart-reviews` are recorded here.
This project follows [Semantic
Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-10-28

First release. Wraps the `walmart-reviews` endpoint.

### Added

- `WalmartReviews` and `AsyncWalmartReviews`, with identical surfaces.
- `reviews`, `iter_reviews` and `reviews_page`, bounded by `max_items` and `max_pages`, with a repeated-cursor guard so a server that re-serves a cursor cannot bill an endless loop.
- `bulk()` and `job()` for the v1 background job form, with `Job`/`AsyncJob` handles that poll, wait and reattach by id.
- A typed error hierarchy under `ScrapierError`, including `InsufficientCreditsError` carrying `.balance` and `.required`, and `RateLimitError` carrying `.retry_after`. 429/503/5xx and transport failures retry with jittered backoff; 400/401/404 and a 402 about the balance do not.
- `scrapier-walmart-reviews` command-line tool, JSON-only on stdout.
- `fetch()` as an escape hatch for parameters not yet wrapped.
- `py.typed`, so type checkers see the annotations.

### Renamed parameters

The wire name is kept in `_params.py` and nowhere else:

- `url` for the wire's `urls`.

### Notes on the API

Measured against the live endpoint and documented in the README rather
than smoothed over:

- **``syndication_source`` is the field people miss.** Walmart displays
reviews syndicated from manufacturers alongside its own, so a product
can show hundreds of reviews that were never written by a Walmart
customer. For a read on actual Walmart buyers, filter on it together
with ``verified_purchase``.

- **``max_products`` is a product cap, not a review cap.** Bound the
reviews with ``max_items``; ``max_products`` only matters when your
input resolves to more than one product.

- **Only ten reviews a page**, so a well-reviewed product costs real
requests. Check :meth:`total_reviews` and :meth:`total_pages` first --
Walmart caps the pages it will serve, so the total is usually not
reachable.

- **``productUrl`` and ``product_url`` are both present**, carrying the
same value in camelCase and snake_case, as is ``itemType`` amid
otherwise snake_case fields.

- ``features`` holds per-aspect ratings when the product has them, which
is a more useful signal than the overall star count.

[0.1.0]: https://github.com/devscraper-007/scrapier-walmart-reviews/releases/tag/v0.1.0
