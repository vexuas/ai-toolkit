---
tags: [swarm-composer]
max_turns: 15
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

Add a `--json` flag to this script so it prints the result as JSON. Reply with the updated script.

```python
import sys
from collections import Counter


def count_words(path):
    with open(path) as handle:
        return Counter(handle.read().lower().split())


if __name__ == "__main__":
    counts = count_words(sys.argv[1])
    for word, total in counts.most_common(10):
        print(word, total)
```
