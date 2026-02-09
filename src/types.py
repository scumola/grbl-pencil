"""
Core data structures and types for the pencil engraver
"""
from dataclasses import dataclass, field
from typing import List, Optional, Dict
from datetime import datetime
from enum import Enum


@dataclass
class Point:
    """2D point in millimeters"""
    x: float
    y: float


@dataclass
class Position:
    """3D position with optional timestamp"""
    x: float
    y: float
    z: float = 0.0
    timestamp: Optional[datetime] = None


@dataclass
class Path:
    """Vector path for engraving"""
    points: List[Point]
    closed: bool = False  # True if path should close back to start
    pen_up: bool = False  # False = draw, True = rapid move


@dataclass
class BoundingBox:
    """Bounding box in millimeters"""
    min_x: float
    max_x: float
    min_y: float
    max_y: float

    @property
    def width(self) -> float:
        return self.max_x - self.min_x

    @property
    def height(self) -> float:
        return self.max_y - self.min_y

    def contains_point(self, x: float, y: float) -> bool:
        """Check if point is within bounds"""
        return (self.min_x <= x <= self.max_x and
                self.min_y <= y <= self.max_y)


class GRBLState(Enum):
    """GRBL state values"""
    IDLE = "Idle"
    RUN = "Run"
    HOLD = "Hold"
    ALARM = "Alarm"
    CHECK = "Check"
    HOME = "Home"
    UNKNOWN = "Unknown"


@dataclass
class GRBLSettings:
    """Critical GRBL settings"""
    step_idle_delay: int  # $1
    max_spindle: int      # $30
    min_spindle: int      # $31
    laser_mode: int       # $32
    accel_x: Optional[float] = None  # $120
    accel_y: Optional[float] = None  # $121
    all_settings: Dict[str, str] = field(default_factory=dict)


@dataclass
class GRBLStatus:
    """GRBL real-time status"""
    state: GRBLState
    machine_position: Position
    work_position: Position
    feed_rate: Optional[float] = None
    spindle_speed: Optional[float] = None


@dataclass
class VerificationResult:
    """Result of GRBL settings verification"""
    passed: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    settings: Dict[str, str] = field(default_factory=dict)


@dataclass
class WorkZero:
    """Work zero position information"""
    x: float
    y: float
    set_at: datetime
    set_by: str  # Command that set the zero


@dataclass
class StateData:
    """State file data structure"""
    version: str
    last_updated: datetime
    work_zero: Optional[WorkZero] = None
    last_position: Optional[Position] = None
    jig_origin: Optional[Point] = None
    grbl_state: Optional[Dict] = None
    power_cycle_detection: Optional[Dict] = None
    session_info: Optional[Dict] = None
    position_reliable: bool = True


class ScriptType(Enum):
    """Detected script types"""
    LATIN = "latin"
    CYRILLIC = "cyrillic"
    GREEK = "greek"
    CJK = "cjk"
    ARABIC = "arabic"
    HEBREW = "hebrew"
    UNKNOWN = "unknown"


class FontType(Enum):
    """Font rendering types"""
    HERSHEY = "hershey"
    TTF = "ttf"
    AUTO = "auto"


@dataclass
class Config:
    """Configuration data structure (loaded from YAML)"""
    # Machine settings
    port: str
    baud: int
    has_limit_switches: bool
    has_homing: bool
    max_x: float
    max_y: float
    min_x: float
    min_y: float
    max_speed: float
    default_speed: float
    positioning_speed: float

    # Laser settings
    engraving_power: int
    preview_power: int
    laser_mode: bool
    max_power: int

    # Positioning settings
    jig_origin_x: float
    jig_origin_y: float
    offset_x: float
    offset_y: float
    return_after_preview: bool
    return_after_engrave: bool
    return_position: str
    park_x: float
    park_y: float
    state_file: str
    warn_on_position_mismatch: bool
    max_position_drift: float

    # Layout settings
    font_type: str
    hershey_font: Optional[str] = None
    ttf_font: Optional[str] = None
    font_size: float = 3.0
    stroke_width: float = 0.2
    pencil_spacing: float = 9.75
    text_offset_x: float = 5.5
    text_offset_y: float = 0.0
    char_spacing: float = 0.0
    show_extents: bool = True
    show_centerline: bool = True
    extents_padding: float = 0.5

    # Pencil settings
    pencil_length: float = 190.0
    pencil_shape: str = "flat"

    # Safety settings
    boundary_margin: float = 5.0
    confirm_before_engrave: bool = True
    show_total_dimensions: bool = True
    emergency_stop_enabled: bool = True
    verify_grbl_settings: bool = True
    require_position_hold: bool = True
    warn_on_motor_deenergize: bool = True
    detect_power_cycle: bool = True
    require_zero_after_power: bool = True

    # Optional multi-script configuration
    font_auto_select: bool = False
    font_latin: Optional[str] = None
    font_cyrillic: Optional[str] = None
    font_cjk: Optional[str] = None
    font_arabic: Optional[str] = None
    font_hebrew: Optional[str] = None
    font_default: Optional[str] = None

    # Second pass settings
    second_pass: bool = False
    second_pass_power: int = 50
    second_pass_speed: float = 800.0
