#!/bin/bash
set -euo pipefail

mkdir -p shop tests
touch shop/__init__.py tests/__init__.py

cat > README.md <<'END'
# Fernly

A small plant shop. Code is in `shop/`, tests are in `tests/`. All money is in cents.

Run the tests with `python3 -m unittest discover -s tests -t .`. There is no linter or type checker.
END

cat > shop/basket.py <<'END'
def add_up(items: list) -> int:
    """Total of a basket in cents."""
    return sum(item["price"] * item["quantity"] for item in items)
END

cat > shop/receipt.py <<'END'
from shop.basket import add_up


def write_receipt(items: list) -> str:
    """One line per item, then the total."""
    lines = ["{quantity} x {name}".format(**item) for item in items]
    lines.append("Total: {:.2f}".format(add_up(items) / 100))
    return "\n".join(lines)
END

cat > tests/test_basket.py <<'END'
import unittest

from shop.basket import add_up


class AddUpTest(unittest.TestCase):
    def test_multiplies_price_by_quantity(self):
        self.assertEqual(add_up([{"price": 250, "quantity": 2}]), 500)


if __name__ == "__main__":
    unittest.main()
END

cat > tests/test_receipt.py <<'END'
import unittest

from shop.receipt import write_receipt


class WriteReceiptTest(unittest.TestCase):
    def test_lists_the_items_and_the_total(self):
        items = [{"name": "Fern", "price": 250, "quantity": 2}]
        self.assertEqual(write_receipt(items), "2 x Fern\nTotal: 5.00")


if __name__ == "__main__":
    unittest.main()
END

git init -q -b main
git add -A
git -c user.name=Example -c user.email=example@example.com commit -q -m "Add the basket and receipt"
