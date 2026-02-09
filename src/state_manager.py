"""
State Manager - Position persistence and verification
"""
import json
import logging
import os
from datetime import datetime
from typing import Optional, Dict, Any
from src.types import Position, Point, WorkZero, StateData
from src.grbl_controller import GRBLController, CommunicationError
from src.utils import calculate_distance

logger = logging.getLogger(__name__)


class StateManager:
    """
    Manages state persistence and position verification
    """

    def __init__(self, state_file: str = ".pencil_engraver_state.json"):
        """
        Initialize state manager

        Args:
            state_file: Path to state file
        """
        self.state_file = state_file
        self.state: Optional[StateData] = None

    def load_state(self) -> StateData:
        """
        Load state from file

        Returns:
            StateData object (creates new if file doesn't exist)
        """
        if not os.path.exists(self.state_file):
            logger.info("No state file found, creating new state")
            self.state = self._create_new_state()
            return self.state

        try:
            with open(self.state_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

            self.state = self._parse_state_data(data)
            logger.info(f"Loaded state from {self.state_file}")
            return self.state

        except (json.JSONDecodeError, KeyError, ValueError) as e:
            logger.error(f"Corrupted state file: {e}")
            logger.warning("Creating new state file")
            self.state = self._create_new_state()
            return self.state

    def save_state(self) -> None:
        """
        Save current state to file

        Uses atomic write (write to temp, then rename)
        """
        if not self.state:
            logger.warning("No state to save")
            return

        # Update timestamp
        self.state.last_updated = datetime.now()

        # Convert to dict
        data = self._state_to_dict(self.state)

        # Atomic write
        temp_file = f"{self.state_file}.tmp"
        try:
            with open(temp_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, default=str)

            os.replace(temp_file, self.state_file)
            logger.info(f"Saved state to {self.state_file}")

        except Exception as e:
            logger.error(f"Error saving state: {e}")
            if os.path.exists(temp_file):
                os.remove(temp_file)

    def verify_position(self, grbl: GRBLController,
                       max_drift: float = 1.0) -> tuple[bool, Optional[float], str]:
        """
        Verify current GRBL position matches saved state

        Args:
            grbl: Connected GRBL controller
            max_drift: Maximum acceptable drift in mm

        Returns:
            (position_ok, drift_distance, message)
        """
        if not self.state or not self.state.last_position:
            return (True, None, "No previous position to verify")

        try:
            status = grbl.query_status()
            current = status.work_position

            # Calculate drift
            drift = calculate_distance(
                self.state.last_position.x, self.state.last_position.y,
                current.x, current.y
            )

            logger.info(f"Position drift: {drift:.3f}mm")

            if drift < 0.01:  # Essentially no drift
                return (True, drift, "Position verified (no drift)")

            elif drift < max_drift:
                return (True, drift,
                       f"Small drift detected: {drift:.3f}mm (within tolerance)")

            else:
                return (False, drift,
                       f"Large drift detected: {drift:.3f}mm (exceeds {max_drift}mm)")

        except CommunicationError as e:
            logger.error(f"Cannot verify position: {e}")
            return (False, None, f"Cannot query GRBL: {e}")

    def detect_power_cycle(self, grbl: GRBLController) -> tuple[bool, str]:
        """
        Detect if GRBL was power cycled

        Indicators:
        - GRBL reports (0, 0, 0)
        - State file shows non-zero last position

        Args:
            grbl: Connected GRBL controller

        Returns:
            (power_cycled, message)
        """
        if not self.state or not self.state.last_position:
            return (False, "No previous position - cannot detect power cycle")

        try:
            status = grbl.query_status()
            current = status.work_position

            # Check if GRBL is at origin but state shows different
            if (current.x == 0 and current.y == 0 and current.z == 0 and
                (self.state.last_position.x != 0 or
                 self.state.last_position.y != 0)):

                logger.warning("Power cycle detected!")
                self.state.position_reliable = False

                # Update power cycle info
                if not self.state.power_cycle_detection:
                    self.state.power_cycle_detection = {}

                count = self.state.power_cycle_detection.get('count', 0)
                self.state.power_cycle_detection['count'] = count + 1
                self.state.power_cycle_detection['last_power_on'] = datetime.now()
                self.state.power_cycle_detection['position_reliable'] = False

                self.save_state()

                return (True,
                       f"GRBL at (0, 0) but expected "
                       f"({self.state.last_position.x:.1f}, "
                       f"{self.state.last_position.y:.1f})")

            return (False, "No power cycle detected")

        except CommunicationError as e:
            logger.error(f"Cannot detect power cycle: {e}")
            return (False, f"Cannot query GRBL: {e}")

    def update_position(self, grbl: GRBLController) -> None:
        """
        Update saved position from GRBL

        Args:
            grbl: Connected GRBL controller
        """
        if not self.state:
            self.state = self._create_new_state()

        try:
            status = grbl.query_status()
            self.state.last_position = Position(
                status.work_position.x,
                status.work_position.y,
                status.work_position.z,
                datetime.now()
            )
            logger.debug(f"Updated position: {status.work_position.x:.3f}, "
                        f"{status.work_position.y:.3f}")

        except CommunicationError as e:
            logger.error(f"Cannot update position: {e}")

    def set_work_zero(self, command: str = "manual") -> None:
        """
        Record that work zero was set

        Args:
            command: Command that set the zero (e.g., 'set-zero', 'manual')
        """
        if not self.state:
            self.state = self._create_new_state()

        self.state.work_zero = WorkZero(
            x=0.0,
            y=0.0,
            set_at=datetime.now(),
            set_by=command
        )

        # Mark position as reliable after setting zero
        self.state.position_reliable = True

        logger.info(f"Work zero set by: {command}")

    def set_jig_origin(self, x: float, y: float) -> None:
        """
        Save jig origin position

        Args:
            x, y: Jig origin coordinates
        """
        if not self.state:
            self.state = self._create_new_state()

        self.state.jig_origin = Point(x, y)
        logger.info(f"Jig origin set: ({x:.3f}, {y:.3f})")

    def _create_new_state(self) -> StateData:
        """Create new state data"""
        return StateData(
            version="1.0",
            last_updated=datetime.now(),
            position_reliable=False
        )

    def _parse_state_data(self, data: Dict[str, Any]) -> StateData:
        """Parse state data from JSON dict"""

        # Parse work zero
        work_zero = None
        if 'work_zero' in data and data['work_zero']:
            wz = data['work_zero']
            work_zero = WorkZero(
                x=wz['x'],
                y=wz['y'],
                set_at=datetime.fromisoformat(wz['set_at']),
                set_by=wz['set_by']
            )

        # Parse last position
        last_position = None
        if 'last_position' in data and data['last_position']:
            lp = data['last_position']
            last_position = Position(
                x=lp['x'],
                y=lp['y'],
                z=lp.get('z', 0.0),
                timestamp=datetime.fromisoformat(lp['timestamp']) if 'timestamp' in lp else None
            )

        # Parse jig origin
        jig_origin = None
        if 'jig_origin' in data and data['jig_origin']:
            jo = data['jig_origin']
            jig_origin = Point(jo['x'], jo['y'])

        return StateData(
            version=data.get('version', '1.0'),
            last_updated=datetime.fromisoformat(data['last_updated']),
            work_zero=work_zero,
            last_position=last_position,
            jig_origin=jig_origin,
            grbl_state=data.get('grbl_state'),
            power_cycle_detection=data.get('power_cycle_detection'),
            session_info=data.get('session_info'),
            position_reliable=data.get('position_reliable', True)
        )

    def _state_to_dict(self, state: StateData) -> Dict[str, Any]:
        """Convert state data to JSON-serializable dict"""

        data = {
            'version': state.version,
            'last_updated': state.last_updated.isoformat()
        }

        if state.work_zero:
            data['work_zero'] = {
                'x': state.work_zero.x,
                'y': state.work_zero.y,
                'set_at': state.work_zero.set_at.isoformat(),
                'set_by': state.work_zero.set_by
            }

        if state.last_position:
            data['last_position'] = {
                'x': state.last_position.x,
                'y': state.last_position.y,
                'z': state.last_position.z,
                'timestamp': state.last_position.timestamp.isoformat() if state.last_position.timestamp else None
            }

        if state.jig_origin:
            data['jig_origin'] = {
                'x': state.jig_origin.x,
                'y': state.jig_origin.y
            }

        if state.grbl_state:
            data['grbl_state'] = state.grbl_state

        if state.power_cycle_detection:
            pcd = state.power_cycle_detection.copy()
            # Convert datetime to string if present
            if 'last_power_on' in pcd and isinstance(pcd['last_power_on'], datetime):
                pcd['last_power_on'] = pcd['last_power_on'].isoformat()
            data['power_cycle_detection'] = pcd

        if state.session_info:
            data['session_info'] = state.session_info

        data['position_reliable'] = state.position_reliable

        return data
