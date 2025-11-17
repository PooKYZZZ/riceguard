from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import List, Tuple, Dict, Any, Optional

# Allow overrides from the environment so deployments can swap models/labels.
MODEL_PATH = os.getenv("MODEL_PATH")
LABELS_PATH = os.getenv("LABELS_PATH")
CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.50"))
CONFIDENCE_MARGIN = float(os.getenv("CONFIDENCE_MARGIN", "0.15"))
IMG_SIZE = int(os.getenv("IMG_SIZE", "224"))
CALIBRATION_PATH = os.getenv("CALIBRATION_PATH", None)

# TensorFlow/Pillow/Numpy are optional at import time; guard them for tests.
try:
    from tensorflow.keras.models import load_model
    import numpy as np
    from PIL import Image
    try:
        from tensorflow.keras.applications.resnet50 import preprocess_input as resnet50_preprocess
    except Exception:  # pragma: no cover - optional depending on model family
        resnet50_preprocess = None

    TF_OK = True
except Exception:  # pragma: no cover - runtime availability guard
    TF_OK = False
    resnet50_preprocess = None
<<<<<<< HEAD

# Calibration module import (always available for tests)
try:
    from calibration import ModelCalibrator, CalibrationConfig
    CALIBRATION_OK = True
except Exception:  # pragma: no cover - calibration import guard
    CALIBRATION_OK = False
=======
>>>>>>> f9442d98c1bbe73da34f83dd1f1d6d79b14dde85


# ---------------- Paths ---------------- #
def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _default_model_path() -> Path:
    return (_repo_root() / "ml" / "model.h5").resolve()


def _default_labels_path() -> Path:
    return (_repo_root() / "ml" / "labels.txt").resolve()


# ---------------- Labels ---------------- #
def _load_labels_file(path: Path) -> List[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    labels = [line.strip() for line in lines if line.strip()]
    if len(labels) < 2:
        raise ValueError("labels.txt must list at least two classes")
    return labels


@lru_cache(maxsize=1)
def get_labels() -> List[str]:
    path = Path(LABELS_PATH).resolve() if LABELS_PATH else _default_labels_path()
    if not path.exists():
        raise FileNotFoundError(
            f"labels.txt not found at {path}. "
            "Create ml/labels.txt with the exact class order used during training."
        )

    labels = _load_labels_file(path)
    print(f"[ml] Loaded labels from {path}: {labels}")
    return labels


# ---------------- Model ---------------- #
@lru_cache(maxsize=1)
def get_model():
    """Load and cache the Keras model, raising helpful errors if unavailable."""
    if not TF_OK:
        raise RuntimeError("TensorFlow/Pillow not available in this environment")

    path = Path(MODEL_PATH).resolve() if MODEL_PATH else _default_model_path()
    if not path.exists():
        raise FileNotFoundError(f"Model file not found at: {path}")

    print(f"[ml] Loading RiceGuard model from {path}")
    return load_model(str(path))


# ---------------- Preprocess ---------------- #
def _preprocess(image_path: str) -> "np.ndarray":
    """
    Prepare an image for inference.
    Resize to IMG_SIZE x IMG_SIZE, scale to 0-1, and add batch dimension.
    """
    img = Image.open(image_path).convert("RGB").resize((IMG_SIZE, IMG_SIZE))
    arr = np.asarray(img, dtype="float32")
    if resnet50_preprocess:
        arr = resnet50_preprocess(arr)
    else:
        arr /= 255.0
    arr = np.expand_dims(arr, axis=0)  # (1, H, W, 3)
    return arr


# ---------------- Calibration Management ---------------- #
@lru_cache(maxsize=1)
def get_calibrator() -> Optional[ModelCalibrator]:
    """
    Load and cache the calibrated model, raising helpful errors if unavailable.
    """
    if not CALIBRATION_OK:
        print("[cal] Calibration module not available, using raw predictions")
        return None

    # Try to load calibration from file
    calibration_file = CALIBRATION_PATH if CALIBRATION_PATH else _default_calibration_path()

    if calibration_file.exists():
        try:
            calibrator = ModelCalibrator.load_calibration(calibration_file)
            print(f"[cal] Loaded calibration from {calibration_file}: {calibrator.config.method}")
            return calibrator
        except Exception as e:
            print(f"[cal] Failed to load calibration from {calibration_file}: {e}")
            print("[cal] Falling back to raw predictions")
            return None
    else:
        print(f"[cal] No calibration file found at {calibration_file}")
        print("[cal] Using raw predictions (run calibration routine to enable)")
        return None


def _default_calibration_path() -> Path:
    """Get the default calibration file path."""
    return (_repo_root() / "calibration_params.json").resolve()


@lru_cache(maxsize=1)
def get_model_info() -> Dict[str, Any]:
    """Get model version and calibration info."""
    calibrator = get_calibrator()
    calibration_info = {
        'method': 'none',
        'temperature': 1.0,
        'version': '1.0',
        'calibrated': False
    }

    if calibrator:
        calibration_info = {
            'method': calibrator.config.method,
            'temperature': calibrator.config.temperature,
            'version': calibrator.config.version,
            'calibrated': calibrator.config.fitted,
            'ece_before': calibrator.config.ece_before,
            'ece_after': calibrator.config.ece_after
        }

    return calibration_info


# ---------------- Inference ---------------- #
def predict_image(image_path: str) -> Tuple[str, float]:
    """
    Run a prediction against the model.
    Returns (label, confidence). If confidence falls below CONFIDENCE_THRESHOLD
    we return ("uncertain", confidence) so the client can handle low-confidence
    cases gracefully.

    This version uses proper confidence calibration with temperature scaling,
    Platt scaling, or isotonic regression based on the fitted calibration method.
    No artificial confidence mapping is applied - calibrated probabilities are
    returned as-is for honest uncertainty quantification.
    """
    model = get_model()
    labels = get_labels()
    calibrator = get_calibrator()
    tensor = _preprocess(image_path)

    preds = model.predict(tensor, verbose=0)  # shape (1, C)
    raw_output = np.asarray(preds[0], dtype="float32")

    # Ensure labels and model output dimensions match.
    if len(raw_output) != len(labels):
        raise RuntimeError(
            f"Model output dimension ({len(raw_output)}) does not match labels ({len(labels)}). "
            "Update ml/labels.txt or retrain/export the model with matching classes."
        )

    # Handle both probabilities and logits input
    probs_sum = float(raw_output.sum())
    if (raw_output < 0).any() or not np.isfinite(probs_sum) or not np.isclose(probs_sum, 1.0, atol=1e-2):
        # Raw logits detected - use them directly for calibration
        logits = raw_output.reshape(1, -1)
        raw_probs = np.exp(logits) / np.exp(logits).sum(axis=1, keepdims=True)
    else:
        # Already probabilities - convert to logits for calibration
        raw_probs = raw_output.reshape(1, -1)
        logits = np.log(raw_probs + 1e-12)  # Add small epsilon to avoid log(0)

    # Apply calibration if available
    if calibrator and calibrator.config.fitted:
        calibrated_probs = calibrator.transform(logits)[0]
        calibration_method = calibrator.config.method
    else:
        # Fallback to raw probabilities
        calibrated_probs = raw_probs[0]
        calibration_method = 'none'

    # Get ranked predictions
    ranked_indices = calibrated_probs.argsort()[::-1]
    top1 = int(ranked_indices[0])
    top2 = int(ranked_indices[1]) if len(ranked_indices) > 1 else None
    top3 = int(ranked_indices[2]) if len(ranked_indices) > 2 else None

    def _fmt(idx: int | None, probs: np.ndarray):
        if idx is None:
            return None
        return (labels[idx], float(probs[idx]))

    # Log both raw and calibrated scores for debugging
    print(f"[ml] Raw top-3: {_fmt(top1, raw_probs[0]), _fmt(top2, raw_probs[0]), _fmt(top3, raw_probs[0])}")
    print(f"[ml] Calibrated top-3 ({calibration_method}): {_fmt(top1, calibrated_probs), _fmt(top2, calibrated_probs), _fmt(top3, calibrated_probs)}")

    confidence = float(calibrated_probs[top1])
    runner_up_conf = float(calibrated_probs[top2]) if top2 is not None else 0.0
    confidence_gap = confidence - runner_up_conf

    # Check uncertainty using calibrated scores with proper threshold
    if confidence < CONFIDENCE_THRESHOLD or confidence_gap < CONFIDENCE_MARGIN:
        return "uncertain", confidence

    return labels[top1], confidence


def predict_image_with_calibration(image_path: str, debug_mode: bool = False) -> Dict[str, Any]:
    """
    Run a prediction with detailed calibration information.

    Args:
        image_path: Path to the image file
        debug_mode: If True, include debugging information

    Returns:
        Dictionary containing comprehensive prediction and calibration data
    """
    model = get_model()
    labels = get_labels()
    calibrator = get_calibrator()
    model_info = get_model_info()
    tensor = _preprocess(image_path)

    preds = model.predict(tensor, verbose=0)  # shape (1, C)
    raw_output = np.asarray(preds[0], dtype="float32")

    # Ensure labels and model output dimensions match.
    if len(raw_output) != len(labels):
        raise RuntimeError(
            f"Model output dimension ({len(raw_output)}) does not match labels ({len(labels)}). "
            "Update ml/labels.txt or retrain/export the model with matching classes."
        )

    # Handle both probabilities and logits input
    probs_sum = float(raw_output.sum())
    if (raw_output < 0).any() or not np.isfinite(probs_sum) or not np.isclose(probs_sum, 1.0, atol=1e-2):
        # Raw logits detected
        logits = raw_output.reshape(1, -1)
        raw_probs = np.exp(logits) / np.exp(logits).sum(axis=1, keepdims=True)
        raw_logits = raw_output.copy()
    else:
        # Already probabilities
        raw_probs = raw_output.reshape(1, -1)
        raw_logits = np.log(raw_probs + 1e-12)

    # Apply calibration if available
    if calibrator and calibrator.config.fitted:
        calibrated_probs = calibrator.transform(logits)[0]
        calibration_method = calibrator.config.method
        calibration_version = calibrator.config.version
        ece_before = calibrator.config.ece_before
        ece_after = calibrator.config.ece_after
    else:
        # Fallback to raw probabilities
        calibrated_probs = raw_probs[0]
        calibration_method = 'none'
        calibration_version = '1.0'
        ece_before = 0.0
        ece_after = 0.0

    # Get top predictions
    ranked_indices = calibrated_probs.argsort()[::-1]
    top_class_idx = int(ranked_indices[0])
    top_class_label = labels[top_class_idx]
    top_class_confidence = float(calibrated_probs[top_class_idx])

    # Create comprehensive result
    result = {
        'disease': top_class_label,
        'raw_logits': raw_logits.tolist(),
        'raw_probabilities': raw_probs[0].tolist(),
        'calibrated_probabilities': calibrated_probs.tolist(),
        'raw_confidence': float(raw_probs[0, top_class_idx]),
        'calibrated_confidence': top_class_confidence,
        'calibration_method': calibration_method,
        'calibration_version': calibration_version,
        'model_version': model_info['version'],
        'ece_before': ece_before,
        'ece_after': ece_after,
        'is_uncertain': top_class_confidence < CONFIDENCE_THRESHOLD
    }

    if debug_mode:
        # Add debugging information
        result['debug_info'] = {
            'confidence_threshold': CONFIDENCE_THRESHOLD,
            'confidence_margin': CONFIDENCE_MARGIN,
            'all_predictions': [
                {
                    'class': labels[idx],
                    'raw_prob': float(raw_probs[0, idx]),
                    'calibrated_prob': float(calibrated_probs[idx]),
                    'rank': rank + 1
                }
                for rank, idx in enumerate(ranked_indices)
            ],
            'model_info': model_info
        }

    return result
