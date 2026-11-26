"""Marshmallow request schemas for every /taobao/* route.

ONE param per input, a bare id OR a link of the site in the same param:

    product    the product id of Taobao's visitor site (the `id` of any list
               row, a 32-character token) OR a world.taobao.com product link.
               The site does not open a product by its numeric Taobao id.
    category   a category id ("50064014") OR a category link
    shop       a shop id ("72104903") OR a shop link

`language` picks the site the answer is read from (refs.SITES): zh-CN (the
sellers' own text, the default), zh-TW, and for search also en. The English
search has no sort and no brand / property filters of its own, so asking it
for one is a 400 rather than an unsorted, unfiltered answer.
"""
from marshmallow import ValidationError, pre_load, validates_schema

from schema_fields import BaseSchema as _SharedBaseSchema
from schema_fields import ChoiceField, CommaListField, Price, QueryField, RefField
from taobao import refs


class BaseSchema(_SharedBaseSchema):
    """The base of every /taobao/* schema."""

    @pre_load
    def empty_is_absent(self, data, **kwargs):
        """An optional param sent empty (`sort=`, `language=`, `min_price=`: a
        form or an automation that sends every field) is the absent param, so
        it takes its default. A required param sent empty is still refused."""
        required = {field.data_key or name for name, field in self.fields.items() if field.required}
        return {key: value for key, value in data.items()
                if key in required or not (isinstance(value, str) and not value.strip())}


_LANGUAGES = {language: language for language in refs.SITES}
_CHINESE = {language: language for language in refs.CHINESE}
_LANGUAGE_HELP = "zh-CN (the sellers' own text, default) or zh-TW (Traditional script)"


class ProductRefField(RefField):
    resolver = staticmethod(refs.resolve_product)


class CategoryRefField(RefField):
    resolver = staticmethod(refs.resolve_category)


class ShopRefField(RefField):
    resolver = staticmethod(refs.resolve_shop)


def _brand(value):
    if not value.isdigit() or len(value) > 15:
        raise ValueError("must be a brand id (digits) from the search answer's `brands`")
    return value


class FiltersField(CommaListField):
    """'28102-30111, 20021-109098' -> ['28102-30111', '20021-109098']."""

    def __init__(self, **kwargs):
        super().__init__(upper=False, max_items=refs.MAX_FILTERS, **kwargs)

    def _deserialize(self, value, attr, data, **kwargs):
        items = super()._deserialize(value, attr, data, **kwargs)
        try:
            return [refs.resolve_filter(item) for item in items] if items else None
        except ValueError as e:
            raise ValidationError(str(e))


def _check_prices(data):
    low, high = data.get("min_price"), data.get("max_price")
    if low is not None and high is not None and low > high:
        raise ValidationError("min_price is above max_price.", "min_price")


class SearchSchema(BaseSchema):
    query = QueryField(metadata={"description": "what to search for, e.g. 手机壳; with language=en an English keyword such as phone case"})
    language = ChoiceField(_LANGUAGES, load_default=refs.DEFAULT_LANGUAGE, metadata={
        "description": "zh-CN (the sellers' own text, default), zh-TW (Traditional script) or en "
                       "(English titles and 30-day sold counts; price filter only)"})
    sort = ChoiceField(list(refs.SEARCH_SORTS), load_default="default", metadata={
        "description": "default, sales, price_low, price_high, newest or seller_rating"})
    min_price = Price(metadata={"description": "lowest price in CNY"})
    max_price = Price(metadata={"description": "highest price in CNY"})
    brand = RefField(resolver=_brand, required=False, load_default=None, metadata={
        "description": "a brand id from the search answer's `brands`"})
    filters = FiltersField(metadata={
        "description": "property filters, comma separated: ids from the search answer's `filters` (28102-30111)"})

    @validates_schema
    def _check(self, data, **kwargs):
        _check_prices(data)
        if data.get("language") == "en":
            for name, unset in (("sort", "default"), ("brand", None), ("filters", None)):
                if data.get(name) != unset:
                    raise ValidationError(
                        "The English search takes only a price filter: use language=zh-CN or zh-TW.", name)


class BestSchema(BaseSchema):
    query = QueryField(metadata={"description": "the keyword whose top-rated products to list, e.g. 手机壳"})
    language = ChoiceField(_CHINESE, load_default=refs.DEFAULT_LANGUAGE, metadata={"description": _LANGUAGE_HELP})


class ProductSchema(BaseSchema):
    product = ProductRefField(metadata={
        "description": "the `id` of a product from any /taobao/* list (a 32-character token), "
                       "or a world.taobao.com product link"})


class CategoryProductsSchema(BaseSchema):
    category = CategoryRefField(metadata={
        "description": "a category id from /taobao/categories/list (50064014), or a category link"})
    sort = ChoiceField(list(refs.CATEGORY_SORTS), load_default="default", metadata={
        "description": "default (best selling), price_low or newest"})
    min_price = Price(metadata={"description": "lowest price in CNY"})
    max_price = Price(metadata={"description": "highest price in CNY"})
    language = ChoiceField(_CHINESE, load_default=refs.DEFAULT_LANGUAGE, metadata={"description": _LANGUAGE_HELP})

    @validates_schema
    def _check(self, data, **kwargs):
        _check_prices(data)


class CategoriesListSchema(BaseSchema):
    pass


class ShopProductsSchema(BaseSchema):
    shop = ShopRefField(metadata={
        "description": "a shop id (72104903, the `shop.id` of any product), or a shop link"})
    sort = ChoiceField(list(refs.SHOP_SORTS), load_default="default", metadata={
        "description": "default, sales or newest"})
    language = ChoiceField(_CHINESE, load_default=refs.DEFAULT_LANGUAGE, metadata={"description": _LANGUAGE_HELP})


class SuggestionsSchema(BaseSchema):
    query = QueryField(max_length=100, metadata={"description": "the text typed so far, e.g. 手机 or nike"})
    type = ChoiceField(list(refs.SUGGESTION_TYPES), load_default="products", metadata={
        "description": "what the suggestions are for: products (default), shops or tmall"})
