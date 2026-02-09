"""
Configuration Loader - Load and validate YAML configuration
"""
import yaml
import logging
import os
from typing import List
from src.types import Config

logger = logging.getLogger(__name__)


def load_config(config_file: str = "config.yaml") -> Config:
    """
    Load configuration from YAML file

    Args:
        config_file: Path to YAML configuration file

    Returns:
        Config object

    Raises:
        FileNotFoundError: If config file not found
        ValueError: If config is invalid
    """
    if not os.path.exists(config_file):
        raise FileNotFoundError(
            f"Configuration file not found: {config_file}\n"
            f"  Create config.yaml from config.example.yaml"
        )

    try:
        with open(config_file, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)

        logger.info(f"Loaded configuration from {config_file}")

        # Extract nested configuration sections
        machine = data.get('machine', {})
        laser = data.get('laser', {})
        positioning = data.get('positioning', {})
        layout = data.get('layout', {})
        pencil = data.get('pencil', {})
        safety = data.get('safety', {})

        # Build Config object
        config = Config(
            # Machine settings
            port=machine.get('port', '/dev/ttyUSB0'),
            baud=machine.get('baud', 115200),
            has_limit_switches=machine.get('has_limit_switches', False),
            has_homing=machine.get('has_homing', False),
            max_x=float(machine.get('max_x', 200.0)),
            max_y=float(machine.get('max_y', 200.0)),
            min_x=float(machine.get('min_x', -10.0)),
            min_y=float(machine.get('min_y', -10.0)),
            max_speed=float(machine.get('max_speed', 3000)),
            default_speed=float(machine.get('default_speed', 1000)),
            positioning_speed=float(machine.get('positioning_speed', 2000)),

            # Laser settings
            engraving_power=int(laser.get('engraving_power', 50)),
            preview_power=int(laser.get('preview_power', 5)),
            laser_mode=laser.get('laser_mode', True),
            max_power=int(laser.get('max_power', 1000)),

            # Positioning settings
            jig_origin_x=float(positioning.get('jig_origin_x', 50.0)),
            jig_origin_y=float(positioning.get('jig_origin_y', 100.0)),
            offset_x=float(positioning.get('offset_x', 0.0)),
            offset_y=float(positioning.get('offset_y', 0.0)),
            return_after_preview=positioning.get('return_after_preview', True),
            return_after_engrave=positioning.get('return_after_engrave', True),
            return_position=positioning.get('return_position', 'jig_origin'),
            park_x=float(positioning.get('park_x', 10.0)),
            park_y=float(positioning.get('park_y', 10.0)),
            state_file=positioning.get('state_file', '.pencil_engraver_state.json'),
            warn_on_position_mismatch=positioning.get('warn_on_position_mismatch', True),
            max_position_drift=float(positioning.get('max_position_drift', 1.0)),

            # Layout settings
            font_type=layout.get('font_type', 'hershey'),
            hershey_font=layout.get('hershey_font'),
            ttf_font=layout.get('ttf_font'),
            font_size=float(layout.get('font_size', 3.0)),
            stroke_width=float(layout.get('stroke_width', 0.2)),
            pencil_spacing=float(layout.get('pencil_spacing', 9.75)),
            text_offset_x=float(layout.get('text_offset_x', 5.5)),
            text_offset_y=float(layout.get('text_offset_y', 0.0)),
            char_spacing=float(layout.get('char_spacing', 0.0)),
            show_extents=layout.get('show_extents', True),
            show_centerline=layout.get('show_centerline', True),
            extents_padding=float(layout.get('extents_padding', 0.5)),

            # Pencil settings
            pencil_length=float(pencil.get('length', 190.0)),
            pencil_shape=pencil.get('shape', 'flat'),

            # Safety settings
            boundary_margin=float(safety.get('boundary_margin', 5.0)),
            confirm_before_engrave=safety.get('confirm_before_engrave', True),
            show_total_dimensions=safety.get('show_total_dimensions', True),
            emergency_stop_enabled=safety.get('emergency_stop_enabled', True),
            verify_grbl_settings=safety.get('verify_grbl_settings', True),
            require_position_hold=safety.get('require_position_hold', True),
            warn_on_motor_deenergize=safety.get('warn_on_motor_deenergize', True),
            detect_power_cycle=safety.get('detect_power_cycle', True),
            require_zero_after_power=safety.get('require_zero_after_power', True),

            # Optional multi-script configuration
            font_auto_select=layout.get('font_auto_select', False),
            font_latin=layout.get('font_latin'),
            font_cyrillic=layout.get('font_cyrillic'),
            font_cjk=layout.get('font_cjk'),
            font_arabic=layout.get('font_arabic'),
            font_hebrew=layout.get('font_hebrew'),
            font_default=layout.get('font_default'),

            # Second pass settings
            second_pass=laser.get('second_pass', False),
            second_pass_power=int(laser.get('second_pass_power', 50)),
            second_pass_speed=float(laser.get('second_pass_speed', 800.0))
        )

        # Validate configuration
        _validate_config(config)

        return config

    except yaml.YAMLError as e:
        raise ValueError(f"Invalid YAML in configuration file: {e}")
    except Exception as e:
        raise ValueError(f"Error loading configuration: {e}")


def _validate_config(config: Config) -> None:
    """
    Validate configuration values

    Args:
        config: Config object to validate

    Raises:
        ValueError: If configuration is invalid
    """
    errors = []

    # Validate bounds
    if config.max_x <= config.min_x:
        errors.append("max_x must be greater than min_x")
    if config.max_y <= config.min_y:
        errors.append("max_y must be greater than min_y")

    # Validate power values
    if not 0 <= config.engraving_power <= 100:
        errors.append("engraving_power must be 0-100")
    if not 0 <= config.preview_power <= 100:
        errors.append("preview_power must be 0-100")

    # Validate font configuration
    if config.font_type not in ['hershey', 'ttf', 'auto']:
        errors.append("font_type must be 'hershey', 'ttf', or 'auto'")

    if config.font_type == 'hershey' and not config.hershey_font:
        errors.append("hershey_font must be specified when font_type is 'hershey'")

    if config.font_type == 'ttf' and not config.ttf_font:
        errors.append("ttf_font must be specified when font_type is 'ttf'")

    # Validate speeds
    if config.max_speed <= 0 or config.default_speed <= 0:
        errors.append("speeds must be positive")

    if errors:
        raise ValueError("Configuration errors:\n  " + "\n  ".join(errors))

    logger.debug("Configuration validated successfully")


def load_text_file(text_file: str = "pencils.txt") -> List[str]:
    """
    Load text content from file

    Args:
        text_file: Path to text file (UTF-8 encoded, one line per pencil)

    Returns:
        List of text strings (one per pencil, empty lines skipped)

    Raises:
        FileNotFoundError: If text file not found
    """
    if not os.path.exists(text_file):
        raise FileNotFoundError(
            f"Text file not found: {text_file}\n\n"
            f"Create a text file with one line per pencil:\n"
            f"  - File must be UTF-8 encoded\n"
            f"  - One line of text per pencil\n"
            f"  - Empty lines are skipped\n\n"
            f"Example:\n"
            f"  Steve Johnson\n"
            f"  María García\n"
            f"  田中太郎\n"
        )

    try:
        with open(text_file, 'r', encoding='utf-8') as f:
            lines = [line.strip() for line in f if line.strip()]

        logger.info(f"Loaded {len(lines)} lines from {text_file}")
        return lines

    except UnicodeDecodeError:
        raise ValueError(
            f"Text file {text_file} is not UTF-8 encoded\n"
            f"  Convert to UTF-8: iconv -f ISO-8859-1 -t UTF-8 {text_file} > output.txt"
        )
