# GRBL Pencil Engraver - Implementation Specification

**Project:** Python CLI tool for engraving text on pencils using GRBL laser engraver  
**Target:** claude.code implementation  
**Date:** January 2, 2026  
**Version:** 1.2

---

## Table of Contents

1. [Project Overview](#project-overview)
2. [Hardware Context](#hardware-context)
3. [System Architecture](#system-architecture)
4. [Configuration Format](#configuration-format)
5. [File Formats](#file-formats)
6. [GRBL Configuration & Motor Control](#grbl-configuration--motor-control)
7. [Hershey Font Support](#hershey-font-support)
8. [CLI Commands](#cli-commands)
9. [Key Workflows](#key-workflows)
10. [Technical Specifications](#technical-specifications)
11. [Multi-Language Support](#multi-language-support)
12. [Safety & Error Handling](#safety--error-handling)
13. [Implementation Dependencies](#implementation-dependencies)
14. [Deliverables](#deliverables)
15. [Implementation Notes](#implementation-notes)
16. [Success Criteria](#success-criteria)

---

## Project Overview

Command-line tool in Python 3.8+ that controls a GRBL-based laser engraver to engrave vector text in multiple languages onto pencils. Supports engraving multiple pencils simultaneously in a parallel jig configuration.

### Core Capabilities

- Vector text rendering from TTF/OTF fonts OR Hershey stroke fonts
- Multi-language support (Latin, Cyrillic, CJK, Arabic, Hebrew, etc.)
- Multiple parallel pencils with independent text per pencil
- Interactive positioning and alignment (keyboard-controlled)
- Preview mode with low-power alignment guides (extents boxes, centerlines)
- State management with position verification
- **Position-hold by default** (motors stay energized to prevent drift)
- Software-enforced bounds checking (no hardware limit switches)
- Fractional millimeter precision throughout
- YAML configuration + UTF-8 text input files

### Explicitly Out of Scope

- GUI interface (CLI only)
- Raster engraving (vector only)
- Cylindrical curvature compensation
- Rotary axis support
- G-code simulation/visualization
- Image/logo engraving

---

## Hardware Context

**Target Hardware:**
- Budget gantry-style laser engraver (mechanical X/Y movement)
- GRBL firmware over USB serial
- **No hardware homing** - user manually positions and sets work zero each session
- **No limit switches** - will attempt to move beyond frame if commanded
- Diode laser (5-10W typical)

**Critical Constraints:**
- Software must enforce bounds checking
- User sets work zero manually at session start
- Position state must be tracked and verified via GRBL queries
- GRBL maintains position between CLI invocations (until power cycle)
- **Motors must stay energized to prevent position drift**

---

## System Architecture

### Directory Structure

```
pencil-engraver/
├── main.py                          # CLI entry point
├── config.yaml                      # Machine & engraving settings
├── pencils.txt                      # Text content (UTF-8, one line per pencil)
├── .pencil_engraver_state.json     # Auto-generated state file
│
├── fonts/                           # Font files
│   ├── ttf/                         # TTF/OTF outline fonts
│   │   ├── NotoSans-Regular.ttf
│   │   ├── NotoSansCJK-Regular.ttf
│   │   └── NotoNaskhArabic-Regular.ttf
│   └── hershey/                     # Hershey stroke fonts
│       ├── hershey_simplex.jhf
│       ├── hershey_complex.jhf
│       └── hershey_script.jhf
│
└── src/
    ├── grbl_controller.py           # GRBL serial communication
    ├── grbl_settings.py             # GRBL settings verification & config
    ├── text_renderer.py             # Text → vector paths (main interface)
    ├── hershey_renderer.py          # Hershey font → stroke paths
    ├── ttf_renderer.py              # TTF/OTF font → outline paths
    ├── gcode_generator.py           # Paths → G-code
    ├── positioning.py               # Interactive positioning mode
    ├── preview.py                   # Alignment guide generation
    ├── state_manager.py             # State persistence & verification
    ├── bounds_checker.py            # Safety bounds validation
    └── font_manager.py              # Font loading & selection
```

### Component Responsibilities

**grbl_controller.py:**
- Serial communication with GRBL
- Send G-code commands, wait for 'ok' acknowledgment
- Query real-time status (`?` command)
- Query GRBL settings (`$$` command)
- Handle emergency stop (feed hold `!` + soft reset)
- Position commands (absolute/relative moves, set work zero)
- Laser control (on/off, power settings via M3/M4/M5 and S-value)

**grbl_settings.py:**
- Query GRBL settings with `$$`
- Parse settings responses
- Verify critical settings ($1, $30, $31, $32)
- Configure GRBL settings (send `$N=value` commands)
- Warn about problematic configurations
- Detect power cycles and position loss

**text_renderer.py:**
- Main rendering interface
- Delegates to hershey_renderer or ttf_renderer based on config
- Handles text layout, scaling, positioning
- Returns unified path format

**hershey_renderer.py:**
- Load Hershey font files (.jhf or similar format)
- Parse Hershey stroke definitions (polyline coordinates)
- Convert characters to stroke paths (already single-line)
- Scale to configured font size
- No outline tracing needed - strokes are the output

**ttf_renderer.py:**
- Load TTF/OTF fonts (use fontTools or freetype-py)
- Extract glyph outlines for characters
- Convert text strings to vector paths (outline coordinates)
- Scale paths to configured font size
- Calculate bounding boxes
- Linearize Bezier curves from font outlines

**gcode_generator.py:**
- Convert vector paths to G-code (G0/G1 movements)
- Handle both stroke paths (Hershey) and outline paths (TTF)
- Apply power settings (S-value) and speed (F-value)
- Generate preview G-code (low-power extents boxes and centerlines)
- Generate bounds test G-code (trace rectangle at limits)
- Optimize G-code (minimize rapid moves)

**positioning.py:**
- Interactive keyboard-controlled positioning (arrow keys for jog)
- Real-time position display
- Set work zero (G10 L20 P0 X0 Y0)
- Save jig origin
- Low-power laser for alignment
- Adjustable step size (+/- keys)
- Position lock mode (keep motors energized)

**preview.py:**
- Generate extents boxes around text (rectangular outlines with padding)
- Generate centerlines along pencil length
- Calculate total work area dimensions
- Create preview paths for specific pencils or all pencils

**state_manager.py:**
- Load/save `.pencil_engraver_state.json`
- Track work zero, last position, jig origin
- Query GRBL and compare with saved position
- Detect position mismatches/drift
- Detect power cycles (position loss)
- Update state after operations
- Handle corrupted state files gracefully

**bounds_checker.py:**
- Validate positions against configured software limits
- Check entire paths and multi-pencil jobs
- Pre-flight validation before engraving
- Calculate work area requirements
- Generate warnings and errors with solutions

**font_manager.py:**
- Load fonts from fonts/ directory (both Hershey and TTF/OTF)
- Detect script type (Latin, Cyrillic, CJK, Arabic, Hebrew) via Unicode ranges
- Select appropriate font for text based on type and script
- Handle font fallbacks
- Cache loaded fonts

---

## Configuration Format

### config.yaml Structure

```yaml
machine:
  port: "/dev/ttyUSB0"               # Serial port (Linux/Mac: /dev/ttyUSB0, Windows: COM3)
  baud: 115200
  has_limit_switches: false
  has_homing: false
  
  # Software safety limits (mm from work zero)
  # Measure your engraver's frame and set these conservatively
  max_x: 200.0
  max_y: 200.0
  min_x: -10.0
  min_y: -10.0
  
  # Movement speeds (mm/min)
  max_speed: 3000
  default_speed: 1000
  positioning_speed: 2000

laser:
  engraving_power: 50                # Percent (0-100)
  preview_power: 5
  laser_mode: true                   # M4 dynamic mode
  max_power: 1000                    # GRBL $30 setting

positioning:
  jig_origin_x: 50.0                 # Reference point (mm)
  jig_origin_y: 100.0
  offset_x: 0.0                      # Fine-tuning
  offset_y: 0.0
  return_after_preview: true
  return_after_engrave: true
  return_position: "jig_origin"      # or "zero" or "custom"
  park_x: 10.0                       # For "custom"
  park_y: 10.0
  state_file: ".pencil_engraver_state.json"
  warn_on_position_mismatch: true
  max_position_drift: 1.0            # mm warning threshold

layout:
  # Font selection
  font_type: "hershey"               # "hershey", "ttf", or "auto"
  
  # For Hershey fonts (stroke-based, faster engraving)
  hershey_font: "fonts/hershey/hershey_simplex.jhf"
  
  # For TTF/OTF fonts (outline-based, broader character support)
  ttf_font: "fonts/ttf/NotoSans-Regular.ttf"
  
  # Font rendering parameters
  font_size: 3.0                     # mm height
  stroke_width: 0.2                  # mm (for TTF outline thickness, ignored for Hershey)
  
  # Layout parameters
  pencil_spacing: 9.75               # mm between pencil centers (fractional OK)
  text_offset_x: 5.5                 # mm from pencil start
  text_offset_y: 0.0
  char_spacing: 0.0                  # Additional spacing between chars
  
  # Preview options
  show_extents: true
  show_centerline: true
  extents_padding: 0.5               # mm

pencil:
  length: 190.0                      # mm
  shape: "flat"                      # or "hexagonal"

safety:
  boundary_margin: 5.0               # mm from limits
  confirm_before_engrave: true
  show_total_dimensions: true
  emergency_stop_enabled: true
  
  # Motor holding & position stability (DEFAULT: enabled)
  verify_grbl_settings: true         # Check critical settings on startup
  require_position_hold: true        # Require $1=255 (motors always energized)
  warn_on_motor_deenergize: true     # Warn if $1 != 255
  
  # Power cycle & position loss detection (DEFAULT: enabled)
  detect_power_cycle: true           # Check for position loss on startup
  require_zero_after_power: true     # Force re-zero after detected power cycle
```

### Optional Multi-Script Configuration

**For TTF with auto-selection:**
```yaml
layout:
  font_type: "ttf"
  font_auto_select: true
  font_latin: "fonts/ttf/NotoSans-Regular.ttf"
  font_cyrillic: "fonts/ttf/NotoSans-Regular.ttf"
  font_cjk: "fonts/ttf/NotoSansCJK-Regular.ttf"
  font_arabic: "fonts/ttf/NotoNaskhArabic-Regular.ttf"
  font_hebrew: "fonts/ttf/NotoSansHebrew-Regular.ttf"
  font_default: "fonts/ttf/NotoSans-Regular.ttf"
```

**For Hershey with multiple styles:**
```yaml
layout:
  font_type: "hershey"
  hershey_font: "fonts/hershey/hershey_simplex.jhf"
  # Other options:
  # hershey_complex.jhf - more detail
  # hershey_script.jhf - cursive style
  # hershey_gothic_german.jhf - Gothic script
  # hershey_greek.jhf - Greek characters
  # hershey_cyrillic.jhf - Cyrillic characters
```

**For hybrid auto-selection:**
```yaml
layout:
  font_type: "auto"  # Auto-select based on script detection
  
  # Hershey for Latin/Cyrillic/Greek (faster engraving)
  hershey_font_latin: "fonts/hershey/hershey_simplex.jhf"
  hershey_font_cyrillic: "fonts/hershey/hershey_cyrillic.jhf"
  hershey_font_greek: "fonts/hershey/hershey_greek.jhf"
  
  # TTF for CJK and complex scripts (required)
  ttf_font_cjk: "fonts/ttf/NotoSansCJK-Regular.ttf"
  ttf_font_arabic: "fonts/ttf/NotoNaskhArabic-Regular.ttf"
  
  font_size: 3.0
  stroke_width: 0.2  # For TTF rendering only
```

---

## File Formats

### pencils.txt (Input)

- Plain text, UTF-8 encoded
- One line per pencil
- Empty lines skipped
- Leading/trailing whitespace preserved

Example:
```
Steve Johnson
María García
Иван Петров
田中太郎
محمد العلي
```

### .pencil_engraver_state.json (Auto-generated)

JSON structure tracking:
- Version
- Last updated timestamp
- Work zero (x, y, when set, how set)
- Last position (x, y, timestamp)
- Jig origin (x, y)
- GRBL state (machine/work position, state, last query time)
- GRBL settings snapshot ($1, $30, $31, $32)
- Power cycle detection (counter, last power on)
- Position reliability flag
- Session info (operation count, last operation, config/text files used)

Do not edit manually. Software creates and updates automatically.

Example structure:
```json
{
  "version": "1.0",
  "last_updated": "2026-01-02T14:30:00",
  "work_zero": {
    "x": 0.0,
    "y": 0.0,
    "set_at": "2026-01-02T10:15:00",
    "set_by": "set-zero"
  },
  "last_position": {
    "x": 50.0,
    "y": 100.0,
    "timestamp": "2026-01-02T14:30:00"
  },
  "jig_origin": {
    "x": 50.0,
    "y": 100.0
  },
  "grbl_state": {
    "machine_position": {"x": 50.0, "y": 100.0, "z": 0.0},
    "work_position": {"x": 50.0, "y": 100.0, "z": 0.0},
    "state": "Idle",
    "last_query": "2026-01-02T14:30:00",
    "settings": {
      "$1": "255",
      "$30": "1000",
      "$31": "0",
      "$32": "1"
    }
  },
  "power_cycle_detection": {
    "count": 5,
    "last_power_on": "2026-01-02T10:00:00",
    "position_reliable": true
  },
  "session_info": {
    "total_operations": 15,
    "last_operation": "engrave",
    "last_config": "config.yaml",
    "last_text_file": "pencils.txt"
  }
}
```

---

## GRBL Configuration & Motor Control

### Critical GRBL Settings

**Motor Holding (REQUIRED - Default Behavior):**

- **`$1=255`** - Step idle delay set to 255 (motors NEVER de-energize)
  - **Why:** Keeps motors energized between operations to maintain position
  - **Without this:** Motors lose holding torque after idle period, gantry can drift
  - **Impact:** Critical for multi-pass engraving and position accuracy
  - **Default in this software:** Required and verified on every startup

**Laser Safety (REQUIRED):**

- **`$32=1`** - Laser mode enabled
  - **Why:** Laser automatically turns off during G0 rapid moves
  - **Without this:** Laser stays on during rapids, causing unwanted burns
  - **Impact:** Safety critical - prevents accidental burns during positioning
  - **Default in this software:** Required and verified on every startup

**Power Range (Informational):**

- **`$30`** - Maximum spindle/laser power (typically 1000)
- **`$31`** - Minimum spindle/laser power (typically 0)
- **Note:** Software reads these to calculate S-values correctly

**Acceleration (Informational):**

- **`$120`** - X-axis acceleration (mm/sec²)
- **`$121`** - Y-axis acceleration (mm/sec²)
- **Note:** GRBL handles acceleration automatically - no need to worry about motor stress
- **Software reads these for informational purposes only**

### Startup GRBL Verification

**On every CLI invocation, the software MUST:**

1. Connect to GRBL
2. Send `$$` to query all settings
3. Parse and verify critical settings
4. Display warnings or errors for incorrect settings
5. Optionally offer to fix them

**Verification Logic:**

```python
def verify_grbl_settings(grbl: GRBLController) -> VerificationResult:
    """
    Query and verify critical GRBL settings
    Returns: (passed: bool, errors: List[str], warnings: List[str])
    """
    
    settings = grbl.query_settings()  # Send $$, parse response
    
    errors = []
    warnings = []
    
    # CRITICAL: Motor holding
    if settings.get('$1') != '255':
        errors.append(
            "CRITICAL: $1 (step idle delay) must be 255\n"
            f"  Current value: {settings.get('$1')}\n"
            "  Required: 255 (motors always energized)\n"
            "  Risk: Position WILL drift between operations\n"
            "  Fix: Send $1=255 to GRBL"
        )
    
    # CRITICAL: Laser mode
    if settings.get('$32') != '1':
        errors.append(
            "CRITICAL: $32 (laser mode) must be 1\n"
            f"  Current value: {settings.get('$32')}\n"
            "  Required: 1 (laser mode enabled)\n"
            "  Risk: Laser will burn during rapid moves!\n"
            "  Fix: Send $32=1 to GRBL"
        )
    
    # INFORMATIONAL: Power range
    max_power = int(settings.get('$30', '1000'))
    if max_power != 1000:
        warnings.append(
            f"INFO: $30 (max power) is {max_power}\n"
            "  Software will use this value for power calculations"
        )
    
    return VerificationResult(
        passed=(len(errors) == 0),
        errors=errors,
        warnings=warnings,
        settings=settings
    )
```

**Error Handling:**

If critical settings are wrong:
```
❌ GRBL CONFIGURATION ERROR
===========================

CRITICAL ISSUES DETECTED:

1. $1 (step idle delay) must be 255
   Current value: 25
   Required: 255 (motors always energized)
   Risk: Position WILL drift between operations
   
2. $32 (laser mode) must be 1
   Current value: 0
   Required: 1 (laser mode enabled)
   Risk: Laser will burn during rapid moves!

CANNOT CONTINUE - Configuration unsafe

Fix options:
  1. Automatic: Run 'python main.py --configure-grbl'
  2. Manual: Connect to GRBL and send:
     $1=255
     $32=1
  3. Then restart this software

Aborted.
```

### Position Holding Features

**Position Lock Command:**

Keeps motors energized indefinitely while waiting:

```bash
python main.py --lock
```

Output:
```
Position Lock Enabled
=====================
Motors: ENERGIZED
Current position: X=50.000 Y=100.000
Status: Holding position

Press Ctrl+C to release lock and exit
```

Implementation sends status query (`?`) every second to keep GRBL active and motors energized.

**Use Cases for --lock:**
- Between preview and engrave (verify alignment, then engrave)
- While swapping pencils in jig
- While checking first engrave result before doing second pass
- Any time you need guaranteed position hold

### Power Cycle Detection

**The Problem:**
- Power cycle resets GRBL to (0, 0, 0)
- State file still thinks laser is at previous position
- Attempting to engrave will be completely misaligned

**Detection Strategy:**

1. On startup, query GRBL position
2. Compare with state.last_position
3. If GRBL reports (0, 0, 0) but state shows different position → likely power cycle
4. Track power cycle count and timestamp in state file
5. Mark position as unreliable

**Handling:**

```
❌ POSITION LOST - POWER CYCLE DETECTED
========================================

GRBL has been reset to (0, 0, 0)
State file shows last position: (50.0, 100.0)

Your work zero has been LOST.

Required actions:
  1. Manually position laser at jig reference point
  2. Run: python main.py --set-zero
  3. Run: python main.py --preview (verify alignment)
  4. Run: python main.py --engrave

Position marked as unreliable - cannot continue.
Aborted.
```

**Prevention:**
- Keep engraver powered during session
- Use `--lock` to maintain position between operations
- Always re-zero after any power interruption

### Acceleration Handling

**Good News:** GRBL handles acceleration automatically!

- Software just specifies target feed rate (`F1000`)
- GRBL ramps up/down based on `$120` and `$121` settings
- Motors are protected from sudden speed changes
- No special G-code required

**What the software does:**
- Reads `$120` and `$121` for informational display
- Does NOT need to generate special acceleration commands
- Lets GRBL's motion planner handle all acceleration curves

---

## Hershey Font Support

### What Are Hershey Fonts?

Hershey fonts are stroke-based vector fonts originally created by Dr. A. V. Hershey at the U.S. National Bureau of Standards in the 1960s. Unlike TTF/OTF outline fonts, Hershey fonts define characters as single-line strokes (polylines), making them ideal for plotters, engravers, and other vector output devices.

### Advantages for Laser Engraving

1. **Already single-line:** No need to trace outlines - strokes are the engraving path
2. **Faster engraving:** Less laser travel compared to outlining filled characters
3. **Simpler rendering:** Direct conversion from font data to G-code paths
4. **Lightweight:** Small file sizes, fast loading
5. **Classic aesthetic:** Clean, technical appearance
6. **Public domain:** Freely available, no licensing concerns

### Hershey Font Files

**Common Formats:**
- `.jhf` - Jim Hershey Format (common modern format)
- `.hmp` - Hershey font data files
- Text-based formats with stroke coordinate data

**Available Font Families:**
- **Simplex** - Simple, clean single-stroke Roman (recommended default)
- **Complex** - More detailed Roman with serifs
- **Duplex** - Double-line Roman
- **Triplex** - Triple-line Roman (bold effect)
- **Script** - Cursive/handwriting style
- **Gothic** - Gothic/blackletter styles
- **Greek** - Greek characters
- **Cyrillic** - Cyrillic characters
- **Math/Symbols** - Mathematical and special symbols

**Where to Get:**
- https://github.com/kamalmostafa/hershey-fonts (comprehensive collection)
- https://emergent.unpythonic.net/software/hershey (original digitization)
- Inkscape includes Hershey fonts (can extract)

### Hershey Font File Format

Typical .jhf format structure (simplified):
```
# Character code
# Number of vertices
# Coordinate pairs (x,y) for each vertex in the stroke
# Pen-up commands between disconnected strokes

Example for letter 'A':
  2001  # Character code
    9   # 9 coordinate pairs
  -8 -9  # Start of stroke 1
  0  9
  8 -9   # End of stroke 1
  # (pen up)
  -5 -2  # Start of stroke 2 (crossbar)
  5 -2   # End of stroke 2
```

Format varies but generally includes:
- Character encoding/ID
- Bounding box or advance width
- List of (x, y) coordinates
- Indicators for pen-up (move without drawing) between strokes

### Rendering Pipeline for Hershey Fonts

1. Load .jhf file and parse character definitions
2. Build lookup table: character code → stroke data
3. For each character in text:
   - Look up character code in font data
   - Retrieve stroke coordinate list
   - Scale coordinates to configured font_size
   - Translate to text position
4. Combine all strokes into path list
5. Generate G-code:
   - Laser on at stroke start
   - G1 moves along stroke
   - Laser off at stroke end
   - G0 rapid move to next stroke start

**Key Difference from TTF:**
- **TTF:** Outline paths (trace around character edge) - slower, more complex
- **Hershey:** Stroke paths (draw through character center) - faster, simpler

### Multi-Language Support with Hershey

Hershey fonts have varying character set coverage:
- **Latin:** ✓ Excellent (all variants have basic Latin)
- **Cyrillic:** ✓ Available in specific Cyrillic fonts
- **Greek:** ✓ Available in Greek fonts
- **CJK:** ✗ Limited - original Hershey fonts don't cover CJK well
- **Arabic/Hebrew:** ✗ Not typically available

**Recommendation:**
- Use Hershey for Latin/Cyrillic/Greek text (fast, clean)
- Use TTF for CJK, Arabic, Hebrew (broader coverage)
- Allow mixed mode: auto-select based on detected script

### Implementation Requirements

**hershey_renderer.py must:**
1. Parse .jhf (or similar) file format
2. Build lookup table: character → stroke data
3. Handle pen-up commands (disconnected strokes)
4. Scale coordinates proportionally to font_size
5. Return paths in same format as ttf_renderer

**Unified Path Format:**

Both hershey_renderer and ttf_renderer return same structure:

```python
@dataclass
class Point:
    x: float
    y: float

@dataclass
class Path:
    points: List[Point]  # List of (x, y) coordinates
    closed: bool         # True if path should close back to start
    pen_up: bool         # False for drawn strokes, True for rapid moves
```

### Character Set Limitations

**Hershey Coverage:**
- ASCII printable: ✓ Full coverage
- Latin Extended: ✓ Most diacritics
- Cyrillic: ✓ In Cyrillic-specific fonts
- Greek: ✓ In Greek-specific fonts
- CJK: ✗ Very limited or none
- Arabic: ✗ Not available
- Hebrew: ✗ Not available

**Fallback Strategy:**
1. Detect script of text
2. If Latin/Cyrillic/Greek and Hershey font configured → use Hershey
3. If CJK/Arabic/Hebrew or unsupported script → use TTF
4. If TTF not configured for script → error with clear message

---

## CLI Commands

### Command Structure
```bash
python main.py [command] [options]
```

### GRBL Configuration Commands

```bash
--check-grbl-settings   # Display all GRBL settings
                        # Verify critical settings ($1, $30, $31, $32)
                        # Show warnings for incorrect values
                        # Display informational settings

--configure-grbl        # Interactive GRBL configuration
                        # Sets $1=255 (motor hold)
                        # Sets $32=1 (laser mode)
                        # Verifies other settings
                        # Prompts for confirmation before changes
```

### Setup & Positioning

```bash
--position              # Interactive positioning mode
                        # Arrow keys: move X/Y
                        # +/-: adjust step size
                        # h: go to 0,0
                        # z: set current position as work zero
                        # s: save position as jig origin
                        # l: laser on (low power)
                        # k: laser off
                        # q: quit

--set-zero              # Set current position as work zero (0,0)
--jog X10 Y5            # Manual jog +10mm X, +5mm Y
--goto-zero             # Move to work zero
--goto-jig              # Move to jig origin
--goto-pencil N         # Move to pencil N position

--lock                  # Position lock mode
                        # Keeps motors energized
                        # Displays current position
                        # Press Ctrl+C to release
```

### Testing & Calibration

```bash
--test-bounds           # Draw rectangle at software limits (low power)
--mark-reference        # Engrave small crosshair at current position
--calibration-pattern   # Engrave test grid/ruler
```

### Preview

```bash
--preview                          # Preview all pencils
--preview --pencil N               # Preview specific pencil
--preview --config FILE --text FILE
--preview --no-return              # Don't return to park after
```

### Engraving

```bash
--engrave                          # Engrave all pencils
--engrave --start N --end M        # Engrave range
--engrave --pencil N               # Engrave single pencil
--engrave --config FILE --text FILE
--engrave --yes                    # Skip confirmation
--engrave --dry-run --output FILE  # Generate G-code but don't send
```

### Information & Diagnostics

```bash
--status                # Show GRBL status and position comparison
                        # Display current GRBL state
                        # Show position match/drift
                        # Check for power cycle

--show-config           # Display loaded configuration
--verify                # Check system (port, fonts, files, bounds, GRBL settings)
```

---

## Key Workflows

### First-Time Setup

1. Install software and dependencies
2. Download/place font files in `fonts/` directory
3. Measure engraver work area, update `config.yaml` `max_x`/`max_y`
4. Connect engraver, configure GRBL:
   ```bash
   python main.py --configure-grbl
   ```
5. Verify bounds won't crash:
   ```bash
   python main.py --test-bounds
   ```
6. Find jig location:
   ```bash
   python main.py --position
   # Use arrow keys to position laser
   # Press 's' to save as jig_origin
   ```
7. Optionally mark reference point:
   ```bash
   python main.py --mark-reference
   ```
8. Run calibration pattern:
   ```bash
   python main.py --calibration-pattern
   ```

### Daily Session Startup

1. Power on engraver (**Important:** Don't power cycle during session)
2. Manually position laser at jig reference point
3. Set work zero:
   ```bash
   python main.py --set-zero
   ```
4. Verify positioning with preview:
   ```bash
   python main.py --preview
   ```
5. If preview looks good, engrave:
   ```bash
   python main.py --engrave
   ```

### Re-burn / Multi-Pass Workflow

**Scenario:** Want to engrave same pencil twice for darker result

**Option 1: Immediate re-burn**
```bash
# First burn
python main.py --engrave

# Motors stay energized automatically (if $1=255)
# Position is maintained

# Second burn immediately
python main.py --engrave
```

**Option 2: Verify between burns**
```bash
# First burn
python main.py --engrave

# Preview to verify alignment still good
python main.py --preview --no-return

# Second burn
python main.py --engrave
```

**Option 3: Pause between burns**
```bash
# First burn
python main.py --engrave

# Lock position while checking result, swapping pencils, etc.
python main.py --lock
# Motors stay energized
# Press Ctrl+C when ready to continue

# Second burn
python main.py --engrave
```

### Configuration Adjustments

```bash
# Edit config.yaml (spacing, offsets, fonts, etc.)
# Example: Change pencil_spacing from 10.0 to 9.75

# Preview changes before engraving
python main.py --preview

# If preview looks good, engrave
python main.py --engrave
```

### Font Type Comparison

```bash
# Try Hershey font (faster, cleaner for Latin text)
# Edit config.yaml: font_type: "hershey"
python main.py --preview

# Compare with TTF
# Edit config.yaml: font_type: "ttf"
python main.py --preview

# Choose preferred option and engrave
python main.py --engrave
```

---

## Technical Specifications

### GRBL Communication

**Key Commands:**
- `G0`: Rapid positioning (laser off in laser mode)
- `G1`: Linear interpolation (laser on if M3/M4 active)
- `M3`: Laser on (constant power)
- `M4`: Laser on (dynamic power, speed-compensated) - **Recommended**
- `M5`: Laser off
- `S[value]`: Laser power (0 to `$30` max, typically 1000)
- `F[value]`: Feed rate (mm/min)
- `G10 L20 P0 X0 Y0`: Set current position as work zero
- `?`: Status query (returns position, state)
- `$$`: Settings query (returns all $ settings)
- `$N=value`: Set GRBL parameter (e.g., `$1=255`)
- `!`: Feed hold (emergency pause)
- `~`: Resume
- Ctrl+X: Soft reset

**Protocol:**
- Send command, wait for 'ok' response before next command
- Handle timeouts (default 5 seconds)
- Parse status responses for position and state
- Parse settings responses for $ parameters
- Handle alarm states

**Status Query Response Format:**
```
<Idle|WPos:50.000,100.000,0.000|FS:0,0>
```
Parse: state (Idle/Run/Hold/Alarm), work position (WPos), machine position (MPos)

**Settings Query Response Format:**
```
$0=10
$1=255
$2=0
...
$30=1000
$31=0
$32=1
...
ok
```
Parse each line as key=value pair

### Vector Text Rendering

#### TTF/OTF Pipeline

1. Load TTF/OTF font file using fontTools or freetype-py
2. For each character, extract glyph outline (Bezier curves + control points)
3. Linearize Bezier curves into line segments (tolerance ~0.1mm)
4. Scale to configured font_size (mm)
5. Position glyphs with appropriate spacing
6. Calculate bounding boxes
7. Return as list of Path objects

**Libraries:**
- **fonttools** (recommended) or **freetype-py**
- Extract outlines as series of move/line/curve commands
- Convert cubic/quadratic Bezier curves to linear segments

#### Hershey Pipeline

1. Load .jhf (or similar) Hershey font file
2. Parse stroke definitions into lookup table
3. For each character in text:
   - Retrieve stroke coordinate list from lookup table
   - Scale coordinates to configured font_size
   - Translate to position in text layout
4. Handle pen-up indicators between disconnected strokes
5. Calculate bounding boxes
6. Return as list of Path objects (same format as TTF)

**Hershey File Parsing:**
- Identify format (.jhf, .hmp, etc.)
- Parse character encoding and coordinate data
- Handle pen-up commands (moves without drawing)
- Normalize coordinate system (typically -8 to +8 range in font, scale to mm)
- Build character → strokes lookup table

### Path Representation

**Unified format for both Hershey and TTF:**

```python
@dataclass
class Point:
    x: float  # millimeters
    y: float  # millimeters

@dataclass
class Path:
    points: List[Point]  # Sequential coordinates
    closed: bool         # True if path should return to start point
    pen_up: bool         # False = draw, True = rapid move

@dataclass
class BoundingBox:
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
```

**Path Characteristics:**
- **Hershey:** Single-line strokes, pen_up=False for drawn segments
- **TTF:** Closed outline paths, pen_up=False, closed=True for filled characters
- Both types can be mixed in same job

### G-code Generation

**Structure for TTF (Outline Rendering):**
```gcode
G21                    ; Units: mm
G90                    ; Absolute positioning
M4                     ; Laser dynamic power mode (recommended)
F1000                  ; Feed rate (mm/min)
S0                     ; Laser off initially

G0 X5.5 Y10.0          ; Rapid to start (laser off)
S500                   ; Set laser power (50% of 1000)
G1 X6.0 Y10.5 F1000    ; Trace outline with laser on
G1 X7.0 Y10.0
G1 X5.5 Y10.0          ; Close path
S0                     ; Laser off
G0 X8.0 Y10.0          ; Rapid to next path start

S500                   ; Laser on for next path
G1 X9.0 Y11.0
...

S0                     ; Laser off
M5                     ; Disable laser
G0 X50.0 Y100.0        ; Return to park position
```

**Structure for Hershey (Stroke Rendering):**
```gcode
G21                    ; Units: mm
G90                    ; Absolute positioning
M4                     ; Laser dynamic power mode
F1000                  ; Feed rate
S0                     ; Laser off

G0 X5.5 Y10.0          ; Rapid to stroke start
S500                   ; Laser power 50%
G1 X6.0 Y11.0 F1000    ; Draw stroke
G1 X7.0 Y10.5
S0                     ; Laser off at stroke end
G0 X7.5 Y9.5           ; Rapid to next stroke (pen-up)

S500                   ; Laser on
G1 X8.5 Y11.0          ; Next stroke
...

S0                     ; Laser off
M5                     ; Disable laser
G0 X50.0 Y100.0        ; Return to park
```

**Power Calculation:**
```python
def calculate_s_value(power_percent: float, max_power: int) -> int:
    """Convert power percentage to GRBL S-value"""
    return int((power_percent / 100.0) * max_power)

# Example:
# power_percent = 50 (from config.yaml)
# max_power = 1000 (from GRBL $30 setting)
# S-value = 500
```

**G-code Optimization:**
- Remove redundant S and F commands (only change when value changes)
- Combine consecutive G1 moves in same direction
- Minimize G0 rapid moves by grouping nearby paths
- Use relative positioning (G91) where beneficial

### Multi-Pencil Layout

For N pencils with spacing S (mm):

```
Pencil 0: Y = jig_origin_y + offset_y
Pencil 1: Y = jig_origin_y + offset_y + S
Pencil 2: Y = jig_origin_y + offset_y + 2*S
...
Pencil N-1: Y = jig_origin_y + offset_y + (N-1)*S
```

Text starts at:
```
X = jig_origin_x + offset_x + text_offset_x
Y = pencil_y + text_offset_y
```

Each pencil gets independent text from corresponding line in pencils.txt (0-indexed).

### State Management

**On CLI Startup:**

1. Load state file (if exists)
2. Query GRBL settings with `$$`
3. Verify `$1=255` and `$32=1` (critical)
4. Query GRBL current position with `?`
5. Compare GRBL position with state.last_position
6. Calculate drift distance
7. Check for power cycle (GRBL at 0,0,0 but state shows different)
8. Display status:
   - ✓ Position verified (drift < 0.01mm)
   - ⚠ Small drift (< max_position_drift)
   - ❌ Large drift or power cycle detected

**After Operations:**

1. Query GRBL final position
2. Update state.last_position
3. Update state.grbl_state.settings
4. Save state file
5. If return_after_operation enabled, move to park position
6. Query position again to verify

**Power Cycle Detection:**

```python
def detect_power_cycle(grbl_pos: Position, state: State) -> bool:
    """
    Detect if GRBL was power cycled
    
    Indicators:
    - GRBL reports (0, 0, 0)
    - State file shows non-zero last position
    - Settings may have changed from defaults
    """
    if (grbl_pos.x == 0 and grbl_pos.y == 0 and 
        (state.last_position.x != 0 or state.last_position.y != 0)):
        return True
    return False
```

**Handling Power Cycle:**
- Mark position_reliable = False in state
- Display error message with clear instructions
- Require user to run `--set-zero` before continuing
- Increment power_cycle_count
- Update last_power_on timestamp

### Bounds Checking

**Pre-Flight Validation:**

1. Calculate total work area needed:
   ```python
   width = (num_pencils - 1) * pencil_spacing + max_text_width + 2*margin
   height = pencil_length + 2*margin
   ```

2. Verify all paths fit within software limits:
   ```python
   for path in all_paths:
       for point in path.points:
           if point.x < min_x or point.x > max_x:
               raise BoundsError(...)
           if point.y < min_y or point.y > max_y:
               raise BoundsError(...)
   ```

3. Check with safety margin:
   ```python
   safe_min_x = min_x + boundary_margin
   safe_max_x = max_x - boundary_margin
   # Similar for Y
   ```

4. Display job summary:
   ```
   Job Summary:
     Pencils: 5
     Work area: 48.5mm × 190.0mm
     Position: (50.0, 100.0) to (98.5, 290.0)
     Estimated time: 3 minutes 42 seconds
     Total distance: 2,145mm
   
   Bounds check: PASS ✓
   ```

5. Prompt for confirmation if enabled

---

## Multi-Language Support

### Character Set Coverage

**TTF/OTF Fonts:**
- Latin scripts: ✓ Full support (English, Spanish, French, German, etc.)
- Cyrillic: ✓ Full support (Russian, Ukrainian, Serbian, Bulgarian)
- Greek: ✓ Full support
- CJK: ✓ Full support (Chinese, Japanese, Korean - with appropriate fonts)
- Arabic: ✓ Basic support (full support requires text shaping - Phase 2)
- Hebrew: ✓ Basic support (full support requires text shaping - Phase 2)

**Hershey Fonts:**
- Latin scripts: ✓ Full support
- Cyrillic: ✓ Available in Cyrillic-specific fonts
- Greek: ✓ Available in Greek-specific fonts
- CJK: ✗ Very limited or none
- Arabic: ✗ Not available
- Hebrew: ✗ Not available

### Font Selection Strategy

**Manual Selection (Explicit):**
```yaml
font_type: "hershey"  # or "ttf"
```

**Auto Selection (Recommended):**
```yaml
font_type: "auto"
```

Auto-selection logic:
1. Analyze text to detect primary script (via Unicode ranges)
2. If Latin/Cyrillic/Greek → prefer Hershey (faster engraving)
3. If CJK/Arabic/Hebrew → use TTF (required for coverage)
4. If Hershey not configured for detected script → fall back to TTF
5. If neither font type supports script → error with suggestion

### Font Requirements

**Hershey Fonts:**

Download from:
- https://github.com/kamalmostafa/hershey-fonts (comprehensive collection)
- https://emergent.unpythonic.net/software/hershey (original digitization)

Recommended fonts:
- `hershey_simplex.jhf` - Simple Roman (best default for Latin)
- `hershey_complex.jhf` - Detailed Roman with serifs
- `hershey_script.jhf` - Cursive/handwriting style
- `hershey_cyrillic.jhf` - Cyrillic characters
- `hershey_greek.jhf` - Greek characters
- `hershey_gothic_german.jhf` - Gothic/blackletter

**TTF/OTF Fonts (Google Noto):**

Download from: https://fonts.google.com/noto

Recommended fonts:
- `NotoSans-Regular.ttf` - Latin, Cyrillic, Greek (~800 languages)
- `NotoSansCJK-Regular.ttf` - Chinese, Japanese, Korean (large file ~15-20MB)
- `NotoNaskhArabic-Regular.ttf` - Arabic
- `NotoSansHebrew-Regular.ttf` - Hebrew

All Noto fonts are free and open source (SIL Open Font License).

### Script Detection Algorithm

Detect primary script via Unicode code point ranges:

```python
def detect_script(text: str) -> str:
    """
    Detect primary script in text
    Returns: 'latin', 'cyrillic', 'greek', 'cjk', 'arabic', 'hebrew', or 'unknown'
    """
    
    script_counts = {
        'latin': 0,
        'cyrillic': 0,
        'greek': 0,
        'cjk': 0,
        'arabic': 0,
        'hebrew': 0
    }
    
    for char in text:
        if char.isspace():
            continue
        
        code = ord(char)
        
        # Latin (Basic + Extended)
        if (0x0041 <= code <= 0x007A) or (0x00C0 <= code <= 0x00FF):
            script_counts['latin'] += 1
        
        # Cyrillic
        elif 0x0400 <= code <= 0x04FF:
            script_counts['cyrillic'] += 1
        
        # Greek
        elif 0x0370 <= code <= 0x03FF:
            script_counts['greek'] += 1
        
        # CJK (Chinese, Japanese, Korean)
        elif (0x4E00 <= code <= 0x9FFF or    # CJK Unified Ideographs
              0x3040 <= code <= 0x309F or    # Hiragana
              0x30A0 <= code <= 0x30FF or    # Katakana
              0xAC00 <= code <= 0xD7AF):     # Hangul
            script_counts['cjk'] += 1
        
        # Arabic
        elif 0x0600 <= code <= 0x06FF:
            script_counts['arabic'] += 1
        
        # Hebrew
        elif 0x0590 <= code <= 0x05FF:
            script_counts['hebrew'] += 1
    
    # Return script with most characters
    max_script = max(script_counts, key=script_counts.get)
    if script_counts[max_script] == 0:
        return 'unknown'
    return max_script
```

### UTF-8 Handling

**Critical Requirements:**
- All text files MUST be UTF-8 encoded
- Python file operations MUST specify `encoding='utf-8'`
- Python 3 strings are Unicode by default (good!)

**Reading pencils.txt:**
```python
with open('pencils.txt', 'r', encoding='utf-8') as f:
    lines = [line.strip() for line in f if line.strip()]
```

**Verification:**
```bash
# Check file encoding
file pencils.txt
# Should show: "UTF-8 Unicode text"

# Convert if needed
iconv -f ISO-8859-1 -t UTF-8 input.txt > output.txt
```

### Hershey vs TTF Comparison

| Feature | Hershey | TTF/OTF |
|---------|---------|---------|
| **Rendering Speed** | Faster (direct strokes) | Slower (outline conversion) |
| **Engraving Speed** | Faster (less laser travel) | Slower (more paths) |
| **File Size** | Small (~10-100 KB) | Large (~500KB-20MB for CJK) |
| **Character Coverage** | Limited (Latin/Cyrillic/Greek) | Comprehensive (all scripts) |
| **Visual Style** | Technical, clean, classic | Modern, varied, filled |
| **Complexity** | Simple (polylines) | Complex (Bezier curves) |
| **Best For** | English names, technical text | Multi-language, CJK text |

**Recommendation:**
- **Default to Hershey** for Latin text (faster, cleaner, classic look)
- **Auto-switch to TTF** for CJK/Arabic/Hebrew (required)
- **Allow user override** via config for aesthetic preference

---

## Safety & Error Handling

### Critical Safety Features

1. **Software Bounds Enforcement:** Never allow moves outside configured limits
2. **GRBL Settings Verification:** Require $1=255 and $32=1 (critical for safety and accuracy)
3. **Pre-Flight Validation:** Check entire job before sending any G-code
4. **User Confirmation:** Prompt before engraving (unless --yes flag)
5. **Emergency Stop:** Handle Ctrl+C gracefully (feed hold + soft reset)
6. **Position Verification:** Detect mismatches and power cycles
7. **Power Cycle Detection:** Prevent engraving with lost position

### Error Categories & Handling

**1. GRBL Configuration Errors (CRITICAL)**

Examples:
- `$1 != 255` (motors will de-energize)
- `$32 != 1` (laser will burn during rapids)

Handling:
```
❌ GRBL CONFIGURATION ERROR
===========================

CRITICAL: $1 (step idle delay) must be 255
  Current value: 25
  Required: 255 (motors always energized)
  Risk: Position WILL drift between operations

CRITICAL: $32 (laser mode) must be 1
  Current value: 0
  Required: 1
  Risk: Laser will burn during rapid moves!

CANNOT CONTINUE - Configuration unsafe

Fix: Run 'python main.py --configure-grbl' (automatic)
  Or manually send to GRBL:
    $1=255
    $32=1

Aborted.
```

**2. Hardware Communication Errors**

Examples:
- Cannot open serial port
- GRBL not responding
- GRBL in alarm state
- Timeout waiting for response

Handling:
```
ERROR: Cannot open serial port /dev/ttyUSB0
  Device not found

Check:
  - Engraver is powered on
  - USB cable is connected
  - Correct port in config.yaml
  - Linux: Add user to 'dialout' group
  - Try: ls /dev/tty* (Linux/Mac) or Device Manager (Windows)

Aborted.
```

**3. Position Loss / Power Cycle**

Detection:
- GRBL reports (0, 0, 0)
- State file shows different position
- Settings changed from expected values

Handling:
```
❌ POSITION LOST - POWER CYCLE DETECTED
========================================

GRBL position: (0.0, 0.0)
Expected position: (50.0, 100.0)

Your work zero has been LOST.

Required actions:
  1. Manually position laser at jig reference point
  2. Run: python main.py --set-zero
  3. Run: python main.py --preview
  4. Run: python main.py --engrave

Position marked as unreliable.
Aborted.
```

**4. Bounds Violations**

Examples:
- Job exceeds work area
- Individual path point outside limits
- Negative coordinates beyond min limits

Handling:
```
ERROR: Job exceeds work area limits

Required work area:
  Width:  55.0mm (5 pencils × 10mm spacing + text)
  Height: 190.0mm (pencil length)
  Position: (50.0, 100.0) to (105.0, 290.0)

Configured limits:
  X: -10.0 to 100.0 (total: 110.0mm)
  Y: -10.0 to 200.0 (total: 210.0mm)

PROBLEM: X exceeds maximum by 5.0mm

Solutions:
  - Reduce number of pencils (5 → 4)
  - Reduce pencil spacing (10.0mm → 9.0mm)
  - Reduce font size (3.0mm → 2.5mm)
  - Increase max_x limit (if safe for your frame)
  - Adjust jig_origin_x position

Aborted.
```

**5. Input File Errors**

Examples:
- pencils.txt not found
- pencils.txt not UTF-8 encoded
- Empty pencils.txt
- Font file missing or corrupt

Handling:
```
ERROR: Text file not found: pencils.txt

Create a text file with one line per pencil:
  - File must be UTF-8 encoded
  - One line of text per pencil
  - Empty lines are skipped

Example:
  Steve Johnson
  María García
  田中太郎

Aborted.
```

**6. Font Errors**

Examples:
- Font file not found
- Character not in font
- Font file corrupt or wrong format
- Script not supported by selected font

Handling:
```
ERROR: Character '中' not found in font hershey_simplex.jhf

The text contains CJK characters but Hershey fonts don't support CJK.

Solutions:
  1. Use TTF font instead:
     Edit config.yaml: font_type: "ttf"
     
  2. Use auto font selection:
     Edit config.yaml: font_type: "auto"
     
  3. Download Noto Sans CJK font:
     https://fonts.google.com/noto

Aborted.
```

### Error Message Best Practices

**Requirements:**
- State problem clearly and specifically
- Explain impact/risk when relevant
- Provide concrete, actionable solutions
- List multiple options when applicable
- Avoid jargon and technical terms when simpler words work
- Use consistent formatting (ERROR/WARNING/INFO prefixes)

**Good Example:**
```
ERROR: Cannot open serial port /dev/ttyUSB0
  Device not found

Check:
  - Engraver is powered on
  - USB cable is connected
  - Correct port in config.yaml
```

**Bad Example:**
```
SerialException: [Errno 2] No such file or directory: '/dev/ttyUSB0'
```

### Emergency Stop Handler

During engraving operations, catch Ctrl+C (SIGINT):

```python
import signal
import sys

def emergency_stop_handler(signum, frame):
    """Handle Ctrl+C during operations"""
    print()
    print("=" * 50)
    print("EMERGENCY STOP TRIGGERED")
    print("=" * 50)
    
    # Send feed hold immediately
    try:
        grbl.send_immediate('!')
        print("Feed hold sent...")
        
        # Wait briefly
        time.sleep(0.5)
        
        # Soft reset
        grbl.reset()
        print("GRBL reset")
        
    except Exception as e:
        print(f"Error during emergency stop: {e}")
    
    print()
    print("Laser stopped")
    print("Position may have been lost")
    print("Recommended: Run 'python main.py --position' to verify")
    print()
    
    sys.exit(130)  # Standard exit code for SIGINT

# Register handler
signal.signal(signal.SIGINT, emergency_stop_handler)
```

### Pre-Flight Checklist

Before engraving, perform comprehensive validation:

**Checklist:**
1. ✓ GRBL connection active
2. ✓ GRBL settings correct ($1=255, $32=1)
3. ✓ Work zero set (recently, not stale)
4. ✓ Position verified (matches state file)
5. ✓ No power cycle detected
6. ✓ Bounds check passed
7. ✓ Font files loadable
8. ✓ All characters renderable
9. ✓ Estimated time reasonable
10. ✓ User confirmation (if enabled)

Display summary before proceeding:
```
Pre-flight Check: PASSED ✓
===========================

Job Details:
  Pencils: 5
  Text source: pencils.txt
  Font: hershey_simplex.jhf (Hershey)
  Work area: 48.5mm × 190.0mm
  Position: (50.0, 100.0) to (98.5, 290.0)
  Estimated time: 3 minutes 42 seconds
  Total distance: 2,145mm

GRBL Status:
  Connection: Active
  State: Idle
  Settings: $1=255 ✓  $32=1 ✓
  Position: (50.0, 100.0) - verified ✓
  
Proceed with engraving? (y/n): 
```

---

## Implementation Dependencies

### Required Python Libraries

**Core:**
```
pyserial>=3.5      # GRBL serial communication
PyYAML>=6.0        # Config file parsing
```

**For TTF/OTF Font Support:**
```
fonttools>=4.0     # Font loading and outline extraction
```

*Alternative:*
```
freetype-py>=2.0   # Alternative to fonttools
```

**For Hershey Font Support:**
- No additional library required (implement custom parser)
- Or check PyPI for `hersheypy` or similar (if available)

### Optional Development Tools

```
pytest>=7.0        # Testing framework
flake8>=6.0        # Code linting
mypy>=1.0          # Type checking
black>=23.0        # Code formatting
```

### Python Version

**Minimum:** Python 3.8 (for dataclasses, type hints, f-strings)
**Recommended:** Python 3.10 or 3.11

### Platform Compatibility

**Linux:**
- Serial port: `/dev/ttyUSB0`, `/dev/ttyACM0`, etc.
- Permissions: Add user to `dialout` group
  ```bash
  sudo usermod -a -G dialout $USER
  # Log out and back in for changes to take effect
  ```

**macOS:**
- Serial port: `/dev/cu.usbserial-*`, `/dev/cu.wchusbserial*`
- May need to install drivers for CH340/FTDI chips

**Windows:**
- Serial port: `COM3`, `COM4`, etc.
- Find port in Device Manager → Ports (COM & LPT)
- May need CH340/CH341 drivers from manufacturer

### Installation

**Example setup:**
```bash
# Clone or download project
cd pencil-engraver

# Create virtual environment (recommended)
python3 -m venv venv
source venv/bin/activate  # Linux/Mac
# or: venv\Scripts\activate  # Windows

# Install dependencies
pip install -r requirements.txt

# Download fonts
mkdir -p fonts/hershey fonts/ttf
# Download Hershey fonts from GitHub
# Download Noto fonts from Google Fonts

# Configure
cp config.example.yaml config.yaml
# Edit config.yaml with your machine settings

# Test connection
python main.py --check-grbl-settings
```

---

## Deliverables

### Minimum Viable Product (MVP)

**Core Functionality:**
1. ✓ Functional CLI with all specified commands
2. ✓ GRBL communication (send commands, query status, query settings)
3. ✓ GRBL settings verification and configuration ($1, $32 checks)
4. ✓ Hershey font rendering (stroke-based)
5. ✓ TTF/OTF font rendering (outline-based)
6. ✓ Font type selection (manual or auto-detection based on script)
7. ✓ G-code generation for both stroke and outline paths
8. ✓ Multi-pencil support with independent text
9. ✓ Preview mode (extents + centerlines, low power)
10. ✓ Interactive positioning mode with position lock
11. ✓ State management with position verification
12. ✓ Power cycle detection and handling
13. ✓ Bounds checking and pre-flight validation
14. ✓ Multi-language support (UTF-8, script detection, font selection)
15. ✓ Comprehensive error handling with helpful messages
16. ✓ Configuration via YAML
17. ✓ Emergency stop handling (Ctrl+C)

**Files to Deliver:**
- All source files in `src/` directory
- `main.py` (CLI entry point)
- `config.example.yaml` (example configuration with comments)
- `README.md` (quick start guide, installation, basic usage)
- `requirements.txt` (Python dependencies)

### Documentation

**README.md should include:**
- Project description
- Installation instructions (dependencies, fonts)
- GRBL configuration requirements ($1=255, $32=1)
- Quick start guide
- Basic usage examples
- Link to full design document
- Troubleshooting basics

**config.example.yaml should include:**
- Heavily commented example configuration
- Explanations for each setting
- Platform-specific notes (serial port names)
- Safety warnings (bounds settings)
- Examples for both Hershey and TTF configurations

**Example pencils.txt files:**
- `examples/basic.txt` - Simple Latin text
- `examples/multilingual.txt` - Various scripts
- `examples/test.txt` - Full character set test

### Testing

**Test Files:**
- Unit tests for each module (pytest)
- Mock GRBL controller for testing without hardware
- Test font files (small Hershey and TTF samples)
- Test text files with various scripts

**Calibration Tools:**
- Ruler pattern generation (verify 10mm = 10mm actual)
- Grid pattern (general calibration)
- Font size test (1mm, 2mm, 3mm, 4mm, 5mm text)
- Power test (lines at various power levels)
- Speed test (lines at various speeds)

---

## Implementation Notes

### Code Organization

**General Principles:**
- Use type hints throughout (PEP 484)
- Write docstrings for all public functions/classes (PEP 257)
- Keep functions focused and testable (single responsibility)
- Follow PEP 8 style conventions
- Use dataclasses for structured data
- Implement comprehensive logging

**Example Function Signature:**
```python
def verify_grbl_settings(
    grbl: GRBLController,
    required_settings: Dict[str, str]
) -> VerificationResult:
    """
    Verify critical GRBL settings match required values.
    
    Args:
        grbl: Active GRBL controller instance
        required_settings: Dict of setting_name -> required_value
    
    Returns:
        VerificationResult with pass/fail status, errors, warnings
    
    Raises:
        CommunicationError: If cannot query GRBL
    """
    # Implementation...
```

**Dataclass Examples:**
```python
from dataclasses import dataclass
from typing import List, Optional
from datetime import datetime

@dataclass
class Position:
    x: float
    y: float
    z: float = 0.0
    timestamp: Optional[datetime] = None

@dataclass
class GRBLSettings:
    step_idle_delay: int  # $1
    max_spindle: int      # $30
    min_spindle: int      # $31
    laser_mode: int       # $32
    accel_x: float        # $120
    accel_y: float        # $121

@dataclass
class VerificationResult:
    passed: bool
    errors: List[str]
    warnings: List[str]
    settings: Dict[str, str]
```

### Logging

Implement logging throughout:

```python
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('pencil_engraver.log'),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)

# Usage
logger.info("Starting engraving job")
logger.debug(f"Generated {len(paths)} paths from text")
logger.warning("Position drift detected: 0.5mm")
logger.error("GRBL connection failed")
logger.critical("$1 setting incorrect - cannot proceed")
```

**Log Levels:**
- **DEBUG:** Detailed diagnostic information (G-code commands, path coordinates)
- **INFO:** General informational messages (operation start/complete, settings verified)
- **WARNING:** Warning messages (small drift, non-critical issues)
- **ERROR:** Error messages (operation failed, recoverable issues)
- **CRITICAL:** Critical errors (unsafe configuration, unrecoverable issues)

### Font Rendering Strategy

**Unified Interface:**

Both `hershey_renderer` and `ttf_renderer` should implement the same interface:

```python
class FontRenderer(ABC):
    @abstractmethod
    def load_font(self, font_path: str) -> None:
        """Load font file"""
        pass
    
    @abstractmethod
    def render_text(
        self, 
        text: str, 
        font_size: float,
        char_spacing: float = 0.0
    ) -> List[Path]:
        """
        Render text to vector paths
        
        Returns:
            List of Path objects representing the text
        """
        pass
    
    @abstractmethod
    def get_text_bounds(self, text: str, font_size: float) -> BoundingBox:
        """Calculate bounding box for text"""
        pass
```

**TextRenderer (main interface) delegates to specific renderers:**

```python
class TextRenderer:
    def __init__(self, config: Config):
        self.config = config
        self.hershey_renderer = None
        self.ttf_renderer = None
    
    def render_text(self, text: str) -> List[Path]:
        """Render text using appropriate renderer"""
        
        # Determine font type
        font_type = self._select_font_type(text)
        
        if font_type == 'hershey':
            if not self.hershey_renderer:
                self.hershey_renderer = HersheyRenderer(self.config.hershey_font)
            return self.hershey_renderer.render_text(text, self.config.font_size)
        
        else:  # ttf
            if not self.ttf_renderer:
                self.ttf_renderer = TTFRenderer(self.config.ttf_font)
            return self.ttf_renderer.render_text(text, self.config.font_size)
    
    def _select_font_type(self, text: str) -> str:
        """Select font type based on config and text content"""
        
        if self.config.font_type in ['hershey', 'ttf']:
            return self.config.font_type
        
        # Auto-select
        script = detect_script(text)
        if script in ['latin', 'cyrillic', 'greek']:
            return 'hershey'  # Faster for these scripts
        else:
            return 'ttf'  # Required for CJK, Arabic, Hebrew
```

### G-code Optimization

**Opportunities:**
1. Remove redundant S and F commands (only change when value changes)
2. Combine consecutive G1 moves in same direction
3. Group nearby paths to minimize G0 rapid moves
4. Use relative positioning (G91) where beneficial

**Example:**

Unoptimized:
```gcode
S500
F1000
G1 X10.0 Y10.0
S500
F1000
G1 X11.0 Y10.0
S500
F1000
G1 X12.0 Y10.0
```

Optimized:
```gcode
S500 F1000
G1 X10.0 Y10.0
G1 X11.0 Y10.0
G1 X12.0 Y10.0
```

### Performance Considerations

**Font Loading:**
- Load fonts once at startup
- Cache loaded fonts in memory
- Don't reload for each pencil/operation

**Glyph Rendering:**
- Cache rendered glyphs if same text repeated
- Pre-calculate bounding boxes
- Simplify paths (reduce points) where acceptable

**Serial Communication:**
- Use threading for async status queries during long operations
- Buffer commands when possible (respect GRBL buffer size)
- Implement timeout/retry logic

**State File:**
- Only save state after significant operations
- Use atomic writes (write to temp, then rename)
- Don't save on every position query

### Security Considerations

**Input Validation:**
- Sanitize all user inputs (file paths, serial port names)
- Validate configuration values (ranges, types, existence)
- Check for directory traversal in file paths
- Limit string lengths

**Serial Communication:**
- Only send validated G-code
- Escape or reject special characters in text
- Rate limit commands (don't overwhelm GRBL)

**State File:**
- Validate JSON structure on load
- Handle corrupted files gracefully
- Don't trust timestamps blindly
- Use safe file operations (no eval, no exec)

---

## Success Criteria

The implementation is successful when it meets these criteria:

### Functional Requirements

1. ✓ Reliably engraves text on single pencil with correct positioning
2. ✓ Engraves multiple pencils in parallel with independent text
3. ✓ Supports both Hershey and TTF fonts with appropriate auto-selection
4. ✓ Supports multiple languages (Latin via Hershey, CJK via TTF minimum)
5. ✓ Verifies and requires correct GRBL settings ($1=255, $32=1)
6. ✓ Detects power cycles and prevents operation with lost position
7. ✓ Maintains position accuracy across operations (motors stay energized)

### Safety Requirements

8. ✓ Provides safe operation on budget hardware without limit switches
9. ✓ Bounds checking prevents crashes into frame edges
10. ✓ Emergency stop (Ctrl+C) works reliably and safely
11. ✓ Never allows laser to fire during setup/positioning (laser mode enforcement)
12. ✓ Warns clearly about dangerous configurations

### Usability Requirements

13. ✓ State management prevents position confusion across CLI invocations
14. ✓ Preview mode accurately shows what will be engraved
15. ✓ Positioning mode allows quick alignment and setup
16. ✓ Error messages are clear, specific, and helpful
17. ✓ Commands are intuitive and well-documented

### Quality Requirements

18. ✓ Hershey fonts produce clean single-line engraving
19. ✓ TTF fonts produce proper outline engraving
20. ✓ Multi-language text renders correctly (no garbled characters)
21. ✓ Position accuracy within 0.1mm for repeated operations
22. ✓ No position drift during normal operation

### Testing Criteria

23. ✓ Can engrave Latin text and re-burn same position accurately
24. ✓ Can engrave CJK text with TTF fonts
25. ✓ Preview matches actual engraving position
26. ✓ Position lock maintains accuracy during pauses
27. ✓ Power cycle detection prevents misaligned burns

---

## Appendix: Quick Reference

### Essential GRBL Settings

```
$1=255    # Motors always energized (REQUIRED)
$32=1     # Laser mode enabled (REQUIRED)
$30=1000  # Max laser power (informational)
$31=0     # Min laser power (informational)
$120=500  # X acceleration (informational)
$121=500  # Y acceleration (informational)
```

### Common Serial Ports

**Linux:** `/dev/ttyUSB0`, `/dev/ttyACM0`  
**macOS:** `/dev/cu.usbserial-*`  
**Windows:** `COM3`, `COM4`, etc.

### Font File Locations

**Hershey:** `fonts/hershey/*.jhf`  
**TTF:** `fonts/ttf/*.ttf`

### Configuration Defaults

```yaml
font_type: "hershey"           # Fastest for Latin text
font_size: 3.0                 # mm
pencil_spacing: 9.75           # mm
engraving_power: 50            # percent
preview_power: 5               # percent
require_position_hold: true    # $1=255 required
detect_power_cycle: true       # Check on startup
```

### Workflow Summary

**Daily Session:**
1. Power on → Position laser → `--set-zero`
2. `--preview` → Verify → `--engrave`

**Re-burn:**
1. First pass → `--engrave`
2. (Optional: `--lock` to hold position)
3. Second pass → `--engrave`

**First-Time Setup:**
1. `--configure-grbl` → Set $1=255, $32=1
2. Update config.yaml with machine limits
3. `--test-bounds` → Verify safe
4. `--position` → Find jig location, save
5. `--calibration-pattern` → Verify accuracy

---

**Document Version:** 1.2  
**Purpose:** Complete implementation specification for claude.code  
**Status:** Ready for implementation  
**Changes from 1.1:**
- Added position-hold as default requirement
- Added GRBL settings verification and configuration
- Added power cycle detection
- Added position lock feature
- Expanded safety and error handling sections
- Made motor holding ($1=255) mandatory, not optional

---

End of Document
