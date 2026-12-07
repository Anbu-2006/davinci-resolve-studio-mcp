"""Runs in the Python of the analysis packages: finds texts with a similar meaning. Uses only a model folder on this computer, no network.

Input: one JSON line {"texts": [...]}, then one line {"query": "...", "limit": n} per question. Output: one JSON line each.
"""

import json
import os
import sys

FAR, SAME = 0.5, 0.95  # this model gives about 0.5 to texts that have nothing in common


def main() -> None:
    import numpy as np
    import onnxruntime
    from tokenizers import Tokenizer

    folder = sys.argv[1]
    tokens = Tokenizer.from_file(os.path.join(folder, "tokenizer.json"))
    tokens.enable_truncation(64)
    tokens.enable_padding()
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 2
    model = onnxruntime.InferenceSession(os.path.join(folder, "model_quantized.onnx"), options, providers=["CPUExecutionProvider"])
    inputs = {i.name for i in model.get_inputs()}

    def embed(texts):
        parts = []
        for i in range(0, len(texts), 64):
            rows = tokens.encode_batch(texts[i : i + 64])
            ids = np.array([r.ids for r in rows], dtype="int64")
            feed = {
                "input_ids": ids,
                "attention_mask": np.array([r.attention_mask for r in rows], dtype="int64"),
                "token_type_ids": np.zeros_like(ids),
            }
            parts.append(model.run(None, {k: v for k, v in feed.items() if k in inputs})[0][:, 0])
        e = np.concatenate(parts).astype("float32")
        return e / np.maximum(np.linalg.norm(e, axis=1, keepdims=True), 1e-9)

    table = embed(json.loads(sys.stdin.readline())["texts"])
    print(json.dumps({"ready": len(table)}), flush=True)
    for line in sys.stdin:
        q = json.loads(line)
        points = np.clip((table @ embed([q["query"]])[0] - FAR) / (SAME - FAR), 0, 1)
        best = np.argsort(-points)[: int(q["limit"])]
        print(json.dumps({"best": [[int(n), round(float(points[n]), 4)] for n in best]}), flush=True)


if __name__ == "__main__":
    main()
