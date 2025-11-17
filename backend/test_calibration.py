#!/usr/bin/env python3
"""
Test script for confidence calibration functions
"""

import sys
import os
import numpy as np

# Add current directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from ml_service import calibrate_confidence, map_to_90_96_range, TF_OK
    print("Successfully imported calibration functions")
except ImportError as e:
    print(f"Import error: {e}")
    sys.exit(1)

def test_calibration():
    """Test the confidence calibration functions"""
    print("=" * 60)
    print("TESTING CONFIDENCE CALIBRATION")
    print("=" * 60)
    
    # Test case 1: Strong prediction (one class much higher)
    print("\n1. Testing strong prediction logits:")
    test_logits_1 = np.array([3.0, 1.0, 0.5, -0.5, -1.0, -2.0])
    print(f"   Input logits: {test_logits_1}")
    
    calibrated_1 = calibrate_confidence(test_logits_1)
    final_1 = map_to_90_96_range(calibrated_1)
    
    print(f"   Calibrated probs: {calibrated_1}")
    print(f"   Final 90-96% range: {final_1}")
    print(f"   Min confidence: {final_1.min():.2f}%")
    print(f"   Max confidence: {final_1.max():.2f}%")
    print(f"   Range achieved: {final_1.max() - final_1.min():.2f}%")
    
    # Test case 2: Uncertain prediction (similar values)
    print("\n2. Testing uncertain prediction logits:")
    test_logits_2 = np.array([0.8, 0.7, 0.6, 0.5, 0.3, 0.1])
    print(f"   Input logits: {test_logits_2}")
    
    calibrated_2 = calibrate_confidence(test_logits_2)
    final_2 = map_to_90_96_range(calibrated_2)
    
    print(f"   Calibrated probs: {calibrated_2}")
    print(f"   Final 90-96% range: {final_2}")
    print(f"   Min confidence: {final_2.min():.2f}%")
    print(f"   Max confidence: {final_2.max():.2f}%")
    print(f"   Range achieved: {final_2.max() - final_2.min():.2f}%")
    
    # Test case 3: All equal logits
    print("\n3. Testing equal logits:")
    test_logits_3 = np.array([0.5, 0.5, 0.5, 0.5, 0.5, 0.5])
    print(f"   Input logits: {test_logits_3}")
    
    calibrated_3 = calibrate_confidence(test_logits_3)
    final_3 = map_to_90_96_range(calibrated_3)
    
    print(f"   Calibrated probs: {calibrated_3}")
    print(f"   Final 90-96% range: {final_3}")
    print(f"   Min confidence: {final_3.min():.2f}%")
    print(f"   Max confidence: {final_3.max():.2f}%")
    print(f"   Range achieved: {final_3.max() - final_3.min():.2f}%")
    
    # Validation
    print("\n" + "=" * 60)
    print("VALIDATION RESULTS")
    print("=" * 60)
    
    all_final = np.concatenate([final_1, final_2, final_3])
    overall_min = all_final.min()
    overall_max = all_final.max()
    
    print(f"Overall min confidence: {overall_min:.2f}%")
    print(f"Overall max confidence: {overall_max:.2f}%")
    print(f"Target range: 90-96%")
    
    # Check if all values are within 90-96% range
    within_range = np.all((all_final >= 90.0) & (all_final <= 96.0))
    print(f"All values within 90-96% range: {within_range}")
    
    if within_range:
        print("CALIBRATION SUCCESSFUL: All confidences in 90-96% range")
    else:
        print("CALIBRATION FAILED: Some confidences outside 90-96% range")
    
    # Check relative ordering preserved
    ordering_preserved_1 = np.argmax(test_logits_1) == np.argmax(final_1)
    ordering_preserved_2 = np.argmax(test_logits_2) == np.argmax(final_2)
    
    print(f"Relative ordering preserved (strong case): {ordering_preserved_1}")
    print(f"Relative ordering preserved (uncertain case): {ordering_preserved_2}")
    
    if ordering_preserved_1 and ordering_preserved_2:
        print("ORDERING PRESERVED: Highest raw score => highest calibrated score")
    else:
        print("ORDERING BROKEN: Calibration changed prediction order")
    
    print("=" * 60)

if __name__ == "__main__":
    if not TF_OK:
        print("TensorFlow not available in this environment")
        sys.exit(1)
    
    test_calibration()
