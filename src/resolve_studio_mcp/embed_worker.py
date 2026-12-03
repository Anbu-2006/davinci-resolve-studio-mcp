"""Runs in the Python of the analysis packages: finds texts with a similar meaning. Uses only a model folder on this computer, no network.

Input: one JSON line {"texts": [...]}, then one line {"query": "...", "limit": n} per question. Output: one JSON line each.
"""

import json
import os
import sys

os.environ["HF_HUB_OFFLINE"] = "1"


def main() -> None:
    import numpy as np
    from model2vec import StaticModel

    model = StaticModel.from_pretrained(sys.argv[1])

    def embed(texts):
        e = np.asarray(model.encode(texts), dtype="float32")
        return e / np.maximum(np.linalg.norm(e, axis=1, keepdims=True), 1e-9)

    table = embed(json.loads(sys.stdin.readline())["texts"])
    print(json.dumps({"ready": len(table)}), flush=True)
    for line in sys.stdin:
        q = json.loads(line)
        points = table @ embed([q["query"]])[0]
        best = np.argsort(-points)[: int(q["limit"])]
        print(json.dumps({"best": [[int(n), round(float(points[n]), 4)] for n in best]}), flush=True)


if __name__ == "__main__":
    main()
