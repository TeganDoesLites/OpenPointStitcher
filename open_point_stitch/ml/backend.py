"""Where a trained model comes from, and what happens when there is none.

For each model name the order is:
  1. <name>.tflite in the models folder, if a TensorFlow Lite runtime is importable (ai_edge_litert, tflite_runtime
     or tensorflow, in that order). Post-training quantized files (int8 in and out) are handled: inputs are quantized
     and outputs dequantized with the scales stored in the file.
  2. <name>.json, the numpy network the repo ships (point_labels.json and friends), run with numpy only.
  3. Nothing. The caller falls back to its classical geometric path (plane fits, RANSAC + ICP) and says so.

The models folder is OPENPOINT_MODELS if set, else the package folder. Nothing is ever downloaded: a model is used
only if its file is already on disk. tools/export_tflite.py turns a JSON network into a quantized .tflite on a
machine that has TensorFlow; the image does not need TensorFlow to run one, only a TFLite runtime, and does not need
that either."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from collections.abc import Callable

import numpy as np

log = logging.getLogger(__name__)

PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def models_dir() -> str:
    return os.environ.get("OPENPOINT_MODELS") or PACKAGE_DIR


def tflite_interpreter() -> type | None:
    """The first TFLite Interpreter class that imports, or None."""
    for mod, attr in (
        ("ai_edge_litert.interpreter", "Interpreter"),
        ("tflite_runtime.interpreter", "Interpreter"),
        ("tensorflow.lite", "Interpreter"),
    ):
        try:
            module = __import__(mod, fromlist=[attr])
            return getattr(module, attr)
        except Exception:  # ImportError, or a broken install: either way not usable
            continue
    return None


@dataclass
class Predictor:
    """One loaded model. predict(x) gives (n, classes) probabilities from raw (unstandardised) features."""

    name: str
    source: str  # "tflite" | "json"
    path: str
    classes: list
    predict: Callable[[np.ndarray], np.ndarray]
    meta: dict = field(default_factory=dict)


def _softmax(x: np.ndarray) -> np.ndarray:
    x = x - x.max(axis=1, keepdims=True)
    e = np.exp(x)
    return e / e.sum(axis=1, keepdims=True)


def _tflite_predictor(name: str, path: str, sidecar: dict, interpreter_cls) -> Predictor:
    """A .tflite network whose input is the standardised feature row (sidecar mean and scale) and whose output is
    one score per class (logits or probabilities; both are turned into probabilities)."""
    interp = interpreter_cls(model_path=path)
    inp = interp.get_input_details()[0]
    out = interp.get_output_details()[0]
    mean = np.asarray(sidecar["mean"], dtype=np.float32)
    scale = np.asarray(sidecar["scale"], dtype=np.float32)

    def predict(x: np.ndarray, batch: int = 4096) -> np.ndarray:
        z = ((np.asarray(x, dtype=np.float32) - mean) / scale).astype(np.float32)
        rows = []
        for s in range(0, len(z), batch):
            chunk = z[s : s + batch]
            interp.resize_tensor_input(inp["index"], [len(chunk), z.shape[1]])
            interp.allocate_tensors()
            q_in = interp.get_input_details()[0]
            if q_in["dtype"] in (np.int8, np.uint8):
                sc, zp = q_in["quantization"]
                chunk = np.clip(
                    np.round(chunk / sc + zp), np.iinfo(q_in["dtype"]).min, np.iinfo(q_in["dtype"]).max
                ).astype(q_in["dtype"])
            interp.set_tensor(q_in["index"], chunk)
            interp.invoke()
            q_out = interp.get_output_details()[0]
            y = interp.get_tensor(q_out["index"]).astype(np.float32)
            if q_out["dtype"] in (np.int8, np.uint8):
                sc, zp = q_out["quantization"]
                y = (y - zp) * sc
            rows.append(y)
        y = np.concatenate(rows) if rows else np.zeros((0, len(sidecar["classes"])), np.float32)
        looks_like_prob = y.size and np.all(y >= -1e-3) and np.allclose(y.sum(axis=1), 1.0, atol=0.05)
        return y.astype(float) if looks_like_prob else _softmax(y.astype(float))

    del out
    return Predictor(
        name,
        "tflite",
        path,
        list(sidecar["classes"]),
        predict,
        {k: v for k, v in sidecar.items() if k not in ("layers", "mean", "scale")},
    )


def _json_predictor(name: str, path: str, model: dict) -> Predictor:
    from ..point_labels import probabilities

    return Predictor(
        name,
        "json",
        path,
        list(model["classes"]),
        lambda x: probabilities(np.asarray(x), model),
        {k: v for k, v in model.items() if k not in ("layers", "mean", "scale")},
    )


def load(name: str, features: list | None = None, prefer_tflite: bool = True) -> Predictor | None:
    """The model called name (e.g. "point_labels"), or None when neither file is there. features, if given, must
    match the list the model was trained on, or the model is refused (logged) rather than fed the wrong columns."""
    folder = models_dir()
    json_path = os.path.join(folder, name + ".json")
    tfl_path = os.path.join(folder, name + ".tflite")
    sidecar = None
    if os.path.exists(json_path):
        with open(json_path, encoding="utf-8") as fh:
            sidecar = json.load(fh)
        if features is not None and list(sidecar.get("features", [])) != list(features):
            log.warning("%s: trained on other features than this code computes; not used", json_path)
            return None
    if prefer_tflite and os.path.exists(tfl_path) and sidecar is not None:
        cls = tflite_interpreter()
        if cls is not None:
            try:
                return _tflite_predictor(name, tfl_path, sidecar, cls)
            except Exception as exc:  # a corrupt file must not stop a run
                log.warning("%s: could not load (%s); using the JSON network", tfl_path, exc)
    if sidecar is not None and "layers" in sidecar:
        return _json_predictor(name, json_path, sidecar)
    return None


def status(names=("point_labels", "panel_model", "trust_model", "seed_judge")) -> dict:
    """What each model would load as on this machine, for `ml-status`."""
    cls = tflite_interpreter()
    out = {
        "models_dir": models_dir(),
        "tflite_runtime": None if cls is None else f"{cls.__module__}.{cls.__name__}",
        "models": {},
    }
    for n in names:
        folder = models_dir()
        have_json = os.path.exists(os.path.join(folder, n + ".json"))
        have_tfl = os.path.exists(os.path.join(folder, n + ".tflite"))
        if have_tfl and cls is not None and have_json:
            used = "tflite"
        elif have_json:
            used = "json"
        else:
            used = "none (classical fallback)"
        out["models"][n] = {"json": have_json, "tflite": have_tfl, "used": used}
    return out
