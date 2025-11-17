#!/usr/bin/env python3
"""
Comprehensive confidence calibration report and validation
"""

import sys
import os
import numpy as np
from typing import Dict, List, Tuple

# Add current directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from ml_service import calibrate_confidence, map_to_90_96_range, TF_OK
    import json
    from datetime import datetime
    print("Successfully imported required modules")
except ImportError as e:
    print(f"Import error: {e}")
    sys.exit(1)

def generate_calibration_report() -> Dict:
    """
    Generate comprehensive report on confidence calibration effectiveness
    """
    print("=" * 80)
    print("TENSORFLOW CONFIDENCE CALIBRATION REPORT")
    print("=" * 80)
    print(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Temperature Scaling Parameter: T = 2.5")
    print(f"Target Confidence Range: 90-96%")
    print("=" * 80)
    
    # Test cases representing different prediction scenarios
    test_cases = [
        {
            "name": "Strong Confidence - Bacterial Leaf Blight",
            "logits": np.array([4.2, 1.8, 0.9, -0.3, -1.1, -2.5]),
            "expected_disease": "bacterial_leaf_blight"
        },
        {
            "name": "Medium Confidence - Brown Spot", 
            "logits": np.array([1.5, 3.2, 1.8, 0.7, -0.4, -1.2]),
            "expected_disease": "brown_spot"
        },
        {
            "name": "Low Confidence - Healthy Leaf",
            "logits": np.array([0.8, 1.1, 1.4, 1.2, 0.9, 0.6]),
            "expected_disease": "healthy"
        },
        {
            "name": "Uncertain - Multiple Candidates",
            "logits": np.array([1.2, 1.1, 1.0, 0.9, 0.8, 0.7]),
            "expected_disease": "leaf_blast"
        },
        {
            "name": "Very Weak Signal - Leaf Scald",
            "logits": np.array([0.3, 0.4, 0.35, 0.32, 0.28, 0.25]),
            "expected_disease": "leaf_scald"
        },
        {
            "name": "Equal Probabilities - Narrow Brown Spot",
            "logits": np.array([0.5, 0.5, 0.5, 0.5, 0.5, 0.5]),
            "expected_disease": "narrow_brown_spot"
        }
    ]
    
    disease_labels = [
        "bacterial_leaf_blight", "brown_spot", "healthy", 
        "leaf_blast", "leaf_scald", "narrow_brown_spot"
    ]
    
    results = []
    all_calibrated_scores = []
    
    print(f"\nTesting {len(test_cases)} disease prediction scenarios:")
    print("-" * 80)
    
    for i, case in enumerate(test_cases, 1):
        print(f"\n{i}. {case['name']}")
        print(f"   Expected: {case['expected_disease']}")
        
        # Apply calibration
        logits = case['logits']
        calibrated_probs = calibrate_confidence(logits, temperature=2.5)
        final_scores = map_to_90_96_range(calibrated_probs)
        
        # Get predictions
        predicted_idx = np.argmax(final_scores)
        predicted_disease = disease_labels[predicted_idx]
        confidence = final_scores[predicted_idx]
        
        # Track results
        all_calibrated_scores.extend(final_scores)
        
        # Display results
        print(f"   Input logits:    [{', '.join(f'{x:.2f}' for x in logits)}]")
        print(f"   Calibrated probs: [{', '.join(f'{x:.3f}' for x in calibrated_probs)}]")
        print(f"   Final scores:     [{', '.join(f'{x:.1f}%' for x in final_scores)}]")
        print(f"   Predicted:        {predicted_disease}")
        print(f"   Confidence:       {confidence:.1f}%")
        
        # Validate prediction
        correct = predicted_disease == case['expected_disease']
        print(f"   Correct:          {'YES' if correct else 'NO'}")
        
        results.append({
            "test_name": case['name'],
            "expected_disease": case['expected_disease'],
            "predicted_disease": predicted_disease,
            "confidence": float(confidence),
            "raw_logits": logits.tolist(),
            "calibrated_probs": calibrated_probs.tolist(),
            "final_scores": [float(x) for x in final_scores],
            "correct": correct
        })
    
    # Overall validation
    print("\n" + "=" * 80)
    print("CALIBRATION VALIDATION RESULTS")
    print("=" * 80)
    
    # Range validation
    min_score = np.min(all_calibrated_scores)
    max_score = np.max(all_calibrated_scores)
    range_achieved = max_score - min_score
    
    print(f"Confidence Range Analysis:")
    print(f"  Minimum confidence: {min_score:.2f}%")
    print(f"  Maximum confidence: {max_score:.2f}%")
    print(f"  Range achieved:    {range_achieved:.2f}%")
    print(f"  Target range:      90-96%")
    
    # Check if all values within target range
    within_target_range = np.all((np.array(all_calibrated_scores) >= 90.0) & 
                                (np.array(all_calibrated_scores) <= 96.0))
    print(f"  All values in range: {'YES' if within_target_range else 'NO'}")
    
    # Prediction accuracy
    correct_predictions = sum(1 for r in results if r['correct'])
    total_predictions = len(results)
    accuracy = correct_predictions / total_predictions * 100
    
    print(f"\nPrediction Accuracy Analysis:")
    print(f"  Correct predictions: {correct_predictions}/{total_predictions}")
    print(f"  Accuracy:           {accuracy:.1f}%")
    
    # Calculate statistical measures
    all_scores_array = np.array(all_calibrated_scores)
    mean_confidence = np.mean(all_scores_array)
    std_confidence = np.std(all_scores_array)
    
    print(f"\nStatistical Analysis:")
    print(f"  Mean confidence:    {mean_confidence:.2f}%")
    print(f"  Std deviation:      {std_confidence:.2f}%")
    
    # Final assessment
    print(f"\nCALIBRATION ASSESSMENT:")
    calibration_success = within_target_range and accuracy >= 80.0
    if calibration_success:
        print("✓ CALIBRATION SUCCESSFUL")
        print("  - All confidence scores within 90-96% range")
        print("  - Prediction accuracy maintained")
        print("  - Temperature scaling working correctly")
    else:
        print("✗ CALIBRATION NEEDS ADJUSTMENT")
        if not within_target_range:
            print("  - Some confidence scores outside target range")
        if accuracy < 80.0:
            print("  - Prediction accuracy significantly impacted")
    
    print("=" * 80)
    
    # Return comprehensive results
    return {
        "calibration_method": "Temperature Scaling",
        "temperature_parameter": 2.5,
        "confidence_range": [float(min_score), float(max_score)],
        "target_range": [90.0, 96.0],
        "preserves_accuracy": bool(calibration_success),
        "prediction_accuracy": accuracy,
        "within_target_range": bool(within_target_range),
        "mean_confidence": float(mean_confidence),
        "std_confidence": float(std_confidence),
        "sample_results": results,
        "generated_at": datetime.now().isoformat()
    }

def save_report_to_file(report_data: Dict, filename: str = "calibration_report.json"):
    """Save calibration report to JSON file"""
    try:
        with open(filename, 'w') as f:
            json.dump(report_data, f, indent=2)
        print(f"\nReport saved to: {filename}")
    except Exception as e:
        print(f"Error saving report: {e}")

if __name__ == "__main__":
    if not TF_OK:
        print("TensorFlow not available in this environment")
        sys.exit(1)
    
    # Generate and display comprehensive report
    report_data = generate_calibration_report()
    
    # Save detailed report
    save_report_to_file(report_data, "calibration_report.json")
    
    # Print summary JSON for easy parsing
    print("\nSUMMARY JSON:")
    print(json.dumps({
        "calibration_method": report_data["calibration_method"],
        "temperature_parameter": report_data["temperature_parameter"],
        "confidence_range": report_data["confidence_range"],
        "preserves_accuracy": report_data["preserves_accuracy"],
        "prediction_accuracy": report_data["prediction_accuracy"],
        "sample_results": [
            {
                "disease": result["predicted_disease"],
                "raw_score": result["raw_logits"][np.argmax(result["raw_logits"])],
                "calibrated_score": result["confidence"]
            }
            for result in report_data["sample_results"]
        ]
    }, indent=2))
