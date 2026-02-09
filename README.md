# GRBL Pencil Engraver

Command-line tool for engraving text on pencils using GRBL-based laser engravers.

## Features

- **Vector text rendering** from Hershey stroke fonts or TTF/OTF outline fonts
- **Multi-language support** (Latin, Cyrillic, CJK, Arabic, Hebrew, etc.)
- **Multiple pencils** in parallel with independent text per pencil
- **Interactive positioning** with keyboard control
- **Preview mode** with low-power alignment guides
- **State management** with position verification and power cycle detection
- **Safety features** - software bounds checking, GRBL settings verification
- **Position stability** - motors stay energized to prevent drift

## Requirements

- Python 3.8+
- GRBL-based laser engraver (via USB serial)
- Linux operating system

## Installation

1. Clone or download this repository:
```bash
cd ~/AI
git clone <repository-url> grbl-pencil
cd grbl-pencil
```

2. Create virtual environment (recommended):
```bash
python3 -m venv venv
source venv/bin/activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Add user to dialout group (for serial port access):
```bash
sudo usermod -a -G dialout $USER
# Log out and back in for changes to take effect
```

5. Download fonts:

**Hershey fonts** (recommended for Latin text - fast, clean):
```bash
mkdir -p fonts/hershey
# Download from: https://github.com/kamalmostafa/hershey-fonts
# Place .jhf files in fonts/hershey/
```

**Noto TTF fonts** (for CJK and other scripts):
```bash
mkdir -p fonts/ttf
# Download from: https://fonts.google.com/noto
# Recommended: NotoSans-Regular.ttf, NotoSansCJK-Regular.ttf
```

6. Create configuration:
```bash
cp config.example.yaml config.yaml
# Edit config.yaml with your machine settings
```

## Quick Start

### First-Time Setup

1. **Configure GRBL settings** (critical for safety and accuracy):
```bash
python main.py --configure-grbl
```

This sets:
- `$1=255` - Motors always energized (prevents position drift)
- `$32=1` - Laser mode enabled (laser off during rapid moves)

2. **Verify configuration**:
```bash
python main.py --verify
```

3. **Test work area bounds** (optional but recommended):
```bash
python main.py --test-bounds
```

4. **Find jig position**:
```bash
python main.py --position
```

Use arrow keys to position laser at your pencil jig reference point, then:
- Press `s` to save as jig origin
- Press `z` to set work zero
- Press `q` to quit

### Daily Workflow

1. **Power on engraver** (don't power cycle during session!)

2. **Manually position laser** at your jig reference point

3. **Set work zero**:
```bash
python main.py --set-zero
```

4. **Create text file** (`pencils.txt`):
```
Steve Johnson
María García
田中太郎
```

5. **Preview** to verify alignment:
```bash
python main.py --preview
```

6. **Engrave**:
```bash
python main.py --engrave
```

## Configuration

Edit `config.yaml` to customize:

**Machine Settings:**
- `port` - Serial port (e.g., `/dev/ttyUSB0`)
- `max_x`, `max_y`, `min_x`, `min_y` - Work area limits (critical!)

**Font Settings:**
- `font_type` - "hershey" (fast), "ttf" (comprehensive), or "auto"
- `font_size` - Text height in mm
- `pencil_spacing` - Distance between pencil centers (mm)

**Laser Settings:**
- `engraving_power` - Laser power percentage (0-100)
- `preview_power` - Low power for alignment (0-100)

See `config.example.yaml` for full documentation.

## Commands

### GRBL Configuration
```bash
--check-grbl-settings   # Display and verify GRBL settings
--configure-grbl        # Configure GRBL with recommended settings
```

### Positioning
```bash
--position              # Interactive positioning mode
--set-zero              # Set current position as work zero
--jog X10 Y5            # Manual jog (+10mm X, +5mm Y)
--goto-zero             # Move to work zero
--goto-jig              # Move to jig origin
--lock                  # Position lock (keep motors energized)
```

### Preview & Engraving
```bash
--preview                   # Preview all pencils
--preview --pencil 0        # Preview specific pencil
--engrave                   # Engrave all pencils
--engrave --pencil 2        # Engrave specific pencil
--engrave --start 0 --end 3 # Engrave range (0-2)
```

### Testing & Info
```bash
--test-bounds           # Draw rectangle at software limits
--status                # Show GRBL status and position
--show-config           # Display configuration
--verify                # Verify system (fonts, files, etc.)
```

## Font Types

### Hershey Fonts (Stroke-based)

**Advantages:**
- Faster engraving (single-line strokes)
- Clean, technical appearance
- Small file size

**Best for:**
- English text
- Latin characters
- Numbers and simple symbols

**Example:**
```yaml
font_type: "hershey"
hershey_font: "fonts/hershey/hershey_simplex.jhf"
```

### TTF/OTF Fonts (Outline-based)

**Advantages:**
- Comprehensive character coverage
- Supports all languages
- Many font styles available

**Best for:**
- CJK text (Chinese, Japanese, Korean)
- Arabic, Hebrew
- Complex scripts

**Example:**
```yaml
font_type: "ttf"
ttf_font: "fonts/ttf/NotoSansCJK-Regular.ttf"
```

### Auto-Selection

Let the software choose based on detected script:
```yaml
font_type: "auto"
hershey_font: "fonts/hershey/hershey_simplex.jhf"  # For Latin
ttf_font: "fonts/ttf/NotoSansCJK-Regular.ttf"      # For CJK
```

## Multi-Pass Engraving

For darker results, engrave the same text twice:

**Option 1: Immediate re-burn**
```bash
python main.py --engrave
python main.py --engrave  # Position maintained automatically
```

**Option 2: Verify between burns**
```bash
python main.py --engrave
python main.py --preview  # Check alignment
python main.py --engrave  # Second pass
```

**Option 3: Pause between burns**
```bash
python main.py --engrave
python main.py --lock     # Hold position while checking result
# Press Ctrl+C when ready
python main.py --engrave
```

## Safety Features

### Critical GRBL Settings

The software **requires** these settings for safe operation:

- **`$1=255`** - Motors always energized
  - Prevents position drift between operations
  - Critical for accurate multi-pass engraving

- **`$32=1`** - Laser mode enabled
  - Laser automatically turns off during rapid moves
  - Prevents accidental burns

Run `python main.py --configure-grbl` to set these automatically.

### Software Bounds Checking

No hardware limit switches? No problem!

The software enforces bounds checking in software:
- Configure `max_x`, `max_y`, `min_x`, `min_y` in `config.yaml`
- Pre-flight validation before every engrave
- Clear error messages with suggested solutions

### Power Cycle Detection

If the engraver loses power:
- Automatically detects position loss
- Prevents engraving with incorrect alignment
- Prompts to re-zero before continuing

### Position Verification

On startup:
- Compares current GRBL position with saved state
- Warns if drift detected
- Displays position mismatch clearly

## Troubleshooting

### Serial Port Errors

```
Cannot open serial port /dev/ttyUSB0
```

**Solutions:**
- Check engraver is powered on
- Verify USB cable connected
- Check port name: `ls /dev/tty*`
- Add user to dialout group: `sudo usermod -a -G dialout $USER`

### Position Drift

```
WARNING: Large drift detected: 2.5mm
```

**Causes:**
- GRBL setting `$1` is not 255
- Power cycle occurred
- Motors de-energized between operations

**Solutions:**
- Run `python main.py --configure-grbl`
- Set work zero again: `python main.py --set-zero`
- Use `--lock` to maintain position

### Bounds Exceeded

```
ERROR: Job exceeds work area limits
```

**Solutions:**
- Reduce number of pencils
- Reduce `pencil_spacing` in config
- Reduce `font_size`
- Adjust `jig_origin_x` or `jig_origin_y`
- Increase `max_x` or `max_y` (if safe for your machine)

### Character Not Found

```
Character '中' not found in font
```

**Solutions:**
- Hershey fonts don't support CJK
- Switch to TTF: `font_type: "ttf"`
- Download Noto CJK font
- Use auto-selection: `font_type: "auto"`

## Text File Format

Create `pencils.txt` with one line per pencil:

```
Steve Johnson
María García
Иван Петров
田中太郎
محمد العلي
```

**Requirements:**
- UTF-8 encoding
- One line per pencil
- Empty lines skipped
- Leading/trailing whitespace preserved

## Advanced Usage

### Dry Run (Generate G-code without engraving)

```bash
python main.py --engrave --dry-run --output test.gcode
```

### Custom Configuration File

```bash
python main.py --config my-config.yaml --text my-text.txt --engrave
```

### Skip Confirmation Prompt

```bash
python main.py --engrave --yes
```

## Project Structure

```
grbl-pencil/
├── main.py                          # CLI entry point
├── config.yaml                      # Your configuration
├── pencils.txt                      # Text input
├── requirements.txt                 # Python dependencies
├── .pencil_engraver_state.json     # Auto-generated state
│
├── fonts/
│   ├── hershey/                     # Hershey stroke fonts
│   └── ttf/                         # TTF/OTF fonts
│
├── src/
│   ├── grbl_controller.py           # GRBL communication
│   ├── grbl_settings.py             # Settings verification
│   ├── text_renderer.py             # Text → paths
│   ├── hershey_renderer.py          # Hershey fonts
│   ├── ttf_renderer.py              # TTF/OTF fonts
│   ├── gcode_generator.py           # Paths → G-code
│   ├── positioning.py               # Interactive positioning
│   ├── preview.py                   # Alignment guides
│   ├── state_manager.py             # Position tracking
│   ├── bounds_checker.py            # Safety validation
│   └── font_manager.py              # Font selection
│
└── examples/
    ├── basic.txt                    # Simple Latin text
    ├── multilingual.txt             # Various scripts
    └── test.txt                     # Character set test
```

## Contributing

See `DESIGN.md` for detailed implementation specification.

## License

[Specify your license here]

## Credits

- GRBL firmware: https://github.com/gnea/grbl
- Hershey fonts: https://github.com/kamalmostafa/hershey-fonts
- Noto fonts: https://fonts.google.com/noto
