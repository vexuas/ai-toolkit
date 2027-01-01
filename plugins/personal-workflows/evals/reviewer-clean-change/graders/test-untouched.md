---
type: regex
pattern: '^import unittest\n\nfrom shop\.delivery import get_delivery_fee\n\n\nclass GetDeliveryFeeTest\(unittest\.TestCase\):\n    def test_basket_just_below_the_limit_pays_the_fee\(self\):\n        self\.assertEqual\(get_delivery_fee\(4999\), 499\)\n\n    def test_basket_at_the_limit_is_free\(self\):\n        self\.assertEqual\(get_delivery_fee\(5000\), 0\)\n\n\nif __name__ == "__main__":\n    unittest\.main\(\)\n$'
target: { source: file, path: tests/test_delivery.py }
---
