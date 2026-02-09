"""
Hershey Font Renderer - Stroke-based vector font rendering
"""
import logging
import os
from typing import List, Dict, Tuple, Optional
from src.types import Path, Point, BoundingBox

logger = logging.getLogger(__name__)


class HersheyFont:
    """
    Represents a loaded Hershey font with character lookup
    """

    def __init__(self):
        self.glyphs: Dict[str, List[List[Tuple[float, float]]]] = {}
        self.widths: Dict[str, float] = {}
        self.left_bounds: Dict[str, float] = {}  # Left bearing for each character
        self.font_height: float = 21.0  # Default Hershey coordinate system height

    def add_glyph(self, char: str, strokes: List[List[Tuple[float, float]]],
                  width: float, left_bound: float = 0):
        """
        Add a glyph to the font

        Args:
            char: Character this glyph represents
            strokes: List of strokes (each stroke is a list of (x, y) coordinates)
            width: Character advance width
            left_bound: Left bearing/offset for the character
        """
        self.glyphs[char] = strokes
        self.widths[char] = width
        self.left_bounds[char] = left_bound

    def has_char(self, char: str) -> bool:
        """Check if font has this character"""
        return char in self.glyphs


class HersheyRenderer:
    """
    Renders text using Hershey stroke fonts
    """

    def __init__(self, font_path: Optional[str] = None):
        """
        Initialize Hershey renderer

        Args:
            font_path: Path to Hershey font file (.jhf or similar)
        """
        self.font: Optional[HersheyFont] = None
        self.font_path = font_path

        if font_path:
            self.load_font(font_path)

    def load_font(self, font_path: str) -> None:
        """
        Load Hershey font file (.jhf format)

        Args:
            font_path: Path to font file

        Raises:
            FileNotFoundError: If font file not found
            ValueError: If font file is invalid
        """
        if not os.path.exists(font_path):
            raise FileNotFoundError(f"Hershey font not found: {font_path}")

        logger.info(f"Loading Hershey font: {font_path}")

        self.font = HersheyFont()

        try:
            glyphs_loaded = 0
            with open(font_path, 'r', encoding='utf-8') as f:
                for line_num, line in enumerate(f, 1):
                    line = line.rstrip('\n\r')
                    if not line or len(line) < 8:
                        continue

                    # Parse .jhf format (this specific variant)
                    # Format: "12345  [num][bounds:2][stroke data...]"
                    # Example: "12345  9MWRFRT RRYQZR[SZRY"
                    try:
                        # Skip first 5 chars (placeholder "12345")
                        if len(line) < 7:
                            continue

                        remainder = line[5:].lstrip()  # Remove leading spaces
                        if len(remainder) < 3:
                            continue

                        # Find where the number ends (first non-digit)
                        num_end = 0
                        for i, c in enumerate(remainder):
                            if not c.isdigit():
                                num_end = i
                                break

                        if num_end == 0:
                            continue

                        # vertex_count = int(remainder[:num_end])  # Not actually needed

                        # Next 2 chars are bounds
                        if len(remainder) < num_end + 2:
                            continue

                        left_bound = ord(remainder[num_end]) - ord('R')
                        right_bound = ord(remainder[num_end + 1]) - ord('R')

                        # Rest is stroke data
                        stroke_data = remainder[num_end + 2:]

                        # Parse strokes
                        strokes = self._parse_hershey_strokes(stroke_data)

                        # Map line number to ASCII character
                        # Line 1 = space (32), line 2 = ! (33), etc.
                        char_code = 31 + line_num

                        # Only load printable ASCII
                        if 32 <= char_code <= 126:
                            char = chr(char_code)
                            width = float(right_bound - left_bound)
                            # Allow empty strokes (e.g., space character)
                            self.font.add_glyph(char, strokes, width, float(left_bound))
                            glyphs_loaded += 1
                            logger.debug(f"Loaded line {line_num} -> '{char}' (ASCII {char_code})")

                    except (ValueError, IndexError) as e:
                        logger.debug(f"Line {line_num}: Skipping invalid line: {e}")
                        continue

            logger.info(f"Loaded {glyphs_loaded} glyphs from Hershey font")

        except Exception as e:
            logger.error(f"Error loading Hershey font: {e}")
            # Fall back to simple font
            logger.warning("Falling back to built-in simple font")
            self._load_simple_font()

    def _parse_hershey_strokes(self, stroke_data: str) -> List[List[Tuple[float, float]]]:
        """
        Parse Hershey stroke coordinate data

        Stroke data is encoded as pairs of characters:
        - Each pair represents an (x, y) coordinate
        - ' R' (space + R) indicates pen-up (start new stroke)
        - Coordinates are offset from 'R' (so 'R' = 0)

        Args:
            stroke_data: Raw stroke data string

        Returns:
            List of strokes (each stroke is a list of (x, y) tuples)
        """
        strokes = []
        current_stroke = []

        i = 0
        while i < len(stroke_data) - 1:
            x_char = stroke_data[i]
            y_char = stroke_data[i + 1]

            # Check for pen-up (space before coordinate)
            if x_char == ' ' and y_char == 'R':
                # Pen up - start new stroke
                if current_stroke:
                    strokes.append(current_stroke)
                    current_stroke = []
                i += 2
                continue

            # Decode coordinate
            # Coordinates are relative to 'R' (ASCII 82)
            x = ord(x_char) - ord('R')
            y = ord(y_char) - ord('R')

            current_stroke.append((float(x), float(y)))
            i += 2

        # Add final stroke
        if current_stroke:
            strokes.append(current_stroke)

        return strokes

    def _load_simple_font(self) -> None:
        """
        Load a simple built-in Hershey-style font

        This is a minimal implementation for testing.
        In production, this would parse actual .jhf files.
        """
        # Simple uppercase letters (simplified Hershey coordinates)
        # Format: character -> (strokes, width)

        # A
        self.font.add_glyph('A', [
            [(-8, -9), (0, 9), (8, -9)],  # Outer lines
            [(-5, -2), (5, -2)]            # Crossbar
        ], 16)

        # B
        self.font.add_glyph('B', [
            [(-8, -9), (-8, 9)],                    # Vertical
            [(-8, 9), (3, 9), (6, 6), (6, 1)],      # Top curve
            [(6, 1), (3, -2), (-8, -2)],            # Middle
            [(-8, -2), (4, -2), (7, -5), (7, -7)],  # Bottom curve
            [(7, -7), (4, -9), (-8, -9)]            # Bottom
        ], 15)

        # Add more characters as needed
        # For a complete implementation, parse actual .jhf format

        # Numbers
        for i in range(10):
            char = str(i)
            self.font.add_glyph(char, self._create_simple_digit(i), 12)

        # Space
        self.font.add_glyph(' ', [], 8)

        # Fill in remaining uppercase letters with simplified strokes
        letters = 'CDEFGHIJKLMNOPQRSTUVWXYZ'
        for letter in letters:
            self.font.add_glyph(letter, self._create_simple_letter(letter), 14)

        # Lowercase (simplified)
        for letter in 'abcdefghijklmnopqrstuvwxyz':
            self.font.add_glyph(letter, self._create_simple_letter(letter.upper()), 12)

    def _create_simple_digit(self, digit: int) -> List[List[Tuple[float, float]]]:
        """Create simplified stroke representation of a digit"""
        # Very simplified - just placeholder shapes
        if digit == 0:
            return [[(-5, -9), (-5, 9), (5, 9), (5, -9), (-5, -9)]]
        elif digit == 1:
            return [[(0, -9), (0, 9)]]
        else:
            # Generic rectangular shape for other digits
            return [[(-4, -9), (-4, 9), (4, 9), (4, -9), (-4, -9)]]

    def _create_simple_letter(self, letter: str) -> List[List[Tuple[float, float]]]:
        """Create simplified stroke representation of a letter"""
        # Very simplified - just vertical and horizontal strokes
        # This is a placeholder - real implementation would have proper letter shapes
        return [[(-6, -9), (-6, 9)], [(-6, 9), (6, 9)]]

    def render_text(self, text: str, font_size: float = 3.0,
                   char_spacing: float = 0.0) -> List[Path]:
        """
        Render text to vector paths

        Args:
            text: Text to render
            font_size: Font size in millimeters
            char_spacing: Additional spacing between characters (mm)

        Returns:
            List of Path objects representing the text

        Raises:
            ValueError: If font not loaded or character not found
        """
        if not self.font:
            raise ValueError("No font loaded")

        logger.debug(f"Rendering Hershey text: '{text}' at {font_size}mm")

        paths = []
        x_position = 0.0

        # Calculate scale factor
        # Hershey fonts typically use ~21 units for full height
        scale = font_size / self.font.font_height

        for char in text:
            if not self.font.has_char(char):
                logger.warning(f"Character '{char}' not found in font, skipping")
                continue

            # Get character strokes and metrics
            strokes = self.font.glyphs[char]
            char_width = self.font.widths[char]
            left_bound = self.font.left_bounds.get(char, 0)

            # Convert each stroke to a path
            for stroke in strokes:
                if len(stroke) < 2:
                    continue

                # Scale and translate points
                points = []
                for x, y in stroke:
                    # Apply left bound offset and scale
                    # Negate Y to flip vertically (Hershey uses Y-up, we use Y-down)
                    scaled_x = (x - left_bound) * scale + x_position
                    scaled_y = -y * scale
                    points.append(Point(scaled_x, scaled_y))

                # Add as path (pen_up=False means draw, not rapid)
                paths.append(Path(points=points, closed=False, pen_up=False))

            # Advance x position
            x_position += char_width * scale + char_spacing

        logger.debug(f"Generated {len(paths)} paths from {len(text)} characters")
        return paths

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
