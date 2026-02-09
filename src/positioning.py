"""
Positioning - Interactive keyboard-controlled positioning and jogging
"""
import sys
import termios
import tty
import logging
from src.types import Config
from src.grbl_controller import GRBLController
from src.state_manager import StateManager
from src.utils import calculate_s_value

logger = logging.getLogger(__name__)


class Positioning:
    """
    Interactive positioning mode with keyboard control
    """

    def __init__(self, config: Config, grbl: GRBLController,
                 state_manager: StateManager):
        """
        Initialize positioning mode

        Args:
            config: Configuration object
            grbl: Connected GRBL controller
            state_manager: State manager instance
        """
        self.config = config
        self.grbl = grbl
        self.state_manager = state_manager
        self.step_size = 1.0  # Default step size in mm
        self.laser_on = False
        self.bounds_top_left = None  # For setting work area bounds
        self.bounds_bottom_right = None

    def interactive_mode(self, max_power: int) -> None:
        """
        Run interactive positioning mode

        Controls:
        - Arrow keys: Move X/Y
        - +/-: Adjust step size
        - h: Go to (0, 0)
        - z: Set current position as work zero
        - s: Save position as jig origin
        - l: Laser on (low power)
        - k: Laser off
        - q: Quit

        Args:
            max_power: Maximum laser power from GRBL
        """
        print()
        print("=" * 60)
        print("INTERACTIVE POSITIONING MODE")
        print("=" * 60)
        print()
        print("Controls:")
        print("  Arrow keys  - Move X/Y")
        print("  +/-         - Adjust step size")
        print("  h           - Go to (0, 0)")
        print("  z           - Set work zero")
        print("  s           - Save jig origin")
        print("  t           - Set top-left work area corner")
        print("  b           - Set bottom-right work area corner")
        print("  l           - Laser on (low power)")
        print("  k           - Laser off")
        print("  q           - Quit")
        print()
        print(f"Step size: {self.step_size}mm")
        print()

        # Initialize GRBL for positioning
        self.grbl.send_command("G21")  # Units: mm
        self.grbl.send_command("G90")  # Absolute positioning
        self.grbl.send_command(f"F{int(self.config.positioning_speed)}")  # Set feed rate
        # Don't set M4/M3 here - let laser_on handle it

        # Get current position
        status = self.grbl.query_status()
        print(f"Current position: X={status.work_position.x:.3f} "
              f"Y={status.work_position.y:.3f}")
        print()
        print("Ready. Press keys to move...")
        print()

        # Save terminal settings
        old_settings = termios.tcgetattr(sys.stdin)

        try:
            # Set terminal to raw mode
            tty.setraw(sys.stdin.fileno())

            while True:
                # Read single character
                char = sys.stdin.read(1)

                # Handle escape sequences (arrow keys)
                if char == '\x1b':
                    char += sys.stdin.read(2)

                # Process command
                if not self._process_key(char, max_power):
                    break  # Quit

        finally:
            # Restore terminal settings
            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)

            # Ensure laser off
            if self.laser_on:
                self.grbl.laser_off()
                self.laser_on = False

        print()
        print("Exited positioning mode")

    def _process_key(self, key: str, max_power: int) -> bool:
        """
        Process keyboard input

        Args:
            key: Key pressed
            max_power: Maximum laser power

        Returns:
            True to continue, False to quit
        """
        try:
            # Arrow keys (use G1 if laser is on to keep it on)
            if key == '\x1b[A':  # Up arrow
                self.grbl.move_relative(y=self.step_size,
                                       feed_rate=self.config.positioning_speed,
                                       use_g1=self.laser_on)
                self._show_position("Moved +Y")
            elif key == '\x1b[B':  # Down arrow
                self.grbl.move_relative(y=-self.step_size,
                                       feed_rate=self.config.positioning_speed,
                                       use_g1=self.laser_on)
                self._show_position("Moved -Y")
            elif key == '\x1b[C':  # Right arrow
                self.grbl.move_relative(x=self.step_size,
                                       feed_rate=self.config.positioning_speed,
                                       use_g1=self.laser_on)
                self._show_position("Moved +X")
            elif key == '\x1b[D':  # Left arrow
                self.grbl.move_relative(x=-self.step_size,
                                       feed_rate=self.config.positioning_speed,
                                       use_g1=self.laser_on)
                self._show_position("Moved -X")

            # Step size
            elif key == '+' or key == '=':
                self.step_size = min(self.step_size * 2, 100.0)
                print(f"\rStep size: {self.step_size}mm         ")
            elif key == '-' or key == '_':
                self.step_size = max(self.step_size / 2, 0.01)
                print(f"\rStep size: {self.step_size}mm         ")

            # Home
            elif key == 'h' or key == 'H':
                self.grbl.move_absolute(x=0, y=0,
                                       feed_rate=self.config.positioning_speed)
                self._show_position("Moved to (0, 0)")

            # Set work zero
            elif key == 'z' or key == 'Z':
                self.grbl.set_work_zero()
                self.state_manager.set_work_zero(command="interactive")
                self.state_manager.update_position(self.grbl)
                self.state_manager.save_state()
                print("\r✓ Work zero set at current position")

            # Save jig origin
            elif key == 's' or key == 'S':
                status = self.grbl.query_status()
                self.state_manager.set_jig_origin(
                    status.work_position.x,
                    status.work_position.y
                )
                self.state_manager.save_state()
                print(f"\r✓ Jig origin saved: ({status.work_position.x:.3f}, "
                     f"{status.work_position.y:.3f})")

            # Set work area bounds - Top-left corner
            elif key == 't' or key == 'T':
                status = self.grbl.query_status()
                self.bounds_top_left = (status.work_position.x, status.work_position.y)
                print(f"\r✓ Top-left corner set: ({status.work_position.x:.3f}, "
                     f"{status.work_position.y:.3f})")
                if self.bounds_bottom_right:
                    self._display_bounds_config()

            # Set work area bounds - Bottom-right corner
            elif key == 'b' or key == 'B':
                status = self.grbl.query_status()
                self.bounds_bottom_right = (status.work_position.x, status.work_position.y)
                print(f"\r✓ Bottom-right corner set: ({status.work_position.x:.3f}, "
                     f"{status.work_position.y:.3f})")
                if self.bounds_top_left:
                    self._display_bounds_config()

            # Laser control
            elif key == 'l' or key == 'L':
                if not self.laser_on:
                    preview_s = calculate_s_value(self.config.preview_power, max_power)
                    # Get current position
                    status = self.grbl.query_status()
                    x = status.work_position.x
                    y = status.work_position.y

                    # Turn on laser with M3 (constant power) and trigger with movement
                    self.grbl.send_command("M5")  # Ensure off first
                    self.grbl.send_command(f"M3 S{preview_s}")  # Constant power mode with S value
                    # Trigger laser by moving to current position (no actual movement)
                    self.grbl.send_command(f"G1 X{x:.3f} Y{y:.3f} F{int(self.config.positioning_speed)}")
                    self.laser_on = True
                    print(f"\r⚠ Laser ON (low power - M3 S{preview_s})              ")
            elif key == 'k' or key == 'K':
                if self.laser_on:
                    self.grbl.laser_off()
                    self.laser_on = False
                    print("\r✓ Laser OFF                          ")

            # Quit
            elif key == 'q' or key == 'Q':
                return False

            return True

        except Exception as e:
            logger.error(f"Error in positioning: {e}")
            print(f"\rError: {e}")
            return True

    def _show_position(self, message: str = "") -> None:
        """
        Display current position

        Args:
            message: Optional message to display
        """
        try:
            status = self.grbl.query_status()
            print(f"\r{message}  Position: X={status.work_position.x:.3f} "
                  f"Y={status.work_position.y:.3f}              ", end='')
            sys.stdout.flush()
        except Exception as e:
            logger.error(f"Error querying position: {e}")

    def _display_bounds_config(self) -> None:
        """
        Display config.yaml values for work area bounds
        """
        if not self.bounds_top_left or not self.bounds_bottom_right:
            return

        tl_x, tl_y = self.bounds_top_left
        br_x, br_y = self.bounds_bottom_right

        # Calculate min/max values
        min_x = min(tl_x, br_x)
        max_x = max(tl_x, br_x)
        min_y = min(tl_y, br_y)
        max_y = max(tl_y, br_y)

        # Use \r\n for proper line breaks in raw terminal mode
        print("\r\n")
        print("\r" + "=" * 60)
        print("\rWORK AREA BOUNDS CONFIGURED")
        print("\r" + "=" * 60)
        print("\r")
        print("\rAdd these values to your config.yaml:")
        print("\r")
        print("\rwork_area:")
        print(f"\r  min_x: {min_x:.3f}")
        print(f"\r  max_x: {max_x:.3f}")
        print(f"\r  min_y: {min_y:.3f}")
        print(f"\r  max_y: {max_y:.3f}")
        print("\r")
        print(f"\rWork area size: {max_x - min_x:.1f}mm × {max_y - min_y:.1f}mm")
        print("\r" + "=" * 60)
        print("\r")
