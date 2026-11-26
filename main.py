"""Use the scraper straight from Python, no server needed.

    python main.py

Each call validates its params with the same schema the API uses (so the
defaults apply) and returns the same JSON the API does, except that a list
keeps its `pagination` block instead of next / previous links. The results
are written to output/*.json.
"""
import json
import os

from taobao import api, schemas
from schema_fields import load_query

os.makedirs("output", exist_ok=True)


def run(schema_cls, impl, **params):
    data, error = load_query(schema_cls, {k: str(v) for k, v in params.items()})
    if error:
        raise ValueError(error)
    return impl(**data)


def save(name, data):
    path = os.path.join("output", name)
    with open(path, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"saved {path}")


if __name__ == "__main__":
    # One product, complete: full title, pictures, description images, price, ships-from city,
    # review count and tags, and its shop's scores (a Pandora Moments silver bracelet)
    save("products_details.json", run(schemas.ProductSchema, api.product_details, product='VFI2N0tuMVpudVA4Ymw0MGE5Sy9DQT09'))

    # What Taobao's search box suggests for a few typed letters, with refinement words
    save("products_suggestions.json", run(schemas.SuggestionsSchema, api.products_suggestions, query='pandora'))

    # 20 products for a keyword with price, promotion, picture and shop, plus brand and filter facets
    save("products_search.json", run(schemas.SearchSchema, api.products_search, query='necklace'))
