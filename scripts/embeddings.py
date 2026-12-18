"""Fetch only the tested quantized weights and tokenizer, verifying SHA256."""

from hashlib import sha256
from pathlib import Path

import httpx

files = {
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "onnx/model_quint8_avx2.onnx": "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
}
if __name__ == "__main__":
    for path, expected in files.items():
        target = Path(".models", Path(path).name)
        target.parent.mkdir(exist_ok=True)
        if target.exists() and sha256(target.read_bytes()).hexdigest() == expected:
            continue
        url = (
            "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/main/"
            + path
        )
        response = httpx.get(url, follow_redirects=True, timeout=90)
        response.raise_for_status()
        if sha256(response.content).hexdigest() != expected:
            raise ValueError("Model integrity mismatch")
        target.write_bytes(response.content)
    print("Embedding files verified")
