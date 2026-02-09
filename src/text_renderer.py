"""
Text Renderer - Main interface for text-to-path conversion
"""
import logging
from typing import List
from src.types import Path, Point, BoundingBox, Config
from src.font_manager import FontManager

logger = logging.getLogger(__name__)


class TextRenderer:
    """
    Main rendering interface - delegates to appropriate font renderer
    """

    def __init__(self, config: Config):
        """
        Initialize text renderer

        Args:
            config: Configuration object
        """
        self.config = config
        self.font_manager = FontManager(config)

    def render_text(self, text: str, offset_x: float = 0.0,
                   offset_y: float = 0.0) -> List[Path]:
        """
        Render text to vector paths with positioning

        Args:
            text: Text to render
            offset_x: X offset for text position (mm)
            offset_y: Y offset for text position (mm)

        Returns:
            List of Path objects representing the text
        """
        logger.debug(f"Rendering text: '{text}' at offset ({offset_x:.3f}, {offset_y:.3f})")

        # Get appropriate renderer for this text
        renderer = self.font_manager.get_renderer_for_text(text)

        # Render text at origin
        paths = renderer.render_text(
            text,
            font_size=self.config.font_size,
            char_spacing=self.config.char_spacing
        )

        # Apply offset to all paths
        if offset_x != 0.0 or offset_y != 0.0:
            paths = self._translate_paths(paths, offset_x, offset_y)

        logger.info(f"Rendered '{text}' with {len(paths)} paths")
        return paths

    def render_pencil_texts(self, texts: List[str],
                           jig_origin: Point) -> List[List[Path]]:
        """
        Render text for multiple pencils in parallel layout

        Args:
            texts: List of text strings (one per pencil)
            jig_origin: Jig origin point

        Returns:
            List of path lists (one list per pencil)
        """
        logger.info(f"Rendering {len(texts)} pencils")

        all_pencil_paths = []

        for i, text in enumerate(texts):
            if not text.strip():
                logger.warning(f"Pencil {i}: empty text, skipping")
                all_pencil_paths.append([])
                continue

            # Calculate position for this pencil
            pencil_y = jig_origin.y + self.config.offset_y + (i * self.config.pencil_spacing)
            text_x = jig_origin.x + self.config.offset_x + self.config.text_offset_x
            text_y = pencil_y + self.config.text_offset_y

            # Render text for this pencil
            paths = self.render_text(text, offset_x=text_x, offset_y=text_y)
            all_pencil_paths.append(paths)

            logger.debug(f"Pencil {i}: rendered at ({text_x:.3f}, {text_y:.3f}) "
                        f"with {len(paths)} paths")

        return all_pencil_paths

    def get_text_bounds(self, text: str, offset_x: float = 0.0,
                       offset_y: float = 0.0) -> BoundingBox:
        """
        Calculate bounding box for text

        Args:
            text: Text to measure
            offset_x: X offset for text position (mm)
            offset_y: Y offset for text position (mm)

        Returns:
            BoundingBox for the text
        """
        renderer = self.font_manager.get_renderer_for_text(text)
        bounds = renderer.get_text_bounds(
            text,
            font_size=self.config.font_size,
            char_spacing=self.config.char_spacing
        )

        # Apply offset
        return BoundingBox(
            bounds.min_x + offset_x,
            bounds.max_x + offset_x,
            bounds.min_y + offset_y,
            bounds.max_y + offset_y
        )

    def _translate_paths(self, paths: List[Path],
                        offset_x: float, offset_y: float) -> List[Path]:
        """
        Translate all paths by offset

        Args:
            paths: List of paths to translate
            offset_x: X offset (mm)
            offset_y: Y offset (mm)

        Returns:
            New list of translated paths
        """
        translated_paths = []

        for path in paths:
            new_points = []
            for point in path.points:
                new_points.append(Point(
                    point.x + offset_x,
                    point.y + offset_y
                ))

            translated_paths.append(Path(
                points=new_points,
                closed=path.closed,
                pen_up=path.pen_up
            ))

        return translated_paths
