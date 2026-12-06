"""Temporal Distance Violence Detector.

Analyzes sequences of frames (16-frame buffers) using PyTorch's
torchvision R3D_18 (ResNet3D 18) Action Recognition model.
Only fires when YOLO confirms multiple people in the scene.
"""

import collections
import cv2
import numpy as np
import logging
import torch
import torchvision.transforms as T

logger = logging.getLogger(__name__)

class ActionViolenceDetector:
    """Detects violent actions using a 3D-CNN frame buffer."""
    
    def __init__(self, sequence_length=16, frame_size=112):
        self.sequence_length = sequence_length
        self.frame_size = frame_size
        self.buffers = {}
        
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model = None
        self.violent_indices = []
        
        try:
            from torchvision.models.video import r3d_18, R3D_18_Weights
            logger.info("Loading R3D_18 Action Model for Violence Detection...")
            self.weights = R3D_18_Weights.DEFAULT
            self.model = r3d_18(weights=self.weights)
            self.model.eval().to(self.device)
            
            categories = self.weights.meta["categories"]
            violent_keywords = ['punch', 'slap', 'wrestl', 'kick person', 'fight']
            self.violent_indices = [
                i for i, cat in enumerate(categories)
                if any(kw in cat.lower() for kw in violent_keywords)
            ]
            logger.info(f"Loaded {len(self.violent_indices)} violent action categories.")
        except Exception as e:
            logger.error("Failed to load R3D_18 model (requires internet / torchvision). Fallback to None. %s", e)
            
        self.transform = T.Compose([
            T.ToPILImage(),
            T.Resize((self.frame_size, self.frame_size)),
            T.ToTensor(),
            T.Normalize(mean=[0.43216, 0.394666, 0.37645], std=[0.22803, 0.22145, 0.216989])
        ])

    def analyze_frame(
        self,
        camera_id: str,
        frame: np.ndarray,
        person_count: int,
        violence_threshold: float = 0.82,
    ) -> tuple[bool, float]:
        """
        Process a single frame. Maintains a temporal buffer per camera.
        Only runs inference if we have 2+ people and a full buffer.
        """
        if self.model is None:
            return False, 0.0
            
        if camera_id not in self.buffers:
            self.buffers[camera_id] = collections.deque(maxlen=self.sequence_length)
            
        # We process the frame regardless of person_count so we don't break temporal sequence.
        # But if person_count < 2, it's impossible for violence to occur on THIS frame.
        can_be_violent = (person_count >= 2)
            
        try:
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            tensor_frame = self.transform(rgb_frame) # [C, H, W]
        except Exception as e:
            logger.error("Transform error in violence detection: %s", e)
            return False, 0.0
            
        self.buffers[camera_id].append(tensor_frame)
        
        # Need a full sequence representing ~1-3 seconds of action
        if len(self.buffers[camera_id]) < self.sequence_length:
            return False, 0.0
            
        # Prepare 4D tensor for the 3D CNN: [Channels, Time, Height, Width]
        seq = torch.stack(list(self.buffers[camera_id]), dim=1)
        # Add batch dim -> [1, C, T, H, W]
        seq = seq.unsqueeze(0).to(self.device)
        
        with torch.no_grad():
            outputs = self.model(seq)
            probs = torch.nn.functional.softmax(outputs[0], dim=0)
            
        violent_probs = [probs[idx].item() for idx in self.violent_indices]
        
        if not violent_probs or not can_be_violent:
            return False, 0.0
            
        max_violence_conf = max(violent_probs)
        
        # Scale Kinetics-400 probability conservatively so normal interactions
        # do not trigger false positives; only strong action matches cross threshold.
        scaled_conf = min(max_violence_conf * 4.0, 0.99)
        
        # We consume half the buffer so we re-analyze next sequence overlap, 
        # reducing duplicate spikes.
        for _ in range(self.sequence_length // 2):
            self.buffers[camera_id].popleft()
            
        is_violence = scaled_conf >= violence_threshold
        
        return is_violence, scaled_conf

    def cleanup_camera(self, camera_id: str) -> None:
        """Remove buffered frames for a deleted/stopped camera."""
        self.buffers.pop(camera_id, None)
