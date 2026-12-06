"""Lighting condition analyzer for camera frames.

Classifies frame brightness into discrete lighting statuses
using grayscale mean intensity thresholds.
"""

import cv2
import numpy as np


def analyze_brightness(frame: np.ndarray) -> tuple[float, str]:
    """Analyze the brightness of a frame and classify lighting conditions.

    Converts the frame to grayscale, computes the mean pixel intensity,
    and maps it to a human-readable lighting status.

    Args:
        frame: BGR image as a NumPy array (H, W, 3).

    Returns:
        A tuple of (avg_brightness, lighting_status) where avg_brightness
        is the mean grayscale intensity and lighting_status is one of:
        "Dark", "Slightly Dark", "Well Lit", or "Completely Lit".
    """
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    avg_brightness = float(np.mean(gray))

    if avg_brightness < 50:
        lighting_status = "Dark"
    elif avg_brightness < 100:
        lighting_status = "Slightly Dark"
    elif avg_brightness < 180:
        lighting_status = "Well Lit"
    else:
        lighting_status = "Completely Lit"

    return avg_brightness, lighting_status
