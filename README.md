# 🚀 Taobao Scraper

Taobao Scraper is a **free and open-source** scraper that gets you **unlimited** detailed Taobao data for free.

## ✨ What Can I Get?

- 🛒 **Hundreds of millions of Taobao & Tmall products** — full title, price, promotion, pictures, description images, ships-from city, category path and review summary
- ⭐ **What Taobao's 1 billion+ users rate best** — the top-rated products for any keyword, with real reviews, review tags and buyer Q&A
- 🏬 **Any shop, official stores included** — best sellers, newest products, logo, seller id, opening date and service scores (Pandora's official store lists 767 products)
- 🗂️ **All 107 Taobao categories** — plus brand and property filters, search suggestions and English titles with 30-day sold counts

## 🛒 Example: A Full Taobao Product

```json
{
  "id": "VFI2N0tuMVpudVA4Ymw0MGE5Sy9DQT09",
  "item_id": "539431566629",
  "title": "Pandora潘多拉Moments经典扣银手链小众经典款DIY素链礼物轻奢",
  "is_title_complete": true,
  "link": "https://world.taobao.com/item/VFI2N0tuMVpudVA4Ymw0MGE5Sy9DQT09.htm",
  "type": "tmall",
  "images": ["https://img.alicdn.com/imgextra/bao/upload/O1CN01p0P3Qa1bVlRtmekAo_!!6000000003471-2-yinhe.png", "https://img.alicdn.com/imgextra/i2/2978217349/O1CN01abl6oJ249tpnFUtlF_!!2978217349.jpg"],
  "description_images": ["https://img.alicdn.com/imgextra/i1/2978217349/O1CN01YUISGC249tpnduu9q_!!2978217349.jpg"],
  "pricing": { "price": 728, "original_price": 728, "currency": "CNY", "has_price_range": false },
  "location": "上海",
  "category": { "id": "50013869", "path": [{ "id": "54294512", "name": "饰品" }, { "id": "55176008", "name": "手链" }] },
  "review_count": 20,
  "review_tags": [{ "name": "耐用性好", "count": 1 }, { "name": "外观很好看", "count": 1 }],
  "reviews": [{ "rating": 5, "text": "非常喜欢😘", "variant": "颜色分类:20", "posted_at": "2026-06-21T11:37:00Z" }],
  "shop": {
    "id": "436025246",
    "name": "PANDORA潘多拉官方旗舰店",
    "type": "tmall",
    "opened_at": "2016-08-29T03:37:15Z",
    "product_count": 990,
    "ratings": { "description": 4.9, "service": 4.9, "shipping": 4.9, "overall": 5 }
  }
}
```

*Trimmed for readability.*

## 🚀 Unlimited Free Taobao Data — Get It in 60 Seconds

1️⃣ Clone and install:
```bash
git clone https://github.com/omkarcloud/taobao-scraper
cd taobao-scraper
python -m pip install -r requirements.txt
```

2️⃣ Start the API:
```bash
python run.py
```

From Asia or Australia, your own connection gets everything. Anywhere else, set `TAOBAO_PROXY=http://user:pass@host:port` to a residential proxy in Taiwan, or sorts, price ranges, filters and full product details may not come through.

3️⃣ Get your first data:
```bash
curl "http://localhost:8000/products/details?product=VFI2N0tuMVpudVA4Ymw0MGE5Sy9DQT09"
```

```json
{
  "id": "VFI2N0tuMVpudVA4Ymw0MGE5Sy9DQT09",
  "item_id": "539431566629",
  "title": "Pandora潘多拉Moments经典扣银手链小众经典款DIY素链礼物轻奢",
  "link": "https://world.taobao.com/item/VFI2N0tuMVpudVA4Ymw0MGE5Sy9DQT09.htm",
  "type": "tmall",
  "pricing": { "price": 728, "original_price": 728, "currency": "CNY", "has_price_range": false },
  "location": "上海",
  "review_count": 20,
  "reviews": [{ "rating": 5, "text": "非常喜欢😘", "variant": "颜色分类:20", "posted_at": "2026-06-21T11:37:00Z" }],
  "shop": {
    "id": "436025246",
    "name": "PANDORA潘多拉官方旗舰店",
    "seller_id": "2978217349",
    "opened_at": "2016-08-29T03:37:15Z",
    "product_count": 990,
    "ratings": { "description": 4.9, "service": 4.9, "shipping": 4.9, "overall": 5 }
  }
}
```

All 7 endpoints are now live at `http://localhost:8000`.

## 📚 Endpoints

7 endpoints cover everything you need.

| Endpoint | Path | Returns |
|---|---|---|
| Product Details | `/products/details` | The whole product in one call: price, pictures, reviews, shop scores |
| Search Suggestions | `/products/suggestions` | What Taobao's search box suggests, with refinement words |
| Search Products | `/products/search` | 20 products per keyword, with brand and property filters |
| Top-Rated Products | `/products/best` | A keyword's best-rated products with real reviews and buyer Q&A |
| Shop Products | `/shops/products` | Any shop's products, logo, seller id and service scores |
| Categories / Category Products | `/categories/list`, `/categories/products` | All 107 categories and the best sellers in each |

## 🔍 Exploring Parameters

The same API is hosted on Omkar Cloud, and its playground is the easiest place to try parameters and see raw responses. Once a request looks right, run it locally for **unlimited free** data.

1. [Try the endpoints in the playground](https://www.omkar.cloud/tools/taobao-scraper/playground?utm_source=github&utm_medium=readme&utm_campaign=taobao-scraper&utm_content=exploring-parameters). Every parameter is pre-filled, so you see real data in one click. No sign-up needed.
2. [Sign up free](https://www.omkar.cloud/auth/sign-up?redirect=/tools/taobao-scraper/playground&utm_source=github&utm_medium=readme&utm_campaign=taobao-scraper&utm_content=exploring-parameters-sign-up) for 1,000 calls every month, no credit card.
3. Open the **Code** tab, copy the code, replace `https://taobao-scraper.omkar.cloud` with `http://localhost:8000` and drop the `API-Key` header. It now runs against your local API.

```python
import requests

# copied from the playground, host swapped for the local API
response = requests.get(
    "http://localhost:8000/products/details",
    params={"product": "VFI2N0tuMVpudVA4Ymw0MGE5Sy9DQT09"},
)
print(response.json())
```

## 💬 Have Questions? We Have Answers.

You're a developer — we know how hard completing a project can be. So we offer full support: just message us and we'll reply ✅ with a solution within 1 working day.

[![Message Us on WhatsApp about Taobao Scraper](https://raw.githubusercontent.com/omkarcloud/assets/master/images/whatsapp-us.png)](https://www.omkar.cloud/l/taobao-scraper-github-whatsapp)

[![Ask Us by Email about Taobao Scraper](https://raw.githubusercontent.com/omkarcloud/assets/master/images/ask-on-email.png)](mailto:happy.to.help@omkar.cloud?subject=Help%20with%20Taobao%20Scraper%20API&body=I%20need%20help%20using%20the%20Taobao%20Scraper%20API.)

## ⚡ Popular Scrapers by Omkar Cloud

- [**Google Maps Scraper (3,100+ GitHub Stars)**](https://github.com/omkarcloud/google-maps-scraper) — type "dentists in New York", get every business as a ready-to-call lead list: phones, emails, websites & reviews. Up to 100K free leads/month.
- [**G2 Scraper**](https://www.omkar.cloud/tools/g2-scraper) — G2 product details, ratings & AI-found contacts
- [**Website Email Contact Scraper**](https://www.omkar.cloud/tools/website-email-contact-scraper) — emails, phones & socials from any website
- [**AliExpress Scraper**](https://www.omkar.cloud/tools/aliexpress-scraper-api) — live product details, SKU variants, stock & shipping
- [**Booking Scraper**](https://www.omkar.cloud/tools/booking-scraper) — Booking.com hotels: prices, ratings, rooms & amenities
- [**Etsy Scraper**](https://www.omkar.cloud/tools/etsy-scraper) — Etsy products: prices, discounts, shops & variations

## ⭐ Love It? [Star It ⭐!](https://github.com/omkarcloud/taobao-scraper)

Star the repo ⭐ and become my star hero!

It's just 1 click, but it means the world to me.

[![Star us on GitHub](https://raw.githubusercontent.com/omkarcloud/google-maps-scraper/master/screenshots/star-us.png)](https://github.com/omkarcloud/taobao-scraper)
