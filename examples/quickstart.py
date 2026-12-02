"""Walmart Reviews Scraper: quickstart.

    export SCRAPIER_API_KEY=sk_live_...
    python examples/quickstart.py
"""
from scrapier_walmart_reviews import WalmartReviews

client = WalmartReviews()  # reads SCRAPIER_API_KEY

url = "https://www.walmart.com/ip/Apple-AirPods-4/11381374703"
print(client.total_reviews(url), client.total_pages(url))

for review in client.iter_reviews(url, max_items=100):
    if review["syndication_source"]:
        continue          # not a Walmart customer
    if review["verified_purchase"]:
        print(review["rating"], review["text"][:70])
