"""Synthetic test-frame generator for demo and testing.

Produces BGR NumPy arrays that mimic camera footage for crowd,
normal, and low-light scenarios. Each frame is designed to trigger
specific paths in the object detection and lighting pipeline.
"""

import random

import cv2
import numpy as np


class FeedSimulator:
    """Generates synthetic BGR frames for testing and demonstration."""

    # ------------------------------------------------------------------
    # Crowd scene
    # ------------------------------------------------------------------

    def generate_crowd_frame(
        self,
        width: int = 640,
        height: int = 480,
        person_count: int = 25,
    ) -> np.ndarray:
        """Create a well-lit frame with many rectangular "people".

        The background is a moderately bright grey so the lighting
        analyzer classifies it as "Well Lit".  Person rectangles are
        drawn in varied colours to give YOLOv8 distinct regions to
        detect.

        Args:
            width: Frame width in pixels.
            height: Frame height in pixels.
            person_count: Number of person-shaped rectangles to draw.

        Returns:
            BGR image as a NumPy array of shape (height, width, 3).
        """
        frame = np.full((height, width, 3), (160, 170, 175), dtype=np.uint8)

        for _ in range(person_count):
            x = random.randint(10, width - 40)
            y = random.randint(int(height * 0.3), height - 90)
            w = random.randint(25, 45)
            h = random.randint(60, 100)

            # Varied clothing colours (BGR)
            color = (
                random.randint(30, 220),
                random.randint(30, 220),
                random.randint(30, 220),
            )
            cv2.rectangle(frame, (x, y), (x + w, y + h), color, -1)

            # Head circle
            head_radius = w // 3
            head_color = (
                random.randint(140, 210),
                random.randint(120, 190),
                random.randint(90, 160),
            )
            cv2.circle(
                frame,
                (x + w // 2, y - head_radius),
                head_radius,
                head_color,
                -1,
            )

        return frame

    # ------------------------------------------------------------------
    # Normal scene
    # ------------------------------------------------------------------

    def generate_normal_frame(
        self,
        width: int = 640,
        height: int = 480,
        person_count: int = 5,
    ) -> np.ndarray:
        """Create a well-lit frame with a small number of people.

        Suitable for representing a normal, uneventful camera feed.

        Args:
            width: Frame width in pixels.
            height: Frame height in pixels.
            person_count: Number of person-shaped rectangles.

        Returns:
            BGR image as a NumPy array of shape (height, width, 3).
        """
        # Well-lit indoor background
        frame = np.full((height, width, 3), (180, 185, 190), dtype=np.uint8)

        # Draw a simple floor line
        floor_y = int(height * 0.78)
        cv2.line(frame, (0, floor_y), (width, floor_y), (140, 145, 150), 2)

        for _ in range(person_count):
            x = random.randint(50, width - 60)
            y = random.randint(floor_y - 110, floor_y - 50)
            w = random.randint(28, 42)
            h = random.randint(65, 95)

            color = (
                random.randint(40, 180),
                random.randint(40, 180),
                random.randint(40, 180),
            )
            cv2.rectangle(frame, (x, y), (x + w, y + h), color, -1)

            head_radius = w // 3
            head_color = (
                random.randint(150, 210),
                random.randint(130, 190),
                random.randint(100, 160),
            )
            cv2.circle(
                frame,
                (x + w // 2, y - head_radius),
                head_radius,
                head_color,
                -1,
            )

        return frame

    # ------------------------------------------------------------------
    # Dark / low-light scene
    # ------------------------------------------------------------------

    def generate_dark_frame(
        self,
        width: int = 640,
        height: int = 480,
        person_count: int = 8,
    ) -> np.ndarray:
        """Create a dark frame with barely visible people.

        The overall brightness is kept low so the lighting analyzer
        classifies it as "Dark" or "Slightly Dark".

        Args:
            width: Frame width in pixels.
            height: Frame height in pixels.
            person_count: Number of person-shaped rectangles.

        Returns:
            BGR image as a NumPy array of shape (height, width, 3).
        """
        # Very dark background
        frame = np.full((height, width, 3), (18, 15, 12), dtype=np.uint8)

        for _ in range(person_count):
            x = random.randint(20, width - 50)
            y = random.randint(int(height * 0.35), height - 80)
            w = random.randint(25, 40)
            h = random.randint(55, 90)

            # Muted dark colours to blend with the background
            color = (
                random.randint(20, 55),
                random.randint(20, 55),
                random.randint(25, 60),
            )
            cv2.rectangle(frame, (x, y), (x + w, y + h), color, -1)

            head_radius = w // 3
            head_color = (
                random.randint(35, 65),
                random.randint(30, 60),
                random.randint(35, 65),
            )
            cv2.circle(
                frame,
                (x + w // 2, y - head_radius),
                head_radius,
                head_color,
                -1,
            )

        return frame
