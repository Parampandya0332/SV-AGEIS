"""MediaPipe-based Pose Analyzer for Fall Detection.

Uses MediaPipe Pose to extract human landmarks and apply
skeleton-based heuristics to confirm actual fall events
with high accuracy, replacing bounding-box-only logic.
"""

import cv2
import numpy as np
import mediapipe as mp
import logging

logger = logging.getLogger(__name__)

class PoseAnalyzer:
    """Analyzes human poses from image crops to detect falls."""
    
    def __init__(self):
        self.mp_pose = mp.solutions.pose
        self.mp_drawing = mp.solutions.drawing_utils
        # Use static_image_mode=True because we feed independent crops (from YOLO)
        self.pose = self.mp_pose.Pose(
            static_image_mode=True,
            model_complexity=1, # 0=fastest, 1=balanced, 2=most accurate
            enable_segmentation=False,
            min_detection_confidence=0.5
        )
        logger.info("MediaPipe PoseAnalyzer initialized.")

    def analyze_fall(self, person_crop: np.ndarray) -> tuple[bool, float]:
        """
        Analyzes a cropped image of a person to determine if they've fallen.
        
        Args:
            person_crop: BGR numpy image array cropped from original frame
            
        Returns:
            Tuple of (is_fallen_boolean, confidence_float)
        """
        if person_crop is None or person_crop.size == 0:
            return False, 0.0
            
        # Convert BGR to RGB for MediaPipe
        try:
            rgb_crop = cv2.cvtColor(person_crop, cv2.COLOR_BGR2RGB)
        except Exception as e:
            logger.error("Error converting crop for MediaPipe: %s", e)
            return False, 0.0
            
        results = self.pose.process(rgb_crop)
        
        if not results.pose_landmarks:
            return False, 0.0
            
        landmarks = results.pose_landmarks.landmark
        
        # Calculate aspect ratio of the crop as another signal
        h, w = person_crop.shape[:2]
        if float(h) == 0:
            return False, 0.0
        aspect_ratio = w / float(h)
        
        confidence = 0.0
        
        try:
            # MediaPipe y-axis is 0 at top, 1 at bottom
            l_sh = landmarks[self.mp_pose.PoseLandmark.LEFT_SHOULDER.value]
            r_sh = landmarks[self.mp_pose.PoseLandmark.RIGHT_SHOULDER.value]
            l_hp = landmarks[self.mp_pose.PoseLandmark.LEFT_HIP.value]
            r_hp = landmarks[self.mp_pose.PoseLandmark.RIGHT_HIP.value]
            nose = landmarks[self.mp_pose.PoseLandmark.NOSE.value]
            
            # Midpoints in normalized 0-1 range
            sh_c = ((l_sh.x + r_sh.x)/2, (l_sh.y + r_sh.y)/2)
            hp_c = ((l_hp.x + r_hp.x)/2, (l_hp.y + r_hp.y)/2)
            
            # Calculate Torso Angle (0 deg = standing straight, 90 deg = horizontal)
            # dx, dy for vector from hip to shoulder
            dx = sh_c[0] - hp_c[0]
            dy = sh_c[1] - hp_c[1] # Negative if shoulder is above hip
            
            # Use math.atan2(y, x) -> angle from x-axis. 
            # We want angle from vertical Y-axis.
            angle_rad = np.arctan2(abs(dx), abs(dy))
            angle_deg = np.degrees(angle_rad)
            
            # Logic mapping inspirations:
            # < 30 deg: Standing/Walking
            # 30-50 deg: Falling/Slumping
            # > 50 deg: Horizontal/Lying down
            
            if angle_deg > 65:
                confidence += 0.70  # Very horizontal
            elif angle_deg > 45:
                confidence += 0.55  # Solid fall/lean
            elif angle_deg > 30:
                confidence += 0.25  # Starting to fall
                
            # --- New: Shoulder Drop Logic (from user prototype) ---
            # If the shoulders drop significanty relative to the bounding box/person frame
            # Normal standing: shoulder.y is typically 0.1 - 0.2
            # Falling/Collapse: shoulder.y increases (drops in image coords)
            avg_sh_y = (l_sh.y + r_sh.y) / 2.0
            avg_hp_y = (l_hp.y + r_hp.y) / 2.0
            
            # If shoulders are low in the crop OR close to hip level
            if avg_sh_y > 0.45: # Shoulders dropped below center of person frame
                confidence += 0.25
            elif avg_sh_y > 0.35:
                confidence += 0.15
                
            # Vertical Compression (Shoulder to Hip height)
            v_torso_dist = abs(avg_hp_y - avg_sh_y)
            if v_torso_dist < 0.15: # Torso is compressed vertically (horizontal person)
                confidence += 0.25
            elif v_torso_dist < 0.25:
                confidence += 0.1
            
            # Aspect Ratio Boost
            if aspect_ratio >= 1.3:
                confidence += 0.15
            elif aspect_ratio >= 1.0:
                confidence += 0.05
                
            # Head Height Signal
            if nose.y > hp_c[1]:
                confidence += 0.4    # Head below hips
            elif nose.y > sh_c[1]:
                confidence += 0.2    # Head dropped below shoulders
                
        except (IndexError, AttributeError):
            pass
            
        # Cap confidence and finalize
        confidence = min(confidence, 0.98)
        
        # --- IDENTITY AWARENESS (Placeholder) ---
        # Note: In future versions, face_recognition logic will be integrated here
        # to retrieve user metadata (medical history, contacts) upon fall detection.
        
        is_fall = confidence >= 0.45
        return is_fall, confidence



