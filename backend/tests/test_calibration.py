"""
Comprehensive test suite for confidence calibration module.

Tests temperature scaling, Platt scaling, isotonic regression,
and integration with the ML service and API endpoints.
"""

from __future__ import annotations

import json
import numpy as np
import pytest
from unittest.mock import patch, MagicMock

from calibration import (
    ModelCalibrator,
    CalibrationConfig,
    calculate_ece,
    calculate_brier_score,
    optimize_temperature,
    apply_temperature_scaling,
    fit_platt_scaling,
    fit_isotonic_regression,
    create_calibration_report
)


class TestCalibrationMetrics:
    """Test calibration metric calculations."""

    @pytest.fixture
    def sample_data(self):
        """Create sample data for testing calibration metrics."""
        np.random.seed(42)
        n_samples = 1000
        n_classes = 6

        # Generate confidences and predictions
        confidences = np.random.beta(2, 5, n_samples)  # Skewed towards lower values
        predictions = np.random.randint(0, n_classes, n_samples)
        labels = np.random.randint(0, n_classes, n_samples)

        # Make some predictions correct to simulate realistic scenario
        correct_mask = np.random.random(n_samples) < 0.7
        labels[correct_mask] = predictions[correct_mask]

        return confidences, predictions, labels

    def test_calculate_ece(self, sample_data):
        """Test Expected Calibration Error calculation."""
        confidences, predictions, labels = sample_data

        ece, bin_bounds, bin_accs, bin_confs, bin_counts = calculate_ece(
            confidences, predictions, labels, n_bins=10
        )

        # Basic sanity checks
        assert 0 <= ece <= 1, "ECE should be between 0 and 1"
        assert len(bin_bounds) == 11, "Should have 11 bin boundaries for 10 bins"
        assert len(bin_accs) == 10, "Should have 10 bin accuracies"
        assert len(bin_confs) == 10, "Should have 10 bin confidences"
        assert len(bin_counts) == 10, "Should have 10 bin counts"
        assert bin_counts.sum() == len(confidences), "All samples should be binned"

    def test_calculate_ece_perfect_calibration(self):
        """Test ECE calculation with perfectly calibrated predictions."""
        confidences = np.array([0.9, 0.8, 0.7, 0.6, 0.5])
        predictions = np.array([0, 1, 2, 3, 4])
        labels = np.array([0, 1, 2, 3, 4])  # All predictions correct

        ece, _, _, _, _ = calculate_ece(confidences, predictions, labels, n_bins=5)

        assert ece < 0.1, "Perfect calibration should have very low ECE"

    def test_calculate_ece_poor_calibration(self):
        """Test ECE calculation with poorly calibrated predictions."""
        confidences = np.array([0.9, 0.8, 0.7, 0.6, 0.5])
        predictions = np.array([0, 1, 2, 3, 4])
        labels = np.array([4, 3, 2, 1, 0])  # All predictions wrong

        ece, _, _, _, _ = calculate_ece(confidences, predictions, labels, n_bins=5)

        assert ece > 0.3, "Poor calibration should have high ECE"

    def test_calculate_brier_score(self):
        """Test Brier Score calculation."""
        n_samples = 100
        n_classes = 6

        # Generate random probability distributions
        probs = np.random.dirichlet(np.ones(n_classes), n_samples)
        labels = np.random.randint(0, n_classes, n_samples)

        brier = calculate_brier_score(probs, labels)

        # Basic sanity checks
        assert 0 <= brier <= 1, "Brier score should be between 0 and 1"
        assert isinstance(brier, float), "Brier score should be a float"

    def test_calculate_brier_score_perfect_predictions(self):
        """Test Brier score with perfect predictions."""
        probs = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
        labels = np.array([0, 1, 2])

        brier = calculate_brier_score(probs, labels)

        assert brier == 0.0, "Perfect predictions should have Brier score of 0"


class TestTemperatureScaling:
    """Test temperature scaling calibration."""

    @pytest.fixture
    def sample_logits(self):
        """Create sample logits for testing."""
        np.random.seed(42)
        n_samples = 100
        n_classes = 6

        # Generate logits with some structure
        logits = np.random.randn(n_samples, n_classes)
        # Make some predictions more confident
        logits[:, 0] += 2.0  # Boost confidence for class 0

        return logits

    @pytest.fixture
    def sample_labels(self):
        """Create sample labels for testing."""
        np.random.seed(42)
        n_samples = 100
        n_classes = 6

        # Create labels with some correlation to boosted logits
        labels = np.zeros(n_samples, dtype=int)
        # Make class 0 more likely but not guaranteed
        labels = np.random.choice(n_classes, n_samples, p=[0.4, 0.12, 0.12, 0.12, 0.12, 0.12])

        return labels

    def test_optimize_temperature(self, sample_logits, sample_labels):
        """Test temperature optimization."""
        temperature = optimize_temperature(sample_logits, sample_labels)

        assert temperature > 0, "Temperature should be positive"
        assert isinstance(temperature, float), "Temperature should be a float"

    def test_apply_temperature_scaling(self, sample_logits):
        """Test temperature scaling application."""
        temperature = 2.0
        scaled_probs = apply_temperature_scaling(sample_logits, temperature)

        # Check that output is a valid probability distribution
        assert scaled_probs.shape == sample_logits.shape, "Output shape should match input"
        assert np.allclose(scaled_probs.sum(axis=1), 1.0, atol=1e-6), "Probabilities should sum to 1"
        assert np.all(scaled_probs >= 0), "Probabilities should be non-negative"

        # Higher temperature should lead to more uniform distributions
        uniform_probs = apply_temperature_scaling(sample_logits, 100.0)
        assert uniform_probs.std() < scaled_probs.std(), "Higher temperature should reduce variance"

    def test_temperature_scaling_preserves_ordering(self, sample_logits):
        """Test that temperature scaling preserves prediction ordering."""
        # Get original predictions
        probs = np.exp(sample_logits) / np.exp(sample_logits).sum(axis=1, keepdims=True)
        original_preds = np.argmax(probs, axis=1)

        # Apply temperature scaling
        scaled_probs = apply_temperature_scaling(sample_logits, 2.0)
        scaled_preds = np.argmax(scaled_probs, axis=1)

        # Predictions should be the same
        np.testing.assert_array_equal(original_preds, scaled_preds)


class TestPlattScaling:
    """Test Platt scaling calibration."""

    @pytest.fixture
    def sample_probs_labels(self):
        """Create sample probabilities and labels."""
        np.random.seed(42)
        n_samples = 200
        n_classes = 4

        # Generate base probabilities
        probs = np.random.dirichlet(np.ones(n_classes), n_samples)
        labels = np.random.randint(0, n_classes, n_samples)

        # Make probabilities somewhat correlated with labels
        for i in range(n_samples):
            probs[i, labels[i]] = max(probs[i, labels[i]], 0.3)
            probs[i] = probs[i] / probs[i].sum()

        return probs, labels

    def test_fit_platt_scaling(self, sample_probs_labels):
        """Test Platt scaling fitting."""
        probs, labels = sample_probs_labels
        calibrators = fit_platt_scaling(probs, labels)

        assert len(calibrators) == probs.shape[1], "Should have calibrator for each class"
        for cls, calibrator in calibrators.items():
            assert hasattr(calibrator, 'coef_'), "Calibrator should be fitted"
            assert hasattr(calibrator, 'intercept_'), "Calibrator should be fitted"

    def test_platt_scaling_properties(self, sample_probs_labels):
        """Test that Platt scaling has reasonable properties."""
        probs, labels = sample_probs_labels
        calibrators = fit_platt_scaling(probs, labels)

        # Test with the same probabilities used for fitting
        calibrated_probs = np.zeros_like(probs)
        for cls in range(probs.shape[1]):
            if cls in calibrators:
                calibrated_probs[:, cls] = calibrators[cls].predict_proba(
                    probs[:, cls].reshape(-1, 1)
                )[:, 1]
            else:
                calibrated_probs[:, cls] = probs[:, cls]

        # Check that output is still a valid probability distribution
        calibrated_probs = calibrated_probs / calibrated_probs.sum(axis=1, keepdims=True)
        assert np.allclose(calibrated_probs.sum(axis=1), 1.0, atol=1e-6), "Probabilities should sum to 1"


class TestIsotonicRegression:
    """Test isotonic regression calibration."""

    @pytest.fixture
    def sample_confidence_data(self):
        """Create sample confidence data for isotonic regression."""
        np.random.seed(42)
        n_samples = 200

        # Generate confidences (skewed towards higher values)
        confidences = np.random.beta(2, 1, n_samples)
        predictions = np.random.randint(0, 6, n_samples)

        # Create labels with some correlation to confidences
        labels = predictions.copy()
        # Higher confidence predictions are more likely to be correct
        correct_mask = np.random.random(n_samples) < confidences
        wrong_predictions = np.random.randint(0, 6, n_samples)
        labels[~correct_mask] = wrong_predictions[~correct_mask]

        return confidences, predictions, labels

    def test_fit_isotonic_regression(self, sample_confidence_data):
        """Test isotonic regression fitting."""
        confidences, predictions, labels = sample_confidence_data
        calibrators = fit_isotonic_regression(confidences, predictions, labels)

        assert len(calibrators) > 0, "Should have fitted some calibrators"
        for cls, calibrator in calibrators.items():
            assert hasattr(calibrator, 'X_'), "Calibrator should be fitted"
            assert hasattr(calibrator, 'y_'), "Calibrator should be fitted"

    def test_isotonic_regression_monotonic(self, sample_confidence_data):
        """Test that isotonic regression preserves monotonicity."""
        confidences, predictions, labels = sample_confidence_data
        calibrators = fit_isotonic_regression(confidences, predictions, labels)

        if calibrators:
            # Test with one calibrator
            calibrator = list(calibrators.values())[0]
            test_confidences = np.linspace(0, 1, 100)
            calibrated = calibrator.transform(test_confidences)

            # Check monotonicity (calibrated values should be non-decreasing)
            assert np.all(np.diff(calibrated) >= -1e-10), "Isotonic regression should be monotonic"


class TestModelCalibrator:
    """Test the main ModelCalibrator class."""

    @pytest.fixture
    def sample_calibration_data(self):
        """Create sample data for testing ModelCalibrator."""
        np.random.seed(42)
        n_samples = 300
        n_classes = 6

        # Generate logits with some structure
        logits = np.random.randn(n_samples, n_classes)
        logits[:, 0] += 1.5  # Boost class 0

        # Create labels with correlation to boosted logits
        labels = np.random.choice(n_classes, n_samples, p=[0.4, 0.12, 0.12, 0.12, 0.12, 0.12])

        return logits, labels

    def test_calibrator_initialization(self):
        """Test ModelCalibrator initialization."""
        config = CalibrationConfig(method='temperature')
        calibrator = ModelCalibrator(config)

        assert calibrator.config.method == 'temperature'
        assert not calibrator.fitted

    def test_fit_temperature_scaling(self, sample_calibration_data):
        """Test fitting temperature scaling."""
        logits, labels = sample_calibration_data
        calibrator = ModelCalibrator()

        config = calibrator.fit(logits, labels, method='temperature')

        assert calibrator.fitted
        assert config.method == 'temperature'
        assert config.temperature > 0
        assert hasattr(config, 'ece_before')
        assert hasattr(config, 'ece_after')

    def test_fit_platt_scaling(self, sample_calibration_data):
        """Test fitting Platt scaling."""
        logits, labels = sample_calibration_data
        calibrator = ModelCalibrator()

        config = calibrator.fit(logits, labels, method='platt')

        assert calibrator.fitted
        assert config.method == 'platt'
        assert len(calibrator.platt_calibrators) > 0

    def test_transform_without_fitting(self, sample_calibration_data):
        """Test transform without fitting falls back to raw probabilities."""
        logits, _ = sample_calibration_data
        calibrator = ModelCalibrator()

        # Should not raise error and return raw probabilities
        transformed = calibrator.transform(logits)

        assert transformed.shape == logits.shape
        assert np.allclose(transformed.sum(axis=1), 1.0, atol=1e-6)

    def test_predict_with_calibration(self, sample_calibration_data):
        """Test predict_with_calibration method."""
        logits, labels = sample_calibration_data
        calibrator = ModelCalibrator()
        calibrator.fit(logits, labels, method='temperature')

        # Test with single sample
        single_logits = logits[0:1]
        pred_class, pred_probs, confidence = calibrator.predict_with_calibration(single_logits)

        assert isinstance(pred_class, int)
        assert pred_probs.shape == (logits.shape[1],)
        assert 0 <= confidence <= 1

    def test_save_load_calibration(self, sample_calibration_data, tmp_path):
        """Test saving and loading calibration."""
        logits, labels = sample_calibration_data
        calibrator = ModelCalibrator()
        calibrator.fit(logits, labels, method='temperature')

        # Save calibration
        save_path = tmp_path / "test_calibration.json"
        calibrator.save_calibration(save_path)

        assert save_path.exists()

        # Load calibration
        loaded_calibrator = ModelCalibrator.load_calibration(save_path)

        assert loaded_calibrator.config.method == calibrator.config.method
        assert loaded_calibrator.config.temperature == calibrator.config.temperature
        assert loaded_calibrator.fitted

        # Test that predictions are the same
        single_logits = logits[0:1]
        orig_pred = calibrator.predict_with_calibration(single_logits)
        loaded_pred = loaded_calibrator.predict_with_calibration(single_logits)

        assert orig_pred[0] == loaded_pred[0]  # Same predicted class
        np.testing.assert_allclose(orig_pred[1], loaded_pred[1], atol=1e-6)  # Same probs

    def test_create_calibration_report(self, sample_calibration_data):
        """Test calibration report creation."""
        logits, labels = sample_calibration_data
        calibrator = ModelCalibrator()
        calibrator.fit(logits, labels, method='temperature')

        # Split data for testing
        split_idx = len(logits) // 2
        test_logits = logits[split_idx:]
        test_labels = labels[split_idx:]

        report = create_calibration_report(calibrator, test_logits, test_labels)

        assert 'method' in report
        assert 'raw_metrics' in report
        assert 'calibrated_metrics' in report
        assert 'improvements' in report
        assert 'reliability_data' in report

        # Check that improvements are reasonable
        assert 'ece_improvement' in report['improvements']
        assert 'ordering_preserved' in report['improvements']


class TestCalibrationIntegration:
    """Test integration with ML service and API endpoints."""

    def test_ml_service_import(self):
        """Test that ML service imports correctly with calibration."""
        try:
            from ml_service import predict_image_with_calibration, get_calibrator, get_model_info
            assert callable(predict_image_with_calibration)
            assert callable(get_calibrator)
            assert callable(get_model_info)
        except ImportError as e:
            pytest.skip(f"ML service not available: {e}")

    @patch('ml_service.get_model')
    @patch('ml_service.get_labels')
    @patch('ml_service.get_calibrator')
    @patch('ml_service._preprocess')
    def test_predict_image_with_calibration_mock(
        self, mock_preprocess, mock_get_calibrator, mock_get_labels, mock_get_model
    ):
        """Test predict_image_with_calibration with mocked dependencies."""
        # Setup mocks
        mock_model = MagicMock()
        mock_model.predict.return_value = np.array([[0.1, 0.6, 0.2, 0.05, 0.03, 0.02]])
        mock_get_model.return_value = mock_model

        mock_labels = ['bacterial_leaf_blight', 'brown_spot', 'healthy', 'leaf_blast', 'leaf_scald', 'narrow_brown_spot']
        mock_get_labels.return_value = mock_labels

        mock_calibrator = MagicMock()
        mock_calibrator.config.fitted = True
        mock_calibrator.config.method = 'temperature'
        mock_calibrator.config.temperature = 1.5
        mock_calibrator.config.version = '1.0'
        mock_calibrator.config.ece_before = 0.15
        mock_calibrator.config.ece_after = 0.08
        mock_calibrator.transform.return_value = np.array([[0.05, 0.65, 0.2, 0.05, 0.03, 0.02]])
        mock_get_calibrator.return_value = mock_calibrator

        mock_preprocess.return_value = np.random.rand(1, 224, 224, 3)

        # Test the function
        from ml_service import predict_image_with_calibration

        result = predict_image_with_calibration("test_image.jpg", debug_mode=True)

        # Verify result structure
        assert 'disease' in result
        assert 'raw_logits' in result
        assert 'raw_probabilities' in result
        assert 'calibrated_probabilities' in result
        assert 'raw_confidence' in result
        assert 'calibrated_confidence' in result
        assert 'calibration_method' in result
        assert 'calibration_version' in result
        assert 'model_version' in result
        assert 'ece_before' in result
        assert 'ece_after' in result
        assert 'is_uncertain' in result
        assert 'debug_info' in result

        # Check values
        assert result['disease'] == 'brown_spot'
        assert result['calibration_method'] == 'temperature'
        assert result['calibrated_confidence'] > result['raw_confidence']

    @patch('ml_service.get_model')
    def test_calibration_edge_cases(self, mock_get_model):
        """Test calibration edge cases and error handling."""
        # Test with perfect probabilities
        mock_model = MagicMock()
        mock_model.predict.return_value = np.array([[0.8, 0.1, 0.05, 0.03, 0.015, 0.005]])
        mock_get_model.return_value = mock_model

        with patch('ml_service.get_labels'), patch('ml_service.get_calibrator'), patch('ml_service._preprocess'):
            from ml_service import predict_image_with_calibration

            # Should handle edge cases gracefully
            result = predict_image_with_calibration("test_image.jpg")
            assert isinstance(result, dict)


class TestCalibrationFitter:
    """Test the calibration fitting utilities."""

    def test_calibration_dataset_creation(self):
        """Test CalibrationDataset creation and methods."""
        from calibration_fitter import CalibrationDataset

        # Test with simple data
        image_paths = ["img1.jpg", "img2.jpg", "img3.jpg"]
        labels = ["class1", "class2", "class1"]

        dataset = CalibrationDataset(image_paths, labels)

        assert len(dataset.image_paths) == 3
        assert len(dataset.labels) == 3
        assert dataset.label_to_idx["class1"] == 0  # Alphabetical order
        assert dataset.idx_to_label[0] == "class1"

        encoded = dataset.get_encoded_labels()
        assert len(encoded) == 3
        assert encoded[0] == 0  # class1 -> 0
        assert encoded[1] == 1  # class2 -> 1