"""Embed exported SPEC chunk texts with BGE-M3 on a free Kaggle GPU (SPEC MVP step 4).

Run in a Kaggle notebook with Accelerator = GPU and Internet = On. Input: the dataset holding
``texts.jsonl`` and ``export_manifest.json`` written by ``msa-spec v3-retrieval-export``
(SYNTHETIC text only). Output in ``/kaggle/working``: ``vectors.npy`` (float32, one
L2-normalised 1024-d row per text, same order as ``texts.jsonl``) and ``vectors_meta.json``.
Download both and put them next to ``texts.jsonl``; ``msa-spec v3-retrieval --embedder
precomputed --vectors <dir>`` checks the texts hash before use.

The model revision is pinned to the one used locally (docs/data/README.md). To keep the GPU
idle time short, a first cell may download that revision to ``/kaggle/working/bge-m3``
(``huggingface_hub.snapshot_download``, ONNX files skipped); this script then loads it from
there.
"""

from __future__ import annotations

import glob
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

MODEL = "BAAI/bge-m3"
REVISION = "5617a9f61b028005a4858fdac845db406aefb181"
LOCAL_DIR = Path("/kaggle/working/bge-m3")  # filled by the optional download cell
MAX_SEQ_LENGTH = 512
BATCH = 64
FLOAT16_ABOVE = 100_000  # store float16 for large exports to halve the download (recorded)


def main() -> None:
    found = glob.glob("/kaggle/input/**/texts.jsonl", recursive=True)
    if len(found) != 1:
        sys.exit(f"expected exactly one texts.jsonl under /kaggle/input, found {found}")
    src = Path(found[0])
    data = src.read_bytes()
    texts = [json.loads(line)["text"] for line in data.decode("utf-8").splitlines()]
    print(f"{len(texts)} texts from {src}")

    try:
        import sentence_transformers  # noqa: F401
    except ImportError:
        pip = [sys.executable, "-m", "pip", "install", "-q", "sentence-transformers"]
        subprocess.check_call(pip)
    import numpy as np
    import torch
    from sentence_transformers import SentenceTransformer

    device = "cuda" if torch.cuda.is_available() else "cpu"
    if device != "cuda":
        print("WARNING: no GPU; set Accelerator = GPU in the notebook settings")
    if (LOCAL_DIR / "config.json").is_file():
        print(f"loading the pre-downloaded model from {LOCAL_DIR}")
        model = SentenceTransformer(str(LOCAL_DIR), device=device)
    else:
        model = SentenceTransformer(MODEL, revision=REVISION, device=device)
    model.max_seq_length = MAX_SEQ_LENGTH
    if device == "cuda":
        model.half()
    order = sorted(range(len(texts)), key=lambda i: -len(texts[i]))  # similar lengths per batch
    t0 = time.time()
    vecs = model.encode(
        [texts[i] for i in order],
        batch_size=BATCH,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=True,
    ).astype(np.float32)
    out = np.zeros_like(vecs)
    out[np.array(order)] = vecs
    seconds = round(time.time() - t0, 1)
    work = Path("/kaggle/working")
    stored = "float16" if len(texts) > FLOAT16_ABOVE else "float32"
    np.save(work / "vectors.npy", out.astype(stored))
    meta = {
        "model": MODEL,
        "revision": REVISION,
        "dimensions": int(out.shape[1]),
        "max_seq_length": MAX_SEQ_LENGTH,
        "device": torch.cuda.get_device_name(0) if device == "cuda" else "cpu",
        "dtype": f"{'float16' if device == 'cuda' else 'float32'} compute, {stored} stored",
        "normalized": True,
        "texts": len(texts),
        "texts_sha256": hashlib.sha256(data).hexdigest(),
        "seconds": seconds,
        "versions": {
            "torch": torch.__version__,
            "sentence_transformers": sentence_transformers_version(),
            "python": sys.version.split()[0],
        },
        "evidence_class": "SYNTHETIC",
    }
    (work / "vectors_meta.json").write_text(json.dumps(meta, indent=1) + "\n", "utf-8")
    print(f"done in {seconds} s: {out.shape} -> /kaggle/working/vectors.npy")


def sentence_transformers_version() -> str:
    import sentence_transformers

    return str(sentence_transformers.__version__)


if __name__ == "__main__":
    main()
