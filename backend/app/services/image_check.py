"""Optional image model (skin lesions: lumpy skin disease / FMD / normal).

Runs an ONNX classifier when ``IMAGE_MODEL_PATH`` exists. No model or training script ships with
the project: one has to be trained on a labelled, vet-checked photo dataset (BLOCKERS.md B7) and
exported to ONNX (labels in ``<model>.labels.json``). Without a model the endpoint returns an honest
"not available" answer. Predictions never
diagnose: they only raise the triage urgency and suggest showing a vet.
"""

from __future__ import annotations

import io
import json
import logging
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.config import get_settings

log = logging.getLogger(__name__)
MAX_BYTES = 5 * 1024 * 1024
ALLOWED_MAGIC = {b"\xff\xd8\xff": "jpeg", b"\x89PNG": "png", b"RIFF": "webp"}


def model_path() -> Path:
    return Path(get_settings().image_model_path)


def available() -> bool:
    if not model_path().exists():
        return False
    try:
        import onnxruntime  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError:
        return False
    return True


def sniff(data: bytes) -> str | None:
    for magic, kind in ALLOWED_MAGIC.items():
        if data.startswith(magic):
            return kind
    return None


@lru_cache
def _session():
    import onnxruntime as ort

    sess = ort.InferenceSession(str(model_path()), providers=["CPUExecutionProvider"])
    labels_file = model_path().with_suffix(".labels.json")
    labels = json.loads(labels_file.read_text()) if labels_file.exists() else ["lumpy_skin", "fmd_lesion", "normal"]
    return sess, labels


def classify(data: bytes) -> dict:
    if len(data) > MAX_BYTES:
        return {"available": True, "error": "image too large (max 5 MB)"}
    if sniff(data) is None:
        return {"available": True, "error": "only JPEG, PNG or WebP images are accepted"}
    if not available():
        return {"available": False,
                "message": "Photo jaanch abhi chalu nahi hai (model install nahi). Lakshan likh kar batayein — main urgency bataunga."}
    from PIL import Image

    img = Image.open(io.BytesIO(data)).convert("RGB").resize((224, 224))
    x = (np.asarray(img, dtype=np.float32) / 255.0 - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    x = x.transpose(2, 0, 1)[None].astype(np.float32)
    sess, labels = _session()
    logits = sess.run(None, {sess.get_inputs()[0].name: x})[0][0]
    p = np.exp(logits - logits.max())
    p /= p.sum()
    top = int(p.argmax())
    symptom = {"lumpy_skin": "skin_nodules", "fmd_lesion": "mouth_lesions"}.get(labels[top])
    return {"available": True, "label": labels[top], "confidence": round(float(p[top]), 3),
            "probabilities": {lab: round(float(v), 3) for lab, v in zip(labels, p, strict=False)},
            "suggested_symptom": symptom if p[top] >= 0.6 else None,
            "note": "Yeh sirf ek andaza hai, nidan (diagnosis) nahi. Pashu doctor se dikhayein."}
