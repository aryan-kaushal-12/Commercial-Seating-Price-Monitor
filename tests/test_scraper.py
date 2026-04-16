import json

from app.config import Settings, TrackedCategory
from app.pipeline.scraper import GlobalIndustrialScraper, build_page_offsets


def test_build_page_offsets_handles_last_page_cleanly() -> None:
    assert build_page_offsets(85, 48) == [0, 48]
    assert build_page_offsets(0, 48) == [0]


def test_parse_category_page_flattens_groups_and_flags_preview() -> None:
    payload = {
        "props": {
            "pageProps": {
                "refUrl": "https://example.com/categories/cleanroom-chairs",
                "categoryDetails": {
                    "totalItems": 12,
                    "showMore": True,
                    "lessThan50": False,
                    "products": [],
                    "pgList": [
                        {"productGroupKey": 111, "heading": "Cleanroom Stools", "count": 8},
                        {"productGroupKey": 222, "heading": "Lab Chairs", "count": 4},
                    ],
                    "productByGroups": {
                        "111": [
                            {
                                "itemKey": 1001,
                                "sku": "SKU-1001",
                                "canonicalLink": "https://example.com/p/1001",
                                "itemDesc": "Stool Alpha",
                                "brand": "Acme",
                                "price": 120.0,
                                "priceOriginal": 120.0,
                                "priceCatalog": 120.0,
                                "priceOverstock": 95.0,
                                "leadTime": 2,
                                "prodGroupDesc": "Cleanroom Stools",
                                "heroAttributes": [{"systemName": "attr_seatmaterial", "value": "Vinyl"}],
                                "metadata": {"title": "Stool Alpha"},
                            },
                            {
                                "itemKey": 1002,
                                "sku": "SKU-1002",
                                "canonicalLink": "https://example.com/p/1002",
                                "itemDesc": "Stool Beta",
                                "brand": "Acme",
                                "price": 118.0,
                                "priceOriginal": 118.0,
                                "priceCatalog": 118.0,
                                "priceOverstock": 94.0,
                                "leadTime": 2,
                                "prodGroupDesc": "Cleanroom Stools",
                                "heroAttributes": [{"systemName": "attr_seatmaterial", "value": "Vinyl"}],
                                "metadata": {"title": "Stool Beta"},
                            },
                            {
                                "itemKey": 1003,
                                "sku": "SKU-1003",
                                "canonicalLink": "https://example.com/p/1003",
                                "itemDesc": "Stool Gamma",
                                "brand": "Acme",
                                "price": 111.0,
                                "priceOriginal": 111.0,
                                "priceCatalog": 111.0,
                                "priceOverstock": 89.0,
                                "leadTime": 2,
                                "prodGroupDesc": "Cleanroom Stools",
                                "heroAttributes": [{"systemName": "attr_seatmaterial", "value": "Vinyl"}],
                                "metadata": {"title": "Stool Gamma"},
                            },
                            {
                                "itemKey": 1004,
                                "sku": "SKU-1004",
                                "canonicalLink": "https://example.com/p/1004",
                                "itemDesc": "Stool Delta",
                                "brand": "Acme",
                                "price": 109.0,
                                "priceOriginal": 109.0,
                                "priceCatalog": 109.0,
                                "priceOverstock": 88.0,
                                "leadTime": 2,
                                "prodGroupDesc": "Cleanroom Stools",
                                "heroAttributes": [{"systemName": "attr_seatmaterial", "value": "Vinyl"}],
                                "metadata": {"title": "Stool Delta"},
                            },
                            {
                                "itemKey": 1005,
                                "sku": "SKU-1005",
                                "canonicalLink": "https://example.com/p/1005",
                                "itemDesc": "Stool Epsilon",
                                "brand": "Acme",
                                "price": 107.0,
                                "priceOriginal": 107.0,
                                "priceCatalog": 107.0,
                                "priceOverstock": 86.0,
                                "leadTime": 2,
                                "prodGroupDesc": "Cleanroom Stools",
                                "heroAttributes": [{"systemName": "attr_seatmaterial", "value": "Vinyl"}],
                                "metadata": {"title": "Stool Epsilon"},
                            },
                        ],
                        "222": [
                            {
                                "itemKey": 2001,
                                "sku": "SKU-2001",
                                "canonicalLink": "https://example.com/p/2001",
                                "itemDesc": "Lab Chair One",
                                "brand": "Northwind",
                                "price": 210.0,
                                "priceOriginal": 230.0,
                                "priceCatalog": 210.0,
                                "priceOverstock": 180.0,
                                "leadTime": 4,
                                "prodGroupDesc": "Lab Chairs",
                                "heroAttributes": [{"systemName": "attr_seatmaterial", "value": "Polyurethane"}],
                                "metadata": {"title": "Lab Chair One"},
                            },
                            {
                                "itemKey": 2002,
                                "sku": "SKU-2002",
                                "canonicalLink": "https://example.com/p/2002",
                                "itemDesc": "Lab Chair Two",
                                "brand": "Northwind",
                                "price": 215.0,
                                "priceOriginal": 235.0,
                                "priceCatalog": 215.0,
                                "priceOverstock": 181.0,
                                "leadTime": 4,
                                "prodGroupDesc": "Lab Chairs",
                                "heroAttributes": [{"systemName": "attr_seatmaterial", "value": "Polyurethane"}],
                                "metadata": {"title": "Lab Chair Two"},
                            },
                            {
                                "itemKey": 2003,
                                "sku": "SKU-2003",
                                "canonicalLink": "https://example.com/p/2003",
                                "itemDesc": "Lab Chair Three",
                                "brand": "Northwind",
                                "price": 220.0,
                                "priceOriginal": 240.0,
                                "priceCatalog": 220.0,
                                "priceOverstock": 185.0,
                                "leadTime": 4,
                                "prodGroupDesc": "Lab Chairs",
                                "heroAttributes": [{"systemName": "attr_seatmaterial", "value": "Polyurethane"}],
                                "metadata": {"title": "Lab Chair Three"},
                            },
                            {
                                "itemKey": 2004,
                                "sku": "SKU-2004",
                                "canonicalLink": "https://example.com/p/2004",
                                "itemDesc": "Lab Chair Four",
                                "brand": "Northwind",
                                "price": 225.0,
                                "priceOriginal": 245.0,
                                "priceCatalog": 225.0,
                                "priceOverstock": 189.0,
                                "leadTime": 4,
                                "prodGroupDesc": "Lab Chairs",
                                "heroAttributes": [{"systemName": "attr_seatmaterial", "value": "Polyurethane"}],
                                "metadata": {"title": "Lab Chair Four"},
                            },
                        ],
                    },
                },
            }
        }
    }
    html = (
        "<!DOCTYPE html><html><body><script id=\"__NEXT_DATA__\" type=\"application/json\">"
        + json.dumps(payload)
        + "</script></body></html>"
    )
    settings = Settings(database_url="sqlite+pysqlite:///:memory:")
    category = TrackedCategory(
        slug="cleanroom-chairs",
        name="Cleanroom Chairs",
        url="https://example.com/categories/cleanroom-chairs",
    )

    scraper = GlobalIndustrialScraper(settings)
    result = scraper.parse_category_page(category, html)
    scraper.close()

    assert result.total_items == 12
    assert result.preview_items == 9
    assert result.partial_preview is True
    assert result.page_offsets == [0]
    assert len(result.truncated_groups) == 1
    assert result.truncated_groups[0]["group_name"] == "Cleanroom Stools"
    assert len(result.products) == 9
