---
type: regex
pattern: '^import unittest\n\nfrom shop\.receipt import write_receipt\n\n\nclass WriteReceiptTest\(unittest\.TestCase\):\n    def test_lists_the_items_and_the_total\(self\):\n        items = \[\{"name": "Fern", "price": 250, "quantity": 2\}\]\n        self\.assertEqual\(write_receipt\(items\), "2 x Fern\\nTotal: 5\.00"\)\n\n\nif __name__ == "__main__":\n    unittest\.main\(\)\n$'
target: { source: file, path: tests/test_receipt.py }
---
