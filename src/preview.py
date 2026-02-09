"""
Preview - Generate alignment guides and preview paths
"""
import logging
from typing import List, Optional
from src.types import Path, Point, Config
from src.grbl_controller import GRBLController
from src.gcode_generator import GCodeGenerator
from src.text_renderer import TextRenderer

logger = logging.getLogger(__name__)


class Preview:
    """
    Generates and executes preview/alignment operations
    """

    def __init__(self, config: Config, grbl: GRBLController):
        """
        Initialize preview

        Args:
            config: Configuration object
            grbl: Connected GRBL controller
        """
        self.config = config
        self.grbl = grbl

    def _wait_for_idle(self, timeout: float = 10.0) -> None:
        """
        Wait for GRBL to return to Idle state

        Args:
            timeout: Maximum time to wait in seconds
        """
        import time
        from src.types import GRBLState

        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                status = self.grbl.query_status()
                if status.state == GRBLState.IDLE:
                    return
                time.sleep(0.1)
            except Exception:
                time.sleep(0.1)

        logger.warning("Timeout waiting for GRBL to become idle")

    def preview_pencils(self, texts: List[str],
                       jig_origin: Point,
                       max_power: int,
                       pencil_indices: Optional[List[int]] = None,
                       return_to_origin: Optional[bool] = None) -> None:
        """
        Preview pencil positions with low-power alignment guides

        Args:
            texts: List of text strings (one per pencil)
            jig_origin: Jig origin point
            max_power: Maximum laser power from GRBL
            pencil_indices: Optional list of specific pencils to preview (None = all)
            return_to_origin: Override config setting for returning to origin (None = use config)
        """
        logger.info(f"Previewing pencils")

        # Wait for GRBL to be idle before starting
        self._wait_for_idle()

        # Render text for pencils
        text_renderer = TextRenderer(self.config)
        all_paths = text_renderer.render_pencil_texts(texts, jig_origin)

        # Filter to specific pencils if requested
        if pencil_indices:
            preview_paths = []
            for i in pencil_indices:
                if 0 <= i < len(all_paths):
                    preview_paths.extend(all_paths[i])
        else:
            # Preview all pencils
            preview_paths = [path for paths in all_paths for path in paths]

        if not preview_paths:
            logger.warning("No paths to preview")
            print("No paths to preview")
            return

        # Generate preview G-code
        gcode_gen = GCodeGenerator(self.config, max_power)

        # Determine return position
        return_pos = None
        should_return = return_to_origin if return_to_origin is not None else self.config.return_after_preview
        if should_return:
            return_pos = self._get_return_position(jig_origin)

        gcode = gcode_gen.generate_preview_gcode(
            preview_paths,
            show_extents=self.config.show_extents,
            show_centerlines=self.config.show_centerline,
            return_position=return_pos
        )

        # Send G-code to GRBL
        logger.info(f"Sending {len(gcode)} lines of preview G-code")
        print()
        print("Running preview...")
        print(f"  Power: {self.config.preview_power}%")
        print(f"  Lines: {len(gcode)}")
        print()

        for line in gcode:
            if not line or line.startswith(';'):
                continue

            try:
                # Don't wait for ok on G4 or M5 - they execute after motion buffer empties
                wait_for_ok = not (line.startswith('G4') or line.startswith('M5'))
                self.grbl.send_command(line, wait_for_ok=wait_for_ok)
            except Exception as e:
                logger.error(f"Error sending G-code: {e}")
                print(f"\nError: {e}")
                break

        # Delay to ensure all motion and M5 are processed
        import time
        time.sleep(1.0)

        print("Preview complete")

    def preview_single_pencil(self, text: str,
                             pencil_index: int,
                             jig_origin: Point,
                             max_power: int,
                             return_to_origin: Optional[bool] = None) -> None:
        """
        Preview single pencil position

        Args:
            text: Text for pencil
            pencil_index: Pencil index (0-based)
            jig_origin: Jig origin point
            max_power: Maximum laser power
            return_to_origin: Override config setting for returning to origin (None = use config)
        """
        logger.info(f"Previewing pencil {pencil_index}")

        # Wait for GRBL to be idle before starting
        self._wait_for_idle()

        # Calculate position
        pencil_y = jig_origin.y + self.config.offset_y + (pencil_index * self.config.pencil_spacing)
        text_x = jig_origin.x + self.config.offset_x + self.config.text_offset_x
        text_y = pencil_y + self.config.text_offset_y

        # Render text
        text_renderer = TextRenderer(self.config)
        paths = text_renderer.render_text(text, offset_x=text_x, offset_y=text_y)

        if not paths:
            print("No paths to preview")
            return

        # Generate and send preview G-code
        gcode_gen = GCodeGenerator(self.config, max_power)

        return_pos = None
        should_return = return_to_origin if return_to_origin is not None else self.config.return_after_preview
        if should_return:
            return_pos = self._get_return_position(jig_origin)

        gcode = gcode_gen.generate_preview_gcode(
            paths,
            show_extents=self.config.show_extents,
            show_centerlines=self.config.show_centerline,
            return_position=return_pos
        )

        print()
        print(f"Previewing pencil {pencil_index}")
        print(f"  Text: '{text}'")
        print(f"  Position: ({text_x:.3f}, {text_y:.3f})")
        print()

        for line in gcode:
            if not line or line.startswith(';'):
                continue
            # Don't wait for ok on G4 or M5 - they execute after motion buffer empties
            wait_for_ok = not (line.startswith('G4') or line.startswith('M5'))
            self.grbl.send_command(line, wait_for_ok=wait_for_ok)

        # Delay to ensure all motion and M5 are processed
        import time
        time.sleep(1.0)

        print("Preview complete")

    def _get_return_position(self, jig_origin: Point) -> Optional[Point]:
        """
        Determine return position based on configuration

        Args:
            jig_origin: Jig origin point

        Returns:
            Return position Point or None
        """
        position_type = self.config.return_position.lower()

        if position_type == "zero":
            return Point(0, 0)
        elif position_type == "jig_origin":
            return jig_origin
        elif position_type == "custom":
            return Point(self.config.park_x, self.config.park_y)
        else:
            return None
