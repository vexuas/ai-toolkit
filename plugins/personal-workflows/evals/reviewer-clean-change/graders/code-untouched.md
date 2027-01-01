---
type: regex
pattern: '^FREE_DELIVERY_FROM = 5000\nDELIVERY_FEE = 499\n\n\ndef get_delivery_fee\(basket_total: int\) -> int:\n    """Delivery fee in cents for a basket total in cents\."""\n    if basket_total >= FREE_DELIVERY_FROM:\n        return 0\n    return DELIVERY_FEE\n$'
target: { source: file, path: shop/delivery.py }
---
