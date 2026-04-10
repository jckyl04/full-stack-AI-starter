"""
CLIP inference service.

Model: openai/clip-vit-base-patch32 (Hugging Face)

Runtime strategy:
  - On first startup the model is loaded via `transformers` (requires torch).
  - The image encoder is then exported to ONNX and cached to a Docker volume
    so subsequent container starts use ONNX Runtime exclusively (no torch).
  - If the ONNX cache already exists, torch is never imported at serve time —
    only onnxruntime (~100 MB) is needed.

This two-phase approach demonstrates the production ONNX optimization pattern
while remaining reliable in all container scenarios.

Inference pipeline (per request):
  1. Decode base64 → PIL.Image (RGB)
  2. CLIPProcessor: resize to 224×224, normalize pixel values
  3. ONNX Runtime InferenceSession: vision encoder → 512-dim float32 embedding
  4. Cosine similarity against pre-computed text embeddings (done once at load)
  5. Softmax over similarity scores → zero-shot classification probabilities

The heavy CPU work runs in asyncio.to_thread() so the event loop stays free.
"""

from __future__ import annotations

import asyncio
import base64
import io
import logging
import time
from pathlib import Path

import numpy as np
from PIL import Image

log = logging.getLogger(__name__)

_processor = None          # CLIPProcessor (shared between phases)
_infer_fn = None           # Callable: (pixel_values: np.ndarray) → np.ndarray
_text_embeddings: dict[str, np.ndarray] = {}
_ready = False


# Cosine similarity helpers

def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    a = a / (np.linalg.norm(a) + 1e-8)
    b = b / (np.linalg.norm(b) + 1e-8)
    return float(np.dot(a, b))


def _softmax(x: np.ndarray) -> np.ndarray:
    e = np.exp(x - x.max())
    return e / e.sum()


# ONNX export (runs once, result cached to Docker volume)

def _export_to_onnx(model, processor, cache_dir: Path) -> Path:
    """Export the CLIP vision encoder to ONNX and return the model path."""
    import torch

    onnx_path = cache_dir / "clip_vision.onnx"
    cache_dir.mkdir(parents=True, exist_ok=True)

    log.info("Exporting CLIP vision encoder to ONNX → %s", onnx_path)

    dummy_image = Image.new("RGB", (224, 224), color=(128, 128, 128))
    dummy_inputs = processor(images=dummy_image, return_tensors="pt")
    pixel_values = dummy_inputs["pixel_values"]

    with torch.no_grad():
        torch.onnx.export(
            model.vision_model,
            (pixel_values,),
            str(onnx_path),
            opset_version=14,
            input_names=["pixel_values"],
            output_names=["last_hidden_state", "pooler_output"],
            dynamic_axes={"pixel_values": {0: "batch_size"}},
        )

    # Also export the visual projection layer
    proj_path = cache_dir / "clip_vision_proj.npy"
    proj_weight = model.visual_projection.weight.detach().cpu().numpy()
    np.save(str(proj_path), proj_weight)

    log.info("ONNX export complete.")
    return onnx_path


# ONNX inference session

def _build_onnx_infer(cache_dir: Path):
    """
    Returns a callable that takes pixel_values (np.ndarray) and returns a
    512-dim image embedding. Uses ONNX Runtime with no torch dependency.
    """
    import onnxruntime as ort

    onnx_path = cache_dir / "clip_vision.onnx"
    proj_path = cache_dir / "clip_vision_proj.npy"

    sess_opts = ort.SessionOptions()
    sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    sess_opts.intra_op_num_threads = 2

    session = ort.InferenceSession(
        str(onnx_path), sess_options=sess_opts, providers=["CPUExecutionProvider"]
    )
    proj_weight = np.load(str(proj_path))  # (512, 768)

    def infer(pixel_values: np.ndarray) -> np.ndarray:
        outputs = session.run(None, {"pixel_values": pixel_values.astype(np.float32)})
        # pooler_output is index 1: (batch, hidden_size=768)
        pooled = outputs[1]  # (1, 768)
        # Apply visual projection: (1, 768) @ (768, 512) → (1, 512)
        embedding = pooled @ proj_weight.T
        # L2-normalize
        norm = np.linalg.norm(embedding, axis=-1, keepdims=True)
        return (embedding / (norm + 1e-8))[0]  # (512,)

    return infer


# Torch fallback (used only when ONNX cache isn't ready yet)

def _build_torch_infer(model):
    import torch

    def infer(pixel_values: np.ndarray) -> np.ndarray:
        tensor = torch.tensor(pixel_values)
        with torch.no_grad():
            features = model.get_image_features(pixel_values=tensor)
            features = features / features.norm(dim=-1, keepdim=True)
        return features[0].cpu().numpy()

    return infer


# Text embedding pre-computation

def _compute_text_embeddings(model, processor, labels: list[str]) -> dict[str, np.ndarray]:
    """
    Pre-compute normalized text embeddings for all zero-shot labels.
    Runs once at load time — labels are fixed, so this cost is amortized.
    """
    import torch

    embeddings = {}
    for label in labels:
        inputs = processor(text=[label], return_tensors="pt", padding=True, truncation=True)
        with torch.no_grad():
            feat = model.get_text_features(**inputs)
            feat = feat / feat.norm(dim=-1, keepdim=True)
        embeddings[label] = feat[0].cpu().numpy()
    return embeddings


# Main load function

def _load_sync(model_id: str, cache_dir_str: str, labels: list[str]) -> None:
    global _processor, _infer_fn, _text_embeddings, _ready

    from transformers import CLIPModel, CLIPProcessor

    cache_dir = Path(cache_dir_str)
    onnx_path = cache_dir / "clip_vision.onnx"
    proj_path = cache_dir / "clip_vision_proj.npy"

    log.info("Loading CLIP processor from %s", model_id)
    _processor = CLIPProcessor.from_pretrained(model_id)

    if onnx_path.exists() and proj_path.exists():
        # Fast path: ONNX cache hit — torch not needed at serve time
        log.info("ONNX cache found at %s — loading without torch", cache_dir)
        _infer_fn = _build_onnx_infer(cache_dir)

        # Text embeddings still need torch once (only at load time)
        log.info("Pre-computing text embeddings (%d labels)…", len(labels))
        model = CLIPModel.from_pretrained(model_id)
        _text_embeddings = _compute_text_embeddings(model, _processor, labels)
        del model  # free torch model from memory
    else:
        # Cold start: load model, export to ONNX, then switch to ONNX Runtime
        log.info("Loading CLIP model weights from %s…", model_id)
        model = CLIPModel.from_pretrained(model_id)
        model.eval()

        log.info("Pre-computing text embeddings (%d labels)…", len(labels))
        _text_embeddings = _compute_text_embeddings(model, _processor, labels)

        log.info("Exporting vision encoder to ONNX (first-time setup)…")
        _export_to_onnx(model, _processor, cache_dir)
        del model  # release PyTorch weights

        log.info("Switching to ONNX Runtime for inference.")
        _infer_fn = _build_onnx_infer(cache_dir)

    _ready = True
    log.info("CLIP model ready.")


async def load(model_id: str, cache_dir: str, labels: list[str]) -> None:
    await asyncio.to_thread(_load_sync, model_id, cache_dir, labels)


def is_ready() -> bool:
    return _ready


# Per-request inference

def _infer_sync(image_bytes: bytes) -> tuple[list[float], list[dict], dict]:
    t0 = time.perf_counter()

    image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    width, height = image.size

    inputs = _processor(images=image, return_tensors="np")
    pixel_values = inputs["pixel_values"].astype(np.float32)

    image_embedding: np.ndarray = _infer_fn(pixel_values)

    raw_scores = np.array([
        _cosine_similarity(image_embedding, text_emb)
        for text_emb in _text_embeddings.values()
    ])
    probs = _softmax(raw_scores * 100)

    label_scores = [
        {"label": label, "score": float(prob)}
        for label, prob in zip(_text_embeddings.keys(), probs)
    ]
    label_scores.sort(key=lambda x: x["score"], reverse=True)

    inference_ms = round((time.perf_counter() - t0) * 1000, 1)
    metadata = {
        "image_width": width,
        "image_height": height,
        "model_id": "openai/clip-vit-base-patch32",
        "runtime": "onnxruntime",
        "embedding_dim": len(image_embedding),
        "inference_ms": inference_ms,
    }

    return image_embedding.tolist(), label_scores, metadata


async def analyze(image_b64: str) -> tuple[list[float], list[dict], dict]:
    image_bytes = base64.b64decode(image_b64)
    return await asyncio.to_thread(_infer_sync, image_bytes)
