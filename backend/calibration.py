"""
Confidence calibration module for RiceGuard ML predictions.

Provides proper calibration methods including temperature scaling, Platt scaling,
and isotonic regression to replace the arbitrary 90-96% confidence mapping.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import numpy as np
from scipy.optimize import minimize
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss

# Configure logging
logger = logging.getLogger(__name__)

# Define calibration methods
CALIBRATION_METHODS = ['temperature', 'platt', 'isotonic', 'none']

class CalibrationConfig:
    """Configuration for model calibration."""

    def __init__(
        self,
        method: str = 'temperature',
        temperature: float = 1.0,
        platt_params: Optional[Dict] = None,
        isotonic_params: Optional[Dict] = None,
        ece_before: float = 0.0,
        ece_after: float = 0.0,
        brier_before: float = 0.0,
        brier_after: float = 0.0,
        n_classes: int = 6,
        class_names: Optional[List[str]] = None,
        timestamp: Optional[str] = None,
        version: str = "1.0"
    ):
        self.method = method
        self.temperature = temperature
        self.platt_params = platt_params or {}
        self.isotonic_params = isotonic_params or {}
        self.ece_before = ece_before
        self.ece_after = ece_after
        self.brier_before = brier_before
        self.brier_after = brier_after
        self.n_classes = n_classes
        self.class_names = class_names or []
        self.timestamp = timestamp or ""
        self.version = version

    def to_dict(self) -> Dict:
        """Convert to dictionary for serialization."""
        return {
            'method': self.method,
            'temperature': self.temperature,
            'platt_params': self.platt_params,
            'isotonic_params': self.isotonic_params,
            'ece_before': self.ece_before,
            'ece_after': self.ece_after,
            'brier_before': self.brier_before,
            'brier_after': self.brier_after,
            'n_classes': self.n_classes,
            'class_names': self.class_names,
            'timestamp': self.timestamp,
            'version': self.version
        }

    @classmethod
    def from_dict(cls, data: Dict) -> 'CalibrationConfig':
        """Create from dictionary."""
        return cls(**data)

    def save(self, filepath: Union[str, Path]) -> None:
        """Save configuration to file."""
        with open(filepath, 'w') as f:
            json.dump(self.to_dict(), f, indent=2)
        logger.info(f"Calibration config saved to {filepath}")

    @classmethod
    def load(cls, filepath: Union[str, Path]) -> 'CalibrationConfig':
        """Load configuration from file."""
        with open(filepath, 'r') as f:
            data = json.load(f)
        logger.info(f"Calibration config loaded from {filepath}")
        return cls.from_dict(data)


def calculate_ece(
    confidences: np.ndarray,
    predictions: np.ndarray,
    labels: np.ndarray,
    n_bins: int = 10
) -> Tuple[float, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Calculate Expected Calibration Error (ECE).

    Args:
        confidences: Predicted confidence scores (0-1 range)
        predictions: Predicted class labels
        labels: True class labels
        n_bins: Number of confidence bins

    Returns:
        Tuple of (ece, bin_boundaries, bin_accuracies, bin_confidences, bin_counts)
    """
    # Ensure confidences are in 0-1 range
    if confidences.max() > 1.0:
        confidences = confidences / 100.0

    # Initialize bins
    bin_boundaries = np.linspace(0, 1, n_bins + 1)
    bin_lowers = bin_boundaries[:-1]
    bin_uppers = bin_boundaries[1:]

    bin_accuracies = np.zeros(n_bins)
    bin_confidences = np.zeros(n_bins)
    bin_counts = np.zeros(n_bins)

    # Calculate bin statistics
    for i, (lower, upper) in enumerate(zip(bin_lowers, bin_uppers)):
        # Find samples in this bin
        in_bin = (confidences > lower) & (confidences <= upper)
        bin_counts[i] = in_bin.sum()

        if bin_counts[i] > 0:
            # Calculate accuracy and confidence for this bin
            bin_accuracies[i] = (predictions[in_bin] == labels[in_bin]).mean()
            bin_confidences[i] = confidences[in_bin].mean()

    # Calculate ECE
    ece = 0.0
    for i in range(n_bins):
        if bin_counts[i] > 0:
            ece += (bin_counts[i] / len(confidences)) * abs(bin_accuracies[i] - bin_confidences[i])

    return ece, bin_boundaries, bin_accuracies, bin_confidences, bin_counts


def calculate_brier_score(probs: np.ndarray, labels: np.ndarray) -> float:
    """
    Calculate Brier Score for multi-class classification.

    Args:
        probs: Predicted probabilities (n_samples, n_classes)
        labels: True class labels (n_samples,)

    Returns:
        Brier score
    """
    n_samples, n_classes = probs.shape

    # Convert to one-hot encoding
    one_hot_labels = np.zeros((n_samples, n_classes))
    one_hot_labels[np.arange(n_samples), labels] = 1

    # Calculate Brier Score
    brier_score = np.mean((probs - one_hot_labels) ** 2)
    return brier_score


def optimize_temperature(
    logits: np.ndarray,
    labels: np.ndarray,
    init_temp: float = 1.0,
    bounds: Tuple[float, float] = (0.1, 10.0)
) -> float:
    """
    Optimize temperature parameter using NLL minimization.

    Args:
        logits: Raw model logits (n_samples, n_classes)
        labels: True class labels (n_samples,)
        init_temp: Initial temperature value
        bounds: Temperature bounds for optimization

    Returns:
        Optimal temperature value
    """
    def nll_loss(T):
        """Negative log likelihood for temperature T."""
        T = max(T, 0.1)  # Ensure T > 0
        scaled_logits = logits / T

        # Apply softmax
        exp_scaled = np.exp(scaled_logits - scaled_logits.max(axis=1, keepdims=True))
        probs = exp_scaled / exp_scaled.sum(axis=1, keepdims=True)

        # Calculate NLL with epsilon to avoid log(0)
        eps = 1e-12
        probs = np.clip(probs, eps, 1 - eps)
        nll = -np.mean(np.log(probs[range(len(labels)), labels]))
        return nll

    # Optimize temperature using L-BFGS-B
    result = minimize(
        nll_loss,
        x0=init_temp,
        method='L-BFGS-B',
        bounds=[bounds],
        options={'maxiter': 100, 'ftol': 1e-12}
    )

    optimal_temp = result.x[0]
    logger.info(f"Temperature optimization converged: T={optimal_temp:.4f}, NLL={result.fun:.4f}")

    return float(optimal_temp)


def apply_temperature_scaling(logits: np.ndarray, temperature: float) -> np.ndarray:
    """
    Apply temperature scaling to logits.

    Args:
        logits: Raw model logits (n_samples, n_classes)
        temperature: Temperature parameter

    Returns:
        Calibrated probabilities
    """
    if temperature <= 0:
        raise ValueError("Temperature must be positive")

    scaled_logits = logits / temperature

    # Apply softmax with numerical stability
    exp_scaled = np.exp(scaled_logits - scaled_logits.max(axis=1, keepdims=True))
    calibrated_probs = exp_scaled / exp_scaled.sum(axis=1, keepdims=True)

    return calibrated_probs


def fit_platt_scaling(
    probs: np.ndarray,
    labels: np.ndarray
) -> Dict[int, LogisticRegression]:
    """
    Fit Platt scaling (logistic regression) for each class.

    Args:
        probs: Predicted probabilities (n_samples, n_classes)
        labels: True class labels (n_samples,)

    Returns:
        Dictionary mapping class indices to fitted calibrators
    """
    n_classes = probs.shape[1]
    calibrators = {}

    for cls in range(n_classes):
        # Create binary problem for this class
        y_binary = (labels == cls).astype(int)
        X_cls = probs[:, cls].reshape(-1, 1)

        # Train logistic regression with regularization
        calibrator = LogisticRegression(
            solver='lbfgs',
            max_iter=1000,
            C=1.0,  # Regularization strength
            fit_intercept=True
        )
        calibrator.fit(X_cls, y_binary)
        calibrators[cls] = calibrator

    logger.info(f"Platt scaling fitted for {n_classes} classes")
    return calibrators


def apply_platt_scaling(probs: np.ndarray, calibrators: Dict[int, LogisticRegression]) -> np.ndarray:
    """
    Apply Platt scaling to probabilities.

    Args:
        probs: Predicted probabilities (n_samples, n_classes)
        calibrators: Fitted Platt scaling calibrators

    Returns:
        Calibrated probabilities
    """
    n_samples, n_classes = probs.shape
    calibrated_probs = np.zeros_like(probs)

    for cls in range(n_classes):
        if cls in calibrators:
            calibrated_probs[:, cls] = calibrators[cls].predict_proba(probs[:, cls].reshape(-1, 1))[:, 1]
        else:
            # Fallback to original probabilities
            calibrated_probs[:, cls] = probs[:, cls]

    # Renormalize to ensure sum = 1
    calibrated_probs = calibrated_probs / calibrated_probs.sum(axis=1, keepdims=True)

    return calibrated_probs


def fit_isotonic_regression(
    confidences: np.ndarray,
    predictions: np.ndarray,
    labels: np.ndarray
) -> Dict[int, IsotonicRegression]:
    """
    Fit isotonic regression for each predicted class.

    Args:
        confidences: Predicted confidences (n_samples,)
        predictions: Predicted class labels (n_samples,)
        labels: True class labels (n_samples,)

    Returns:
        Dictionary mapping class indices to fitted calibrators
    """
    classes = np.unique(predictions)
    calibrators = {}

    for cls in classes:
        # Get samples where this class was predicted
        mask = predictions == cls
        if mask.sum() == 0:
            continue

        cls_confidences = confidences[mask]
        cls_labels = (labels[mask] == cls).astype(int)

        # Only fit if we have both positive and negative examples
        if len(np.unique(cls_labels)) < 2:
            logger.warning(f"Skipping isotonic for class {cls}: insufficient diversity in labels")
            continue

        # Fit isotonic regression
        ir = IsotonicRegression(out_of_bounds='clip')  # No regularization (alpha removed in newer versions)
        calibrator = ir.fit(cls_confidences, cls_labels)
        calibrators[cls] = calibrator

    logger.info(f"Isotonic regression fitted for {len(calibrators)} classes")
    return calibrators


def apply_isotonic_regression(
    confidences: np.ndarray,
    predictions: np.ndarray,
    calibrators: Dict[int, IsotonicRegression]
) -> np.ndarray:
    """
    Apply isotonic regression to confidences.

    Args:
        confidences: Predicted confidences (n_samples,)
        predictions: Predicted class labels (n_samples,)
        calibrators: Fitted isotonic regression calibrators

    Returns:
        Calibrated confidences
    """
    calibrated_confidences = np.zeros_like(confidences)

    for i, (conf, pred) in enumerate(zip(confidences, predictions)):
        if pred in calibrators:
            calibrated_confidences[i] = calibrators[pred].transform([conf])[0]
        else:
            # Fallback to original confidence
            calibrated_confidences[i] = conf

    return calibrated_confidences


class ModelCalibrator:
    """
    Main calibration class that handles different calibration methods.
    """

    def __init__(self, config: Optional[CalibrationConfig] = None):
        self.config = config or CalibrationConfig()
        self.platt_calibrators = {}
        self.isotonic_calibrators = {}
        self.fitted = False

    def fit(
        self,
        logits: np.ndarray,
        labels: np.ndarray,
        method: Optional[str] = None
    ) -> CalibrationConfig:
        """
        Fit calibration parameters.

        Args:
            logits: Raw model logits (n_samples, n_classes)
            labels: True class labels (n_samples,)
            method: Calibration method to use (overrides config)

        Returns:
            Updated calibration configuration
        """
        method = method or self.config.method
        n_samples, n_classes = logits.shape

        # Calculate baseline metrics
        baseline_probs = np.exp(logits) / np.exp(logits).sum(axis=1, keepdims=True)
        baseline_preds = np.argmax(baseline_probs, axis=1)
        baseline_confs = np.max(baseline_probs, axis=1)

        ece_before, _, _, _, _ = calculate_ece(baseline_confs, baseline_preds, labels)
        brier_before = calculate_brier_score(baseline_probs, labels)

        logger.info(f"Fitting {method} calibration on {n_samples} samples, {n_classes} classes")
        logger.info(f"Baseline - ECE: {ece_before:.4f}, Brier: {brier_before:.4f}")

        # Fit calibration method
        if method == 'temperature':
            temperature = optimize_temperature(logits, labels)
            self.config.temperature = temperature

        elif method == 'platt':
            self.platt_calibrators = fit_platt_scaling(baseline_probs, labels)
            self.config.platt_params = {
                'n_classes': len(self.platt_calibrators),
                'fitted_classes': list(self.platt_calibrators.keys())
            }

        elif method == 'isotonic':
            self.isotonic_calibrators = fit_isotonic_regression(
                baseline_confs, baseline_preds, labels
            )
            self.config.isotonic_params = {
                'n_classes': len(self.isotonic_calibrators),
                'fitted_classes': list(self.isotonic_calibrators.keys())
            }

        elif method == 'none':
            logger.info("No calibration applied")

        else:
            raise ValueError(f"Unknown calibration method: {method}")

        # Evaluate calibration
        calibrated_probs = self.transform(logits)
        calibrated_preds = np.argmax(calibrated_probs, axis=1)
        calibrated_confs = np.max(calibrated_probs, axis=1)

        ece_after, _, _, _, _ = calculate_ece(calibrated_confs, calibrated_preds, labels)
        brier_after = calculate_brier_score(calibrated_probs, labels)

        logger.info(f"After calibration - ECE: {ece_after:.4f}, Brier: {brier_after:.4f}")
        logger.info(f"Improvement - ECE: {ece_before - ece_after:+.4f}, Brier: {brier_before - brier_after:+.4f}")

        # Update configuration
        self.config.method = method
        self.config.ece_before = ece_before
        self.config.ece_after = ece_after
        self.config.brier_before = brier_before
        self.config.brier_after = brier_after
        self.config.n_classes = n_classes
        self.fitted = True

        return self.config

    def transform(self, logits: np.ndarray) -> np.ndarray:
        """
        Apply calibration to logits.

        Args:
            logits: Raw model logits (n_samples, n_classes)

        Returns:
            Calibrated probabilities
        """
        if self.config.method == 'none' or not self.fitted:
            logger.warning("Calibrator not fitted, returning raw probabilities")
            return np.exp(logits) / np.exp(logits).sum(axis=1, keepdims=True)

        # Convert logits to probabilities first
        probs = np.exp(logits) / np.exp(logits).sum(axis=1, keepdims=True)

        if self.config.method == 'none':
            return probs

        elif self.config.method == 'temperature':
            return apply_temperature_scaling(logits, self.config.temperature)

        elif self.config.method == 'platt':
            return apply_platt_scaling(probs, self.platt_calibrators)

        elif self.config.method == 'isotonic':
            # For isotonic, we need to apply to confidences
            predictions = np.argmax(probs, axis=1)
            confidences = np.max(probs, axis=1)
            calibrated_confs = apply_isotonic_regression(
                confidences, predictions, self.isotonic_calibrators
            )

            # Create calibrated probability matrix
            calibrated_probs = probs.copy()
            for i, pred in enumerate(predictions):
                calibrated_probs[i, pred] = calibrated_confs[i]

            # Renormalize
            calibrated_probs = calibrated_probs / calibrated_probs.sum(axis=1, keepdims=True)
            return calibrated_probs

        else:
            raise ValueError(f"Unknown calibration method: {self.config.method}")

    def predict_with_calibration(self, logits: np.ndarray) -> Tuple[np.ndarray, np.ndarray, int]:
        """
        Get calibrated predictions with confidence.

        Args:
            logits: Raw model logits (1, n_classes)

        Returns:
            Tuple of (predicted_class, calibrated_probabilities, confidence_score)
        """
        calibrated_probs = self.transform(logits)
        predicted_class = int(np.argmax(calibrated_probs, axis=1)[0])
        confidence = float(calibrated_probs[0, predicted_class])

        return predicted_class, calibrated_probs[0], confidence

    def save_calibration(self, filepath: Union[str, Path]) -> None:
        """Save calibration configuration and parameters."""
        # Add calibrator parameters to config
        if self.platt_calibrators:
            self.config.platt_params['serialized'] = {}
            for cls, calibrator in self.platt_calibrators.items():
                self.config.platt_params['serialized'][str(cls)] = {
                    'coef': float(calibrator.coef_[0]),
                    'intercept': float(calibrator.intercept_[0])
                }

        self.config.save(filepath)
        logger.info(f"Calibration saved to {filepath}")

    @classmethod
    def load_calibration(cls, filepath: Union[str, Path]) -> 'ModelCalibrator':
        """Load calibration from file."""
        config = CalibrationConfig.load(filepath)
        calibrator = cls(config)

        # Reconstruct calibrators if serialized
        if config.platt_params.get('serialized'):
            calibrator.platt_calibrators = {}
            for cls_str, params in config.platt_params['serialized'].items():
                cls = int(cls_str)
                lr = LogisticRegression()
                lr.coef_ = np.array([[params['coef']]])
                lr.intercept_ = np.array([params['intercept']])
                lr.classes_ = np.array([0, 1])
                calibrator.platt_calibrators[cls] = lr

        calibrator.fitted = config.method != 'none'
        logger.info(f"Calibration loaded from {filepath}")
        return calibrator


def create_calibration_report(
    calibrator: ModelCalibrator,
    test_logits: np.ndarray,
    test_labels: np.ndarray
) -> Dict:
    """
    Create a comprehensive calibration report.

    Args:
        calibrator: Fitted calibrator
        test_logits: Test set logits
        test_labels: Test set labels

    Returns:
        Dictionary containing calibration metrics and reliability data
    """
    # Get predictions
    raw_probs = np.exp(test_logits) / np.exp(test_logits).sum(axis=1, keepdims=True)
    calibrated_probs = calibrator.transform(test_logits)

    raw_preds = np.argmax(raw_probs, axis=1)
    calibrated_preds = np.argmax(calibrated_probs, axis=1)

    raw_confs = np.max(raw_probs, axis=1)
    calibrated_confs = np.max(calibrated_probs, axis=1)

    # Calculate metrics
    raw_ece, bin_bounds, bin_accs, bin_confs, bin_counts = calculate_ece(
        raw_confs, raw_preds, test_labels
    )
    calibrated_ece, _, _, _, _ = calculate_ece(
        calibrated_confs, calibrated_preds, test_labels
    )

    raw_brier = calculate_brier_score(raw_probs, test_labels)
    calibrated_brier = calculate_brier_score(calibrated_probs, test_labels)

    # Check if ordering is preserved
    ordering_preserved = np.array_equal(raw_preds, calibrated_preds)

    report = {
        'method': calibrator.config.method,
        'raw_metrics': {
            'ece': raw_ece,
            'brier': raw_brier,
            'accuracy': (raw_preds == test_labels).mean()
        },
        'calibrated_metrics': {
            'ece': calibrated_ece,
            'brier': calibrated_brier,
            'accuracy': (calibrated_preds == test_labels).mean()
        },
        'improvements': {
            'ece_improvement': raw_ece - calibrated_ece,
            'brier_improvement': raw_brier - calibrated_brier,
            'ordering_preserved': ordering_preserved
        },
        'reliability_data': {
            'bin_boundaries': bin_bounds.tolist(),
            'bin_accuracies': bin_accs.tolist(),
            'bin_confidences': bin_confs.tolist(),
            'bin_counts': bin_counts.tolist()
        }
    }

    return report