"""
Bounds Checker - Safety validation for positions and paths
"""
import logging
from typing import List, Tuple, Optional
from src.types import Path, Point, BoundingBox, Config

logger = logging.getLogger(__name__)


class BoundsError(Exception):
    """Bounds checking errors"""
    pass


class BoundsChecker:
    """
    Validates positions and paths against configured software limits
    """

    def __init__(self, config: Config):
        """
        Initialize bounds checker

        Args:
            config: Configuration object with machine limits
        """
        self.config = config
        self.min_x = config.min_x
        self.max_x = config.max_x
        self.min_y = config.min_y
        self.max_y = config.max_y
        self.margin = config.boundary_margin

        # Safe bounds (with margin)
        self.safe_min_x = self.min_x + self.margin
        self.safe_max_x = self.max_x - self.margin
        self.safe_min_y = self.min_y + self.margin
        self.safe_max_y = self.max_y - self.margin

        logger.info(f"Bounds checker initialized: "
                   f"X=[{self.min_x}, {self.max_x}] "
                   f"Y=[{self.min_y}, {self.max_y}]")

    def check_point(self, x: float, y: float, use_margin: bool = True) -> bool:
        """
        Check if point is within bounds

        Args:
            x, y: Coordinates to check
            use_margin: Apply safety margin

        Returns:
            True if within bounds
        """
        if use_margin:
            return (self.safe_min_x <= x <= self.safe_max_x and
                   self.safe_min_y <= y <= self.safe_max_y)
        else:
            return (self.min_x <= x <= self.max_x and
                   self.min_y <= y <= self.max_y)

    def check_path(self, path: Path, use_margin: bool = True) -> Tuple[bool, List[str]]:
        """
        Check if all points in path are within bounds

        Args:
            path: Path to check
            use_margin: Apply safety margin

        Returns:
            (all_ok, list of error messages)
        """
        errors = []

        for i, point in enumerate(path.points):
            if not self.check_point(point.x, point.y, use_margin):
                errors.append(
                    f"Point {i} at ({point.x:.3f}, {point.y:.3f}) "
                    f"is out of bounds"
                )

        return (len(errors) == 0, errors)

    def check_paths(self, paths: List[Path],
                   use_margin: bool = True) -> Tuple[bool, List[str]]:
        """
        Check if all paths are within bounds

        Args:
            paths: List of paths to check
            use_margin: Apply safety margin

        Returns:
            (all_ok, list of error messages)
        """
        all_errors = []

        for path_idx, path in enumerate(paths):
            ok, errors = self.check_path(path, use_margin)
            if not ok:
                for error in errors:
                    all_errors.append(f"Path {path_idx}: {error}")

        return (len(all_errors) == 0, all_errors)

    def get_path_bounds(self, paths: List[Path]) -> BoundingBox:
        """
        Calculate bounding box for list of paths

        Args:
            paths: List of paths

        Returns:
            BoundingBox covering all paths
        """
        if not paths:
            return BoundingBox(0, 0, 0, 0)

        # Find extremes
        min_x = float('inf')
        max_x = float('-inf')
        min_y = float('inf')
        max_y = float('-inf')

        for path in paths:
            for point in path.points:
                min_x = min(min_x, point.x)
                max_x = max(max_x, point.x)
                min_y = min(min_y, point.y)
                max_y = max(max_y, point.y)

        return BoundingBox(min_x, max_x, min_y, max_y)

    def validate_job(self, paths: List[Path],
                    num_pencils: int = 1) -> Tuple[bool, Optional[str]]:
        """
        Pre-flight validation for entire job

        Args:
            paths: List of all paths for the job
            num_pencils: Number of pencils being engraved

        Returns:
            (passed, error_message or None)
        """
        logger.info(f"Validating job with {len(paths)} paths, {num_pencils} pencils")

        # Check all paths
        all_ok, errors = self.check_paths(paths, use_margin=True)

        if not all_ok:
            # Calculate work area
            bounds = self.get_path_bounds(paths)

            error_msg = (
                "ERROR: Job exceeds work area limits\n\n"
                f"Required work area:\n"
                f"  Width:  {bounds.width:.1f}mm\n"
                f"  Height: {bounds.height:.1f}mm\n"
                f"  Position: ({bounds.min_x:.1f}, {bounds.min_y:.1f}) "
                f"to ({bounds.max_x:.1f}, {bounds.max_y:.1f})\n\n"
                f"Configured limits:\n"
                f"  X: {self.min_x:.1f} to {self.max_x:.1f} "
                f"(total: {self.max_x - self.min_x:.1f}mm)\n"
                f"  Y: {self.min_y:.1f} to {self.max_y:.1f} "
                f"(total: {self.max_y - self.min_y:.1f}mm)\n\n"
            )

            # Identify specific problems
            problems = []
            if bounds.max_x > self.safe_max_x:
                exceed = bounds.max_x - self.safe_max_x
                problems.append(f"X exceeds maximum by {exceed:.1f}mm")
            if bounds.min_x < self.safe_min_x:
                exceed = self.safe_min_x - bounds.min_x
                problems.append(f"X below minimum by {exceed:.1f}mm")
            if bounds.max_y > self.safe_max_y:
                exceed = bounds.max_y - self.safe_max_y
                problems.append(f"Y exceeds maximum by {exceed:.1f}mm")
            if bounds.min_y < self.safe_min_y:
                exceed = self.safe_min_y - bounds.min_y
                problems.append(f"Y below minimum by {exceed:.1f}mm")

            if problems:
                error_msg += "PROBLEMS:\n"
                for problem in problems:
                    error_msg += f"  - {problem}\n"
                error_msg += "\n"

            # Suggest solutions
            error_msg += "Solutions:\n"
            if bounds.max_x > self.safe_max_x or bounds.min_x < self.safe_min_x:
                error_msg += f"  - Reduce number of pencils ({num_pencils} → {num_pencils - 1})\n"
                error_msg += f"  - Reduce pencil spacing ({self.config.pencil_spacing:.2f}mm → less)\n"
                error_msg += f"  - Reduce font size ({self.config.font_size:.1f}mm → less)\n"
                error_msg += "  - Adjust jig_origin_x position\n"
            if bounds.max_y > self.safe_max_y or bounds.min_y < self.safe_min_y:
                error_msg += "  - Adjust jig_origin_y position\n"
                error_msg += f"  - Reduce text_offset_y ({self.config.text_offset_y:.1f}mm)\n"
            error_msg += "  - Increase software limits (if safe for your frame)\n"

            logger.error(f"Bounds check failed: {len(errors)} violations")
            return (False, error_msg)

        logger.info("Bounds check passed")
        return (True, None)

    def get_job_summary(self, paths: List[Path],
                       num_pencils: int,
                       estimated_time: Optional[float] = None) -> str:
        """
        Generate job summary for display

        Args:
            paths: List of all paths
            num_pencils: Number of pencils
            estimated_time: Estimated time in seconds (optional)

        Returns:
            Formatted summary string
        """
        bounds = self.get_path_bounds(paths)

        # Calculate total distance
        total_distance = 0.0
        for path in paths:
            for i in range(len(path.points) - 1):
                p1 = path.points[i]
                p2 = path.points[i + 1]
                dist = ((p2.x - p1.x)**2 + (p2.y - p1.y)**2)**0.5
                total_distance += dist

        summary = (
            "Job Summary:\n"
            f"  Pencils: {num_pencils}\n"
            f"  Paths: {len(paths)}\n"
            f"  Work area: {bounds.width:.1f}mm × {bounds.height:.1f}mm\n"
            f"  Position: ({bounds.min_x:.1f}, {bounds.min_y:.1f}) "
            f"to ({bounds.max_x:.1f}, {bounds.max_y:.1f})\n"
            f"  Total distance: {total_distance:.0f}mm\n"
        )

        if estimated_time:
            minutes = int(estimated_time // 60)
            seconds = int(estimated_time % 60)
            summary += f"  Estimated time: {minutes} min {seconds} sec\n"

        # Bounds check status
        all_ok, _ = self.check_paths(paths, use_margin=True)
        if all_ok:
            summary += "\nBounds check: PASS ✓"
        else:
            summary += "\nBounds check: FAIL ✗"

        return summary
