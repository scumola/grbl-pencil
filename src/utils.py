"""
Utility functions used across modules
"""
import logging
from typing import Dict
from src.types import ScriptType


def detect_script(text: str) -> ScriptType:
    """
    Detect primary script in text via Unicode code point ranges

    Args:
        text: Text to analyze

    Returns:
        ScriptType with highest character count
    """
    script_counts = {
        ScriptType.LATIN: 0,
        ScriptType.CYRILLIC: 0,
        ScriptType.GREEK: 0,
        ScriptType.CJK: 0,
        ScriptType.ARABIC: 0,
        ScriptType.HEBREW: 0
    }

    for char in text:
        if char.isspace():
            continue

        code = ord(char)

        # Latin (Basic + Extended)
        if (0x0041 <= code <= 0x007A) or (0x00C0 <= code <= 0x00FF):
            script_counts[ScriptType.LATIN] += 1

        # Cyrillic
        elif 0x0400 <= code <= 0x04FF:
            script_counts[ScriptType.CYRILLIC] += 1

        # Greek
        elif 0x0370 <= code <= 0x03FF:
            script_counts[ScriptType.GREEK] += 1

        # CJK (Chinese, Japanese, Korean)
        elif (0x4E00 <= code <= 0x9FFF or    # CJK Unified Ideographs
              0x3040 <= code <= 0x309F or    # Hiragana
              0x30A0 <= code <= 0x30FF or    # Katakana
              0xAC00 <= code <= 0xD7AF):     # Hangul
            script_counts[ScriptType.CJK] += 1

        # Arabic
        elif 0x0600 <= code <= 0x06FF:
            script_counts[ScriptType.ARABIC] += 1

        # Hebrew
        elif 0x0590 <= code <= 0x05FF:
            script_counts[ScriptType.HEBREW] += 1

    # Return script with most characters
    max_script = max(script_counts, key=script_counts.get)
    if script_counts[max_script] == 0:
        return ScriptType.UNKNOWN
    return max_script


def calculate_s_value(power_percent: float, max_power: int) -> int:
    """
    Convert power percentage to GRBL S-value

    Args:
        power_percent: Power as percentage (0-100)
        max_power: Maximum spindle/laser power from GRBL $30

    Returns:
        S-value for GRBL commands
    """
    return int((power_percent / 100.0) * max_power)


def setup_logging(log_file: str = 'pencil_engraver.log', level: int = logging.INFO):
    """
    Configure logging for the application

    Args:
        log_file: Path to log file
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    """
    logging.basicConfig(
        level=level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler()
        ]
    )


def format_position(x: float, y: float, z: float = 0.0) -> str:
    """
    Format position for display

    Args:
        x, y, z: Coordinates in mm

    Returns:
        Formatted string like "X=50.000 Y=100.000"
    """
    if z != 0.0:
        return f"X={x:.3f} Y={y:.3f} Z={z:.3f}"
    return f"X={x:.3f} Y={y:.3f}"


def calculate_distance(x1: float, y1: float, x2: float, y2: float) -> float:
    """
    Calculate Euclidean distance between two points

    Args:
        x1, y1: First point
        x2, y2: Second point

    Returns:
        Distance in same units as input
    """
    return ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
