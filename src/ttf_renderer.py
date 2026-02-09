"""
TTF/OTF Font Renderer - Outline-based vector font rendering
"""
import logging
import os
from typing import List, Optional
from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import RecordingPen
from src.types import Path, Point, BoundingBox

logger = logging.getLogger(__name__)


class TTFRenderer:
    """
    Renders text using TTF/OTF outline fonts
    """

    def __init__(self, font_path: Optional[str] = None):
        """
        Initialize TTF renderer

        Args:
            font_path: Path to TTF/OTF font file
        """
        self.font: Optional[TTFont] = None
        self.font_path = font_path
        self.glyph_set = None
        self.units_per_em = 1000

        if font_path:
            self.load_font(font_path)

    def load_font(self, font_path: str) -> None:
        """
        Load TTF/OTF font file

        Args:
            font_path: Path to font file

        Raises:
            FileNotFoundError: If font file not found
            ValueError: If font file is invalid
        """
        if not os.path.exists(font_path):
            raise FileNotFoundError(f"TTF font not found: {font_path}")

        try:
            logger.info(f"Loading TTF font: {font_path}")
            self.font = TTFont(font_path)
            self.glyph_set = self.font.getGlyphSet()
            self.units_per_em = self.font['head'].unitsPerEm
            logger.info(f"Loaded TTF font with {len(self.glyph_set)} glyphs, "
                       f"{self.units_per_em} units per em")

        except Exception as e:
            raise ValueError(f"Invalid TTF font file: {e}")

    def render_text(self, text: str, font_size: float = 3.0,
                   char_spacing: float = 0.0) -> List[Path]:
        """
        Render text to vector paths (outlines)

        Args:
            text: Text to render
            font_size: Font size in millimeters
            char_spacing: Additional spacing between characters (mm)

        Returns:
            List of Path objects representing character outlines

        Raises:
            ValueError: If font not loaded
        """
        if not self.font or not self.glyph_set:
            raise ValueError("No font loaded")

        logger.debug(f"Rendering TTF text: '{text}' at {font_size}mm")

        paths = []
        x_position = 0.0

        # Calculate scale factor (font units to mm)
        scale = font_size / self.units_per_em

        cmap = self.font.getBestCmap()
        if not cmap:
            logger.error("Font has no character map")
            return paths

        for char in text:
            # Get glyph name for character
            char_code = ord(char)
            glyph_name = cmap.get(char_code)

            if not glyph_name:
                logger.warning(f"Character '{char}' (U+{char_code:04X}) not found in font")
                continue

            # Get glyph
            try:
                glyph = self.glyph_set[glyph_name]
            except KeyError:
                logger.warning(f"Glyph '{glyph_name}' not found in font")
                continue

            # Extract outline using recording pen
            pen = RecordingPen()
            glyph.draw(pen)

            # Convert recording to paths
            char_paths = self._pen_to_paths(pen, scale, x_position)
            paths.extend(char_paths)

            # Advance x position
            advance_width = glyph.width * scale
            x_position += advance_width + char_spacing

        logger.debug(f"Generated {len(paths)} paths from {len(text)} characters")
        return paths

    def _pen_to_paths(self, pen: RecordingPen, scale: float,
                     x_offset: float) -> List[Path]:
        """
        Convert RecordingPen data to Path objects

        Args:
            pen: RecordingPen with recorded glyph outline
            scale: Scale factor from font units to mm
            x_offset: X offset for character position

        Returns:
            List of Path objects
        """
        paths = []
        current_points = []

        for operation, args in pen.value:
            if operation == 'moveTo':
                # Start new contour
                if current_points:
                    paths.append(Path(points=current_points, closed=True, pen_up=False))
                    current_points = []

                x, y = args[0]
                current_points.append(Point(x * scale + x_offset, y * scale))

            elif operation == 'lineTo':
                # Add line point
                x, y = args[0]
                current_points.append(Point(x * scale + x_offset, y * scale))

            elif operation == 'qCurveTo':
                # Quadratic Bezier curve
                # Linearize curve (simple approximation - could be improved)
                points = self._linearize_quadratic(current_points[-1] if current_points else Point(0, 0),
                                                   args, scale, x_offset)
                current_points.extend(points)

            elif operation == 'curveTo':
                # Cubic Bezier curve
                # Linearize curve
                points = self._linearize_cubic(current_points[-1] if current_points else Point(0, 0),
                                               args, scale, x_offset)
                current_points.extend(points)

            elif operation == 'closePath':
                # Close current contour
                if current_points:
                    paths.append(Path(points=current_points, closed=True, pen_up=False))
                    current_points = []

        # Add final contour if any
        if current_points:
            paths.append(Path(points=current_points, closed=True, pen_up=False))

        return paths

    def _linearize_quadratic(self, start: Point, control_points,
                            scale: float, x_offset: float,
                            segments: int = 10) -> List[Point]:
        """
        Linearize quadratic Bezier curve to line segments

        Args:
            start: Starting point
            control_points: Tuple of control points
            scale: Scale factor
            x_offset: X offset
            segments: Number of line segments to generate

        Returns:
            List of points approximating the curve
        """
        points = []

        # Handle multiple control points (TrueType can chain quadratics)
        if len(control_points) == 1:
            # Single control point - standard quadratic
            cp = control_points[0]
            cx, cy = cp[0] * scale + x_offset, cp[1] * scale

            for i in range(1, segments + 1):
                t = i / segments
                # Quadratic Bezier formula: (1-t)²P0 + 2(1-t)tP1 + t²P2
                x = (1-t)**2 * start.x + 2*(1-t)*t * cx + t**2 * cx
                y = (1-t)**2 * start.y + 2*(1-t)*t * cy + t**2 * cy
                points.append(Point(x, y))

        else:
            # Multiple control points - approximate with last point
            ep = control_points[-1]
            ex, ey = ep[0] * scale + x_offset, ep[1] * scale
            points.append(Point(ex, ey))

        return points

    def _linearize_cubic(self, start: Point, control_points,
                        scale: float, x_offset: float,
                        segments: int = 10) -> List[Point]:
        """
        Linearize cubic Bezier curve to line segments

        Args:
            start: Starting point
            control_points: Tuple of (cp1, cp2, end) control points
            scale: Scale factor
            x_offset: X offset
            segments: Number of line segments to generate

        Returns:
            List of points approximating the curve
        """
        points = []

        if len(control_points) < 3:
            return points

        cp1, cp2, end = control_points[0], control_points[1], control_points[2]
        cx1, cy1 = cp1[0] * scale + x_offset, cp1[1] * scale
        cx2, cy2 = cp2[0] * scale + x_offset, cp2[1] * scale
        ex, ey = end[0] * scale + x_offset, end[1] * scale

        for i in range(1, segments + 1):
            t = i / segments
            # Cubic Bezier formula: (1-t)³P0 + 3(1-t)²tP1 + 3(1-t)t²P2 + t³P3
            x = ((1-t)**3 * start.x +
                 3*(1-t)**2*t * cx1 +
                 3*(1-t)*t**2 * cx2 +
                 t**3 * ex)
            y = ((1-t)**3 * start.y +
                 3*(1-t)**2*t * cy1 +
                 3*(1-t)*t**2 * cy2 +
                 t**3 * ey)
            points.append(Point(x, y))

        return points

    def get_text_bounds(self, text: str, font_size: float = 3.0,
                       char_spacing: float = 0.0) -> BoundingBox:
        """
        Calculate bounding box for text

        Args:
            text: Text to measure
            font_size: Font size in millimeters
            char_spacing: Additional spacing between characters (mm)

        Returns:
            BoundingBox for the text
        """
        if not self.font:
            return BoundingBox(0, 0, 0, 0)

        paths = self.render_text(text, font_size, char_spacing)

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
