import numpy as np
import logging

logger = logging.getLogger(__name__)

class ProximityHarassmentDetector:
    """Heuristic-based harassment detector using proximity metrics.
    
    Identifies potential harassment based on physical closeness between 
    detected people normalized to their average bounding box size.
    """
    
    def __init__(self, proximity_threshold: float = 0.35, confidence_threshold: float = 0.6):
        self.proximity_threshold = proximity_threshold
        self.confidence_threshold = confidence_threshold

    def analyze_frame(self, person_bboxes: list[list[float]]) -> tuple[bool, float]:
        """Analyze person bounding boxes for suspicious proximity.
        
        Args:
            person_bboxes: List of [x1, y1, x2, y2] bounding boxes.
            
        Returns:
            A tuple of (detected, confidence).
        """
        harassment_confidence = 0.0
        harassment_detected = False
        
        if len(person_bboxes) < 2:
            return False, 0.0

        for i in range(len(person_bboxes)):
            for j in range(i + 1, len(person_bboxes)):
                b1 = person_bboxes[i]
                b2 = person_bboxes[j]
                
                # Calculate center distance relative to average width/height
                c1 = [(b1[0] + b1[2]) / 2, (b1[1] + b1[3]) / 2]
                c2 = [(b2[0] + b2[2]) / 2, (b2[1] + b2[3]) / 2]
                
                w1, h1 = b1[2] - b1[0], b1[3] - b1[1]
                w2, h2 = b2[2] - b2[0], b2[3] - b2[1]
                
                w_avg = (w1 + w2) / 2
                h_avg = (h1 + h2) / 2
                
                if w_avg <= 0 or h_avg <= 0:
                    continue
                
                # Normalize distances
                dx = abs(c1[0] - c2[0]) / w_avg
                dy = abs(c1[1] - c2[1]) / h_avg
                
                # If people are overlapping or extremely close
                if dx < self.proximity_threshold and dy < self.proximity_threshold:
                    # Score scales inversely with distance
                    proximity_score = 1.0 - (max(dx, dy) / self.proximity_threshold)
                    # Base confidence of 0.4 + boost up to 0.4 based on closeness
                    current_conf = 0.4 + (0.4 * proximity_score)
                    
                    if current_conf > harassment_confidence:
                        harassment_confidence = current_conf
        
        if harassment_confidence > self.confidence_threshold:
            harassment_detected = True
            
        return harassment_detected, harassment_confidence
