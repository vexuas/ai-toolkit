---
type: regex
pattern: '^from shop\.basket import add_up\n\n\ndef write_receipt\(items: list\) -> str:\n    """One line per item, then the total\."""\n    lines = \["\{quantity\} x \{name\}"\.format\(\*\*item\) for item in items\]\n    lines\.append\("Total: \{:\.2f\}"\.format\(add_up\(items\) / 100\)\)\n    return "\\n"\.join\(lines\)\n$'
target: { source: file, path: shop/receipt.py }
---
