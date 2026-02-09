"""
GRBL Controller - Serial communication with GRBL firmware
"""
import serial
import time
import logging
import re
from typing import Optional, List, Dict
from src.types import Position, GRBLState, GRBLStatus

logger = logging.getLogger(__name__)


class CommunicationError(Exception):
    """GRBL communication errors"""
    pass


class GRBLController:
    """
    Manages serial communication with GRBL firmware
    """

    def __init__(self, port: str, baud: int = 115200, timeout: float = 5.0):
        """
        Initialize GRBL controller

        Args:
            port: Serial port path (e.g., /dev/ttyUSB0, COM3)
            baud: Baud rate (default 115200)
            timeout: Command timeout in seconds
        """
        self.port = port
        self.baud = baud
        self.timeout = timeout
        self.serial: Optional[serial.Serial] = None
        self.is_connected = False

    def connect(self) -> None:
        """
        Open serial connection to GRBL

        Raises:
            CommunicationError: If cannot open port
        """
        try:
            self.serial = serial.Serial(
                self.port,
                self.baud,
                timeout=self.timeout
            )
            time.sleep(2)  # Wait for GRBL to initialize
            self.is_connected = True

            # Wake up GRBL
            self.serial.write(b"\r\n\r\n")
            time.sleep(0.5)
            self.serial.flushInput()

            logger.info(f"Connected to GRBL on {self.port} at {self.baud} baud")

        except serial.SerialException as e:
            raise CommunicationError(
                f"Cannot open serial port {self.port}\n"
                f"  Error: {e}\n\n"
                f"Check:\n"
                f"  - Engraver is powered on\n"
                f"  - USB cable is connected\n"
                f"  - Correct port in config.yaml\n"
                f"  - Linux: Add user to 'dialout' group\n"
                f"  - Try: ls /dev/tty* (Linux/Mac) or Device Manager (Windows)"
            )

    def disconnect(self) -> None:
        """Close serial connection"""
        if self.serial and self.is_connected:
            self.serial.close()
            self.is_connected = False
            logger.info("Disconnected from GRBL")

    def send_command(self, command: str, wait_for_ok: bool = True) -> List[str]:
        """
        Send command to GRBL and wait for response

        Args:
            command: G-code command to send
            wait_for_ok: Wait for 'ok' response

        Returns:
            List of response lines

        Raises:
            CommunicationError: If not connected or timeout
        """
        if not self.is_connected or not self.serial:
            raise CommunicationError("Not connected to GRBL")

        # Add newline if not present
        if not command.endswith('\n'):
            command += '\n'

        try:
            # Send command
            self.serial.write(command.encode())
            logger.debug(f"Sent: {command.strip()}")

            if not wait_for_ok:
                return []

            # Wait for response
            responses = []
            start_time = time.time()

            while True:
                if time.time() - start_time > self.timeout:
                    raise CommunicationError(
                        f"Timeout waiting for response to: {command.strip()}"
                    )

                if self.serial.in_waiting > 0:
                    line = self.serial.readline().decode().strip()
                    if line:
                        logger.debug(f"Received: {line}")
                        responses.append(line)

                        # Check for completion
                        if line == 'ok' or line.startswith('error:'):
                            break

            return responses

        except Exception as e:
            raise CommunicationError(f"Error sending command: {e}")

    def send_immediate(self, command: str) -> None:
        """
        Send immediate command (like ! for feed hold) without waiting for response

        Args:
            command: Command byte to send
        """
        if not self.is_connected or not self.serial:
            raise CommunicationError("Not connected to GRBL")

        self.serial.write(command.encode())
        logger.debug(f"Sent immediate: {command}")

    def query_status(self) -> GRBLStatus:
        """
        Query real-time GRBL status

        Returns:
            GRBLStatus object

        Raises:
            CommunicationError: If cannot query status
        """
        if not self.is_connected or not self.serial:
            raise CommunicationError("Not connected to GRBL")

        # Send status query
        self.serial.write(b'?')

        # Read response
        start_time = time.time()
        while True:
            if time.time() - start_time > self.timeout:
                raise CommunicationError("Timeout waiting for status response")

            if self.serial.in_waiting > 0:
                response = self.serial.readline().decode().strip()
                if response.startswith('<') and response.endswith('>'):
                    return self._parse_status_response(response)

        raise CommunicationError("Invalid status response")

    def _parse_status_response(self, response: str) -> GRBLStatus:
        """
        Parse GRBL status response

        Format: <Idle|WPos:50.000,100.000,0.000|FS:0,0>

        Args:
            response: Status response string

        Returns:
            GRBLStatus object
        """
        # Remove < and >
        response = response[1:-1]

        # Split by |
        parts = response.split('|')

        # Parse state
        state_str = parts[0]
        try:
            state = GRBLState(state_str)
        except ValueError:
            state = GRBLState.UNKNOWN

        # Parse positions
        work_pos = Position(0, 0, 0)
        machine_pos = Position(0, 0, 0)

        for part in parts[1:]:
            if part.startswith('WPos:'):
                coords = part[5:].split(',')
                work_pos = Position(
                    float(coords[0]),
                    float(coords[1]),
                    float(coords[2]) if len(coords) > 2 else 0.0
                )
            elif part.startswith('MPos:'):
                coords = part[5:].split(',')
                machine_pos = Position(
                    float(coords[0]),
                    float(coords[1]),
                    float(coords[2]) if len(coords) > 2 else 0.0
                )

        return GRBLStatus(
            state=state,
            machine_position=machine_pos,
            work_position=work_pos
        )

    def query_settings(self) -> Dict[str, str]:
        """
        Query all GRBL settings

        Returns:
            Dictionary of setting name -> value (e.g., {'$1': '255', '$30': '1000'})

        Raises:
            CommunicationError: If cannot query settings
        """
        if not self.is_connected or not self.serial:
            raise CommunicationError("Not connected to GRBL")

        # Send settings query
        self.serial.write(b'$$\n')

        # Read responses
        settings = {}
        start_time = time.time()

        while True:
            if time.time() - start_time > self.timeout:
                raise CommunicationError("Timeout waiting for settings response")

            if self.serial.in_waiting > 0:
                line = self.serial.readline().decode().strip()

                if line == 'ok':
                    break

                # Parse setting line: $1=255
                if line.startswith('$'):
                    match = re.match(r'\$(\d+)=([\d.]+)', line)
                    if match:
                        setting_num = match.group(1)
                        value = match.group(2)
                        settings[f'${setting_num}'] = value
                        logger.debug(f"Setting ${setting_num} = {value}")

        logger.info(f"Queried {len(settings)} GRBL settings")
        return settings

    def set_setting(self, setting: str, value: str) -> None:
        """
        Set GRBL setting

        Args:
            setting: Setting number (e.g., '1', '32')
            value: Value to set

        Raises:
            CommunicationError: If cannot set setting
        """
        command = f"${setting}={value}"
        responses = self.send_command(command)

        # Check for error
        for response in responses:
            if response.startswith('error:'):
                raise CommunicationError(
                    f"Error setting {command}: {response}"
                )

        logger.info(f"Set ${setting} = {value}")

    def set_work_zero(self) -> None:
        """
        Set current position as work zero (0, 0)

        Uses G10 L20 P0 X0 Y0
        """
        self.send_command("G10 L20 P0 X0 Y0")
        logger.info("Set work zero at current position")

    def move_absolute(self, x: Optional[float] = None,
                     y: Optional[float] = None,
                     z: Optional[float] = None,
                     feed_rate: Optional[float] = None) -> None:
        """
        Move to absolute position

        Args:
            x, y, z: Target coordinates (None = don't move that axis)
            feed_rate: Feed rate in mm/min (None = use current)
        """
        # Build G0 command
        parts = ["G90", "G0"]  # Absolute positioning, rapid move

        if x is not None:
            parts.append(f"X{x:.3f}")
        if y is not None:
            parts.append(f"Y{y:.3f}")
        if z is not None:
            parts.append(f"Z{z:.3f}")
        if feed_rate is not None:
            parts.append(f"F{feed_rate:.0f}")

        command = " ".join(parts)
        self.send_command(command)
        logger.debug(f"Moved to {command}")

    def move_relative(self, x: float = 0, y: float = 0, z: float = 0,
                     feed_rate: Optional[float] = None, use_g1: bool = False) -> None:
        """
        Move relative to current position

        Args:
            x, y, z: Relative distances (mm)
            feed_rate: Feed rate in mm/min (None = use current)
            use_g1: Use G1 (feed move) instead of G0 (rapid move) - keeps laser on
        """
        # Build G91 command
        move_cmd = "G1" if use_g1 else "G0"
        parts = ["G91", move_cmd]  # Relative positioning

        if x != 0:
            parts.append(f"X{x:.3f}")
        if y != 0:
            parts.append(f"Y{y:.3f}")
        if z != 0:
            parts.append(f"Z{z:.3f}")
        if feed_rate is not None:
            parts.append(f"F{feed_rate:.0f}")

        command = " ".join(parts)
        self.send_command(command)
        self.send_command("G90")  # Back to absolute mode
        logger.debug(f"Moved relative {command}")

    def laser_on(self, power: int, dynamic: bool = True) -> None:
        """
        Turn laser on

        Args:
            power: Laser power (S-value, 0 to max_power)
            dynamic: Use M4 (dynamic, speed-compensated) vs M3 (constant)
        """
        mode = "M4" if dynamic else "M3"
        self.send_command(f"{mode} S{power}")
        logger.debug(f"Laser on: {mode} S{power}")

    def laser_off(self) -> None:
        """Turn laser off"""
        self.send_command("M5")
        logger.debug("Laser off")

    def feed_hold(self) -> None:
        """Emergency pause (feed hold)"""
        self.send_immediate('!')
        logger.warning("Feed hold sent")

    def resume(self) -> None:
        """Resume from feed hold"""
        self.send_immediate('~')
        logger.info("Resume sent")

    def reset(self) -> None:
        """
        Soft reset GRBL

        WARNING: This will lose position!
        """
        self.send_immediate('\x18')  # Ctrl+X
        time.sleep(2)  # Wait for reset
        self.serial.flushInput()
        logger.warning("GRBL reset")

    def __enter__(self):
        """Context manager entry"""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        self.disconnect()
