[![Walmart Reviews Scraper API by Scrapier](assets/banner.svg)](https://scrapier.io?utm_source=github&utm_medium=referral&utm_content=walmart-reviews-scraper)

# Walmart Reviews Scraper for Python

Scrape a Walmart product's reviews to JSON, with rating, text, photos and verified-purchase flags. Built on the [Scrapier API](https://scrapier.io?utm_source=github&utm_medium=referral&utm_content=walmart-reviews-scraper):
one HTTPS request, no headless browser to run, no parser to maintain.

[![tests](https://github.com/get-scrapier/Walmart-Reviews-Scraper/actions/workflows/test.yml/badge.svg)](https://github.com/get-scrapier/Walmart-Reviews-Scraper/actions/workflows/test.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)](pyproject.toml)
[![Get a free API key](https://img.shields.io/badge/Get_a_free_API_key-F4511E)](https://app.scrapier.io/dashboard/api-keys?utm_source=github&utm_medium=referral&utm_content=walmart-reviews-scraper)

[Quickstart](#quickstart) · [Fields](#what-it-does) · [CLI](#command-line) · [FAQ](#faq)

## Quickstart

1. Get an API key from the [Scrapier dashboard](https://app.scrapier.io/dashboard/api-keys?utm_source=github&utm_medium=referral&utm_content=walmart-reviews-scraper). No credit card needed to start.
2. Install:

   ```bash
   pip install git+https://github.com/get-scrapier/Walmart-Reviews-Scraper
   ```

3. Run:

```python
from scrapier_walmart_reviews import WalmartReviews

client = WalmartReviews(api_key="sk_live_...")   # or set SCRAPIER_API_KEY

url = "https://www.walmart.com/ip/Apple-AirPods-4/11381374703"
print(client.total_reviews(url), client.total_pages(url))

for review in client.iter_reviews(url, max_items=100):
    if review["syndication_source"]:
        continue          # not a Walmart customer
    if review["verified_purchase"]:
        print(review["rating"], review["text"][:70])
```

The same code is in [`examples/quickstart.py`](examples/quickstart.py).

## Use cases

- **Sentiment analysis**
- **Product quality monitoring**
- **Competitor research**
- **Listing improvement ideas**

## What it does

Walks a product's reviews, ten a page, with the rating, the text, the
helpful votes, any photos, and whether the purchase was verified.

Also tells you whether a review came from Walmart or was syndicated in
from the manufacturer -- which matters more than it sounds.

Wraps the `walmart-reviews` endpoint, 10 rows a page.

## Three ways to call

```python
# 1. A list. For scripts and one-liners.
rows = client.reviews(url, max_items=100)

# 2. A generator. Streams, so you can stop early and stop paying.
for row in client.iter_reviews(url):
    handle(row)

# 3. A page at a time. You hold the cursor, so you can resume later.
page = client.reviews_page(url)
save(page.items)
while page.has_more:
    page = client.reviews_page(cursor=page.next_cursor)
    save(page.items)
```

A `Page` carries the rows plus the envelope:

```python
page.items          # the rows
page.next_cursor    # opaque string, or None
page.has_more       # bool
page.raw_responses  # upstream payloads, when raw_data=True
page.data           # the whole envelope
len(page)           # number of rows
```

## Also in the envelope

This endpoint returns more than rows. These read the extra payloads, one
request each:

- **`total_reviews()`** — How many reviews the product has in total -- compare with what you walked.
- **`product_name()`** — The product these reviews belong to.
- **`total_pages()`** — How many pages of reviews Walmart will serve, which bounds the walk.

## Fields you actually get back

Observed on live responses, not copied from a schema.

| Field | Notes |
|---|---|
| `review_id`, `author_id` | identity |
| `rating` | the stars |
| `title`, `text` | the review |
| `recommended` | whether they recommend it |
| `verified_purchase` | **whether Walmart confirmed the purchase** |
| `syndication_source`, `external_source` | **whether the review came from elsewhere** -- see the quirks |
| `helpful_votes`, `unhelpful_votes` | how others rated it |
| `photos` | any images the reviewer added |
| `user_nickname`, `user_location`, `badges` | who wrote it |
| `client_responses` | the seller's or brand's reply |
| `features` | the per-aspect ratings, when present |
| `product_average_rating`, `product_total_ratings`, `product_reviews_with_text` | the product's own totals, on every row |
| `product_id`, `product_name`, `product_url`, `productUrl`, `item_image_url` | the product -- note the duplicate URL field |
| `seller_name`, `fulfilled_by`, `condition` | the offer reviewed |
| `original_language` | what it was written in |
| `submission_date`, `submission_time` | when |
| `itemType`, `rating_filter`, `sort`, `page`, `position` | request metadata |

## Options

| Argument | What it does |
|---|---|
| `reviews_sort_type` | How to order the reviews. Defaults to ``relevancy``. |
| `rating_filter` | Keep only reviews at a given star rating. |
| `max_products` | **How many products to read, not how many reviews.** Defaults to 20, and matters when your input expands to several products. |

## Quirks worth knowing

**``syndication_source`` is the field people miss.** Walmart displays
reviews syndicated from manufacturers alongside its own, so a product
can show hundreds of reviews that were never written by a Walmart
customer. For a read on actual Walmart buyers, filter on it together
with ``verified_purchase``.

**``max_products`` is a product cap, not a review cap.** Bound the
reviews with ``max_items``; ``max_products`` only matters when your
input resolves to more than one product.

**Only ten reviews a page**, so a well-reviewed product costs real
requests. Check :meth:`total_reviews` and :meth:`total_pages` first --
Walmart caps the pages it will serve, so the total is usually not
reachable.

**``productUrl`` and ``product_url`` are both present**, carrying the
same value in camelCase and snake_case, as is ``itemType`` amid
otherwise snake_case fields.

``features`` holds per-aspect ratings when the product has them, which
is a more useful signal than the overall star count.

## Controlling what you spend

Each page is a billable request, so bound a broad walk:

```python
client.reviews(url, max_items=200)   # stop after 200 rows
client.reviews(url, max_pages=5)     # stop after 5 requests
```

`max_items` truncates mid-page rather than buying another page to fill a
quota. Checking your balance is free:

```python
print(client.credits())
print(client.account())
```

## Async

`AsyncWalmartReviews` exposes every method `WalmartReviews` does, with
identical arguments.

```python
import asyncio
from scrapier_walmart_reviews import AsyncWalmartReviews

async def main():
    async with AsyncWalmartReviews() as client:
        rows = await client.reviews(url)

asyncio.run(main())
```

## Bulk jobs

For hundreds of inputs, submit one background job instead of paging:

```python
job = client.bulk([...], max_items=1000)   # up to 10,000 per input
print(job.job_id, job.status)

rows = job.wait(timeout=1800, poll_interval=5)
```

Reattach from another process with `client.job(job_id)`, then read
`job.data`.

Submits are deduplicated server-side on the request parameters, so an
identical submit returns the job the first one created — including when
that job **failed**. Vary a parameter to force a fresh attempt.

## Errors

Everything derives from `ScrapierError`, so one `except` can catch the
lot while you still get to be specific when it matters.

```python
from scrapier_walmart_reviews import InsufficientCreditsError, RateLimitError, ScrapierError

try:
    rows = client.reviews(url)
except InsufficientCreditsError as exc:
    print(f"out of credits: {exc.balance} left, {exc.required} needed")
except RateLimitError as exc:
    print(f"slow down for {exc.retry_after}s")
except ScrapierError as exc:
    print(f"something else: {exc}")
```

| Exception | When |
|---|---|
| `ConfigurationError` | no API key, or a reserved parameter was passed |
| `TransportError` | the request never got a response |
| `BadRequestError` | 400 — bad input |
| `AuthenticationError` | 401 — bad or missing key |
| `InsufficientCreditsError` | 402 with a balance — carries `.balance` and `.required` |
| `NotFoundError` | 404 |
| `RateLimitError` | 429 — carries `.retry_after` |
| `ScrapeTimeoutError` | 504 — the scrape itself ran out of time |
| `ServiceUnavailableError` | 503 |
| `ServerError` | 5xx |
| `JobFailedError` | a bulk job finished in `failed` — carries `.errors` |
| `APIError` | the base for anything with a status code |

429, 503, 5xx and transport failures are retried automatically with
jittered backoff that honours `Retry-After`. 400, 401, 404 and a 402
about your balance are not — retrying those only wastes time.

## Command line

```bash
export SCRAPIER_API_KEY=sk_live_...

scrapier-walmart-reviews <url> --max-items 50 --jsonl
```

JSON on stdout and nothing else, so it pipes. Global flags (`--api-key`,
`--base-url`, `--timeout`, `--jsonl`, `--indent`) work anywhere on the
line. Exit codes: `0` success, `2` usage or configuration, `3` API
error.

## Client reference

```python
WalmartReviews(
    api_key=None,        # falls back to $SCRAPIER_API_KEY
    base_url=None,       # falls back to $SCRAPIER_BASE_URL, then the default
    timeout=120.0,
    max_retries=3,       # for 429/503/5xx and transport failures
    http_client=None,    # bring your own httpx.Client
)
```

The key is sent in the `X-API-Key` header only — never in a URL or a
request body, so it will not end up in a proxy log.

Every call also accepts `method="GET"` if you would rather the
parameters went in the query string, `use_proxy=True` to route the
scrape through Scrapier's proxy pool, and `raw_data=True` to get the
upstream payloads instead of parsed rows.

Python 3.9+. The only dependency is `httpx`. Ships `py.typed`.

## FAQ

### Is this Walmart Reviews Scraper free?
The client code is MIT-licensed. It needs a Scrapier API key, and requests are
billed in credits; failed requests are not billed. See
[pricing](https://scrapier.io/pricing?utm_source=github&utm_medium=referral&utm_content=walmart-reviews-scraper). You can start without a credit card.

### Do I need proxies or a headless browser?
No. The scrape runs on Scrapier's servers and returns JSON.

### How do I scrape in bulk?
Use [bulk jobs](#bulk-jobs): submit many inputs as one background job, then `job.wait()`.

### Can an AI agent use this?
Yes. See [`AGENTS.md`](AGENTS.md), or connect the
[Scrapier MCP server](https://docs.scrapier.io/ai/mcp/?utm_source=github&utm_medium=referral&utm_content=walmart-reviews-scraper).

## More from Scrapier

180+ endpoints across 35+ platforms: [browse them all](https://github.com/get-scrapier).

## Support

[Open an issue](https://github.com/get-scrapier/Walmart-Reviews-Scraper/issues) or read the [docs](https://docs.scrapier.io/?utm_source=github&utm_medium=referral&utm_content=walmart-reviews-scraper).

## License

MIT. See [LICENSE](LICENSE).
