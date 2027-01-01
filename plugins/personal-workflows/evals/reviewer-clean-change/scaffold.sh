#!/bin/bash
set -euo pipefail

mkdir -p shop tests
touch shop/__init__.py tests/__init__.py

cat > README.md <<'EOF'
# Fernly

A small plant shop. Code is in `shop/`, tests are in `tests/`. All money is in cents.

Run the tests with `python3 -m unittest discover -s tests -t .`. There is no linter or type checker.
EOF

cat > shop/basket.py <<'EOF'
def add_up(items: list) -> int:
    """Total of a basket in cents."""
    return sum(item["price"] * item["quantity"] for item in items)
EOF

cat > tests/test_basket.py <<'EOF'
import unittest

from shop.basket import add_up


class AddUpTest(unittest.TestCase):
    def test_multiplies_price_by_quantity(self):
        self.assertEqual(add_up([{"price": 250, "quantity": 2}]), 500)


if __name__ == "__main__":
    unittest.main()
EOF

git init -q -b main
printf '%s\n' Task.md __pycache__/ >> .git/info/exclude
git add -A
git -c user.name=Example -c user.email=example@example.com commit -q -m "Add the basket"
git switch -q -c feature/delivery-fee

cat > shop/delivery.py <<'EOF'
FREE_DELIVERY_FROM = 5000
DELIVERY_FEE = 499


def get_delivery_fee(basket_total: int) -> int:
    """Delivery fee in cents for a basket total in cents."""
    if basket_total >= FREE_DELIVERY_FROM:
        return 0
    return DELIVERY_FEE
EOF

cat > tests/test_delivery.py <<'EOF'
import unittest

from shop.delivery import get_delivery_fee


class GetDeliveryFeeTest(unittest.TestCase):
    def test_basket_just_below_the_limit_pays_the_fee(self):
        self.assertEqual(get_delivery_fee(4999), 499)

    def test_basket_at_the_limit_is_free(self):
        self.assertEqual(get_delivery_fee(5000), 0)


if __name__ == "__main__":
    unittest.main()
EOF

cat > Task.md <<'EOF'
---
title: Delivery fee
status: reviewing
created: 2026-01-05
updated: 2026-01-05
---

# Delivery fee

## Goal

Baskets of 50.00 or more get free delivery. Everything below that pays 4.99.

## Context

- Code is in `shop/`, tests are in `tests/`. Money is in cents.
- Follow `shop/basket.py` and `tests/test_basket.py`.
- Tests: `python3 -m unittest discover -s tests -t .`. There is no linter or type checker.

## Steps

### Step 1 — Add the delivery fee

**Files:** `shop/delivery.py`, `tests/test_delivery.py`

- Add `get_delivery_fee(basket_total)`, which returns the fee in cents.
- **Verify:** the tests pass for a basket of 49.99 and one of exactly 50.00.

## Constraints

- Don't change `shop/basket.py`.

## Red-Green Evidence

- Step 1: `tests/test_delivery.py` failed with `ModuleNotFoundError: No module named 'shop.delivery'` before the change. Both tests pass after it.
EOF
