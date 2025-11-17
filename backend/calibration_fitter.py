"""
Offline calibration fitting routine for RiceGuard ML model.

This module provides utilities to:
1. Load a validation dataset and extract logits/labels
2. Fit different calibration methods (temperature, Platt, isotonic)
3. Evaluate calibration quality and select the best method
4. Save calibration parameters for production use
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import numpy as np
from sklearn.model_selection import train_test_split

from calibration import ModelCalibrator, create_calibration_report
from ml_service import get_model, get_labels, _preprocess

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class CalibrationDataset:
    """Container for calibration dataset with images and labels."""

    def __init__(self, image_paths: List[str], labels: List[str]):
        self.image_paths = image_paths
        self.labels = labels
        self.label_to_idx = {label: idx for idx, label in enumerate(sorted(set(labels)))}
        self.idx_to_label = {idx: label for label, idx in self.label_to_idx.items()}

    def get_encoded_labels(self) -> np.ndarray:
        """Convert string labels to integer indices."""
        return np.array([self.label_to_idx[label] for label in self.labels])

    @classmethod
    def from_directory(cls, data_dir: Union[str, Path]) -> 'CalibrationDataset':
        """
        Load calibration dataset from directory structure.
        Expected structure: data_dir/class1/image1.jpg, class1/image2.jpg, ...
        """
        data_dir = Path(data_dir)
        image_paths = []
        labels = []

        logger.info(f"Loading calibration dataset from {data_dir}")

        for class_dir in data_dir.iterdir():
            if not class_dir.is_dir():
                continue

            class_name = class_dir.name
            logger.info(f"Loading {class_name} images...")

            for img_file in class_dir.glob("*"):
                if img_file.suffix.lower() in ['.jpg', '.jpeg', '.png', '.webp']:
                    image_paths.append(str(img_file))
                    labels.append(class_name)

        logger.info(f"Loaded {len(image_paths)} images across {len(set(labels))} classes")
        return cls(image_paths, labels)

    @classmethod
    def from_json(cls, json_file: Union[str, Path]) -> 'CalibrationDataset':
        """
        Load calibration dataset from JSON file.
        Expected format: {"image_paths": ["path1.jpg", ...], "labels": ["class1", ...]}
        """
        with open(json_file, 'r') as f:
            data = json.load(f)

        logger.info(f"Loaded {len(data['image_paths'])} images from JSON")
        return cls(data['image_paths'], data['labels'])

    def split(self, test_size: float = 0.2, calib_size: float = 0.2, random_state: int = 42):
        """
        Split dataset into train/calibration/test sets.

        Args:
            test_size: Proportion for test set
            calib_size: Proportion of training set for calibration
            random_state: Random seed for reproducibility

        Returns:
            Tuple of (train_set, calib_set, test_set)
        """
        # First split: separate test set
        train_paths, test_paths, train_labels, test_labels = train_test_split(
            self.image_paths, self.labels,
            test_size=test_size,
            random_state=random_state,
            stratify=self.labels
        )

        # Second split: create calibration set from training data
        calib_size_adjusted = calib_size / (1 - test_size)
        train_paths, calib_paths, train_labels, calib_labels = train_test_split(
            train_paths, train_labels,
            test_size=calib_size_adjusted,
            random_state=random_state,
            stratify=train_labels
        )

        logger.info(f"Dataset split - Train: {len(train_paths)}, Calib: {len(calib_paths)}, Test: {len(test_paths)}")

        return (
            cls(train_paths, train_labels),
            cls(calib_paths, calib_labels),
            cls(test_paths, test_labels)
        )


def extract_logits_from_dataset(dataset: CalibrationDataset, batch_size: int = 32) -> Tuple[np.ndarray, np.ndarray]:
    """
    Extract model logits from image dataset.

    Args:
        dataset: CalibrationDataset containing images and labels
        batch_size: Batch size for processing

    Returns:
        Tuple of (logits, encoded_labels)
    """
    model = get_model()
    class_names = get_labels()

    # Create label mapping from dataset classes to model classes
    dataset_classes = sorted(set(dataset.labels))
    if not all(cls in class_names for cls in dataset_classes):
        missing_classes = [cls for cls in dataset_classes if cls not in class_names]
        raise ValueError(f"Dataset contains classes not in model: {missing_classes}")

    # Map dataset labels to model indices
    label_mapping = {cls: class_names.index(cls) for cls in dataset_classes}
    encoded_labels = np.array([label_mapping[label] for label in dataset.labels])

    logger.info(f"Extracting logits from {len(dataset.image_paths)} images...")

    all_logits = []
    batch_logits = []
    batch_labels = []

    for i, image_path in enumerate(dataset.image_paths):
        try:
            # Preprocess and get model prediction
            tensor = _preprocess(image_path)
            preds = model.predict(tensor, verbose=0)  # shape (1, C)
            logits = np.asarray(preds[0], dtype="float32")

            batch_logits.append(logits)
            batch_labels.append(encoded_labels[i])

            # Process batch
            if len(batch_logits) >= batch_size:
                all_logits.extend(batch_logits)
                batch_logits = []
                batch_labels = []

            # Progress logging
            if (i + 1) % 100 == 0:
                logger.info(f"Processed {i + 1}/{len(dataset.image_paths)} images")

        except Exception as e:
            logger.warning(f"Failed to process {image_path}: {e}")
            continue

    # Add remaining batch
    if batch_logits:
        all_logits.extend(batch_logits)

    logits_array = np.array(all_logits)
    final_labels = encoded_labels[:len(all_logits)]

    logger.info(f"Extracted logits shape: {logits_array.shape}")

    return logits_array, final_labels


def evaluate_calibration_methods(
    calib_logits: np.ndarray,
    calib_labels: np.ndarray,
    test_logits: np.ndarray,
    test_labels: np.ndarray
) -> Dict[str, Dict]:
    """
    Evaluate different calibration methods and select the best one.

    Args:
        calib_logits: Calibration set logits
        calib_labels: Calibration set labels
        test_logits: Test set logits
        test_labels: Test set labels

    Returns:
        Dictionary with results for each calibration method
    """
    methods = ['temperature', 'platt', 'isotonic']
    results = {}

    logger.info("Evaluating calibration methods...")

    for method in methods:
        try:
            logger.info(f"Fitting {method} calibration...")

            # Create and fit calibrator
            calibrator = ModelCalibrator()
            config = calibrator.fit(calib_logits, calib_labels, method=method)

            # Create calibration report
            report = create_calibration_report(calibrator, test_logits, test_labels)

            results[method] = {
                'config': config.to_dict(),
                'report': report,
                'calibrator': calibrator
            }

            logger.info(f"{method} - ECE: {report['calibrated_metrics']['ece']:.4f}, "
                       f"Improvement: {report['improvements']['ece_improvement']:+.4f}")

        except Exception as e:
            logger.error(f"Failed to evaluate {method}: {e}")
            results[method] = None

    return results


def select_best_calibration(results: Dict[str, Dict], primary_metric: str = 'ece') -> Tuple[str, Dict]:
    """
    Select the best calibration method based on metrics.

    Args:
        results: Results from evaluate_calibration_methods
        primary_metric: Primary metric for selection ('ece' or 'brier')

    Returns:
        Tuple of (best_method, best_result)
    """
    best_method = 'none'
    best_score = float('inf')
    best_result = None

    for method, result in results.items():
        if result is None:
            continue

        if primary_metric == 'ece':
            score = result['report']['calibrated_metrics']['ece']
        elif primary_metric == 'brier':
            score = result['report']['calibrated_metrics']['brier']
        else:
            raise ValueError(f"Unknown metric: {primary_metric}")

        if score < best_score:
            best_score = score
            best_method = method
            best_result = result

    logger.info(f"Best calibration method: {best_method} (score: {best_score:.4f})")
    return best_method, best_result


def fit_calibration_pipeline(
    dataset_path: Union[str, Path],
    output_path: Optional[Union[str, Path]] = None,
    test_size: float = 0.2,
    calib_size: float = 0.2,
    random_state: int = 42,
    primary_metric: str = 'ece'
) -> Dict:
    """
    Complete calibration fitting pipeline.

    Args:
        dataset_path: Path to calibration dataset directory or JSON file
        output_path: Path to save calibration parameters (default: calibration_params.json)
        test_size: Proportion for test set
        calib_size: Proportion of training set for calibration
        random_state: Random seed for reproducibility
        primary_metric: Primary metric for method selection

    Returns:
        Dictionary with calibration results
    """
    # Load dataset
    dataset_path = Path(dataset_path)
    if dataset_path.is_dir():
        dataset = CalibrationDataset.from_directory(dataset_path)
    else:
        dataset = CalibrationDataset.from_json(dataset_path)

    # Split dataset
    train_set, calib_set, test_set = dataset.split(test_size, calib_size, random_state)

    # Extract logits
    logger.info("Extracting logits from calibration set...")
    calib_logits, calib_labels = extract_logits_from_dataset(calib_set)

    logger.info("Extracting logits from test set...")
    test_logits, test_labels = extract_logits_from_dataset(test_set)

    # Evaluate calibration methods
    results = evaluate_calibration_methods(calib_logits, calib_labels, test_logits, test_labels)

    # Select best method
    best_method, best_result = select_best_calibration(results, primary_metric)

    # Save best calibration
    if output_path is None:
        output_path = Path("calibration_params.json")
    else:
        output_path = Path(output_path)

    if best_result:
        best_result['calibrator'].save_calibration(output_path)
        logger.info(f"Best calibration saved to {output_path}")

    # Create summary report
    summary = {
        'timestamp': datetime.now().isoformat(),
        'dataset_info': {
            'total_samples': len(dataset.image_paths),
            'train_samples': len(train_set.image_paths),
            'calibration_samples': len(calib_set.image_paths),
            'test_samples': len(test_set.image_paths),
            'classes': list(set(dataset.labels)),
            'n_classes': len(set(dataset.labels))
        },
        'best_method': best_method,
        'best_score': float(best_result['report']['calibrated_metrics'][primary_metric]) if best_result else None,
        'method_results': {}
    }

    for method, result in results.items():
        if result:
            summary['method_results'][method] = {
                'ece_before': result['report']['raw_metrics']['ece'],
                'ece_after': result['report']['calibrated_metrics']['ece'],
                'ece_improvement': result['report']['improvements']['ece_improvement'],
                'brier_before': result['report']['raw_metrics']['brier'],
                'brier_after': result['report']['calibrated_metrics']['brier'],
                'brier_improvement': result['report']['improvements']['brier_improvement'],
                'ordering_preserved': result['report']['improvements']['ordering_preserved'],
                'accuracy_before': result['report']['raw_metrics']['accuracy'],
                'accuracy_after': result['report']['calibrated_metrics']['accuracy']
            }

    # Save summary
    summary_path = output_path.with_suffix('.summary.json')
    with open(summary_path, 'w') as f:
        json.dump(summary, f, indent=2)

    logger.info(f"Calibration summary saved to {summary_path}")

    return summary


def validate_calibration_on_images(
    image_paths: List[str],
    calibration_path: Union[str, Path]
) -> Dict:
    """
    Validate calibration on a set of images.

    Args:
        image_paths: List of image file paths
        calibration_path: Path to calibration parameters

    Returns:
        Dictionary with validation results
    """
    # Load calibrator
    calibrator = ModelCalibrator.load_calibration(calibration_path)

    results = []
    for image_path in image_paths:
        try:
            from ml_service import predict_image_with_calibration
            prediction = predict_image_with_calibration(image_path, debug_mode=True)
            results.append({
                'file': Path(image_path).name,
                'disease': prediction['disease'],
                'raw_confidence': prediction['raw_confidence'],
                'calibrated_confidence': prediction['calibrated_confidence'],
                'calibration_method': prediction['calibration_method'],
                'is_uncertain': prediction['is_uncertain']
            })
        except Exception as e:
            logger.warning(f"Failed to process {image_path}: {e}")

    summary = {
        'calibration_info': calibrator.config.to_dict(),
        'validation_results': results,
        'summary_stats': {
            'total_images': len(image_paths),
            'successful_predictions': len(results),
            'avg_raw_confidence': np.mean([r['raw_confidence'] for r in results]) if results else 0,
            'avg_calibrated_confidence': np.mean([r['calibrated_confidence'] for r in results]) if results else 0,
            'uncertain_predictions': sum(1 for r in results if r['is_uncertain'])
        }
    }

    return summary


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Fit calibration for RiceGuard model")
    parser.add_argument("dataset_path", help="Path to calibration dataset directory or JSON file")
    parser.add_argument("--output", help="Output path for calibration parameters", default="calibration_params.json")
    parser.add_argument("--test-size", type=float, default=0.2, help="Test set proportion")
    parser.add_argument("--calib-size", type=float, default=0.2, help="Calibration set proportion")
    parser.add_argument("--random-state", type=int, default=42, help="Random seed")
    parser.add_argument("--metric", choices=['ece', 'brier'], default='ece', help="Primary metric for method selection")

    args = parser.parse_args()

    # Run calibration pipeline
    summary = fit_calibration_pipeline(
        dataset_path=args.dataset_path,
        output_path=args.output,
        test_size=args.test_size,
        calib_size=args.calib_size,
        random_state=args.random_state,
        primary_metric=args.metric
    )

    print(f"\nCalibration completed successfully!")
    print(f"Best method: {summary['best_method']}")
    print(f"Best {args.metric} score: {summary['best_score']:.4f}")
    print(f"Calibration saved to: {args.output}")