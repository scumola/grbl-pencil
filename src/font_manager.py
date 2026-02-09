"""
Font Manager - Font loading and selection based on script detection
"""
import logging
from typing import Optional
from src.types import Config, ScriptType, FontType
from src.utils import detect_script
from src.hershey_renderer import HersheyRenderer
from src.ttf_renderer import TTFRenderer

logger = logging.getLogger(__name__)


class FontManager:
    """
    Manages font loading and selection
    """

    def __init__(self, config: Config):
        """
        Initialize font manager

        Args:
            config: Configuration object
        """
        self.config = config
        self.hershey_renderer: Optional[HersheyRenderer] = None
        self.ttf_renderer: Optional[TTFRenderer] = None

        # Cache for multi-script TTF fonts
        self.ttf_renderers = {}

    def get_renderer_for_text(self, text: str):
        """
        Get appropriate renderer for text based on script and configuration

        Args:
            text: Text to be rendered

        Returns:
            HersheyRenderer or TTFRenderer instance

        Raises:
            ValueError: If no suitable font configured
        """
        font_type = self._determine_font_type(text)

        if font_type == FontType.HERSHEY:
            return self._get_hershey_renderer()
        else:  # TTF
            return self._get_ttf_renderer(text)

    def _determine_font_type(self, text: str) -> FontType:
        """
        Determine which font type to use for text

        Args:
            text: Text to analyze

        Returns:
            FontType (HERSHEY or TTF)
        """
        config_type = self.config.font_type.lower()

        # Explicit selection
        if config_type == 'hershey':
            return FontType.HERSHEY
        elif config_type == 'ttf':
            return FontType.TTF

        # Auto selection based on script
        script = detect_script(text)
        logger.debug(f"Detected script: {script.value}")

        # Use Hershey for Latin/Cyrillic/Greek (faster, cleaner)
        if script in [ScriptType.LATIN, ScriptType.CYRILLIC, ScriptType.GREEK]:
            if self.config.hershey_font:
                logger.info(f"Using Hershey font for {script.value} script")
                return FontType.HERSHEY
            else:
                logger.warning(f"Hershey font not configured, falling back to TTF")
                return FontType.TTF

        # Use TTF for CJK, Arabic, Hebrew (required)
        else:
            logger.info(f"Using TTF font for {script.value} script")
            return FontType.TTF

    def _get_hershey_renderer(self) -> HersheyRenderer:
        """
        Get or create Hershey renderer

        Returns:
            HersheyRenderer instance

        Raises:
            ValueError: If Hershey font not configured
        """
        if not self.config.hershey_font:
            raise ValueError(
                "Hershey font not configured\n"
                "  Add 'hershey_font' to config.yaml or use TTF fonts"
            )

        if not self.hershey_renderer:
            logger.info(f"Loading Hershey font: {self.config.hershey_font}")
            self.hershey_renderer = HersheyRenderer(self.config.hershey_font)

        return self.hershey_renderer

    def _get_ttf_renderer(self, text: str) -> TTFRenderer:
        """
        Get or create TTF renderer for text

        Supports multi-script font selection

        Args:
            text: Text to be rendered

        Returns:
            TTFRenderer instance

        Raises:
            ValueError: If no suitable TTF font configured
        """
        # If font auto-select enabled and script-specific fonts configured
        if self.config.font_auto_select:
            script = detect_script(text)
            font_path = self._get_font_for_script(script)
        else:
            font_path = self.config.ttf_font

        if not font_path:
            raise ValueError(
                f"No TTF font configured for this text\n"
                f"  Detected script: {detect_script(text).value}\n"
                f"  Add 'ttf_font' to config.yaml or configure script-specific fonts"
            )

        # Cache renderers by font path
        if font_path not in self.ttf_renderers:
            logger.info(f"Loading TTF font: {font_path}")
            self.ttf_renderers[font_path] = TTFRenderer(font_path)

        return self.ttf_renderers[font_path]

    def _get_font_for_script(self, script: ScriptType) -> Optional[str]:
        """
        Get font path for specific script

        Args:
            script: Detected script type

        Returns:
            Font path or None
        """
        if script == ScriptType.LATIN:
            return self.config.font_latin or self.config.ttf_font
        elif script == ScriptType.CYRILLIC:
            return self.config.font_cyrillic or self.config.font_latin or self.config.ttf_font
        elif script == ScriptType.CJK:
            return self.config.font_cjk or self.config.ttf_font
        elif script == ScriptType.ARABIC:
            return self.config.font_arabic or self.config.ttf_font
        elif script == ScriptType.HEBREW:
            return self.config.font_hebrew or self.config.ttf_font
        elif script == ScriptType.GREEK:
            return self.config.font_latin or self.config.ttf_font
        else:
            return self.config.font_default or self.config.ttf_font
