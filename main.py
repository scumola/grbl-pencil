#!/usr/bin/env python3
"""
GRBL Pencil Engraver - CLI Interface
"""
import sys
import os
import argparse
import logging
import signal
from typing import List, Optional

from src.config_loader import load_config, load_text_file
from src.grbl_controller import GRBLController, CommunicationError
from src.grbl_settings import (verify_grbl_settings, configure_grbl,
                               display_settings_report, parse_grbl_settings)
from src.state_manager import StateManager
from src.bounds_checker import BoundsChecker
from src.text_renderer import TextRenderer
from src.gcode_generator import GCodeGenerator
from src.preview import Preview
from src.positioning import Positioning
from src.types import Point, Config
from src.utils import setup_logging

# Global GRBL controller for emergency stop handling
grbl_controller: Optional[GRBLController] = None


def emergency_stop_handler(signum, frame):
    """Handle Ctrl+C during operations"""
    print()
    print("=" * 50)
    print("EMERGENCY STOP TRIGGERED")
    print("=" * 50)

    if grbl_controller:
        try:
            grbl_controller.feed_hold()
            print("Feed hold sent...")
            import time
            time.sleep(0.5)
            grbl_controller.reset()
            print("GRBL reset")
        except Exception as e:
            print(f"Error during emergency stop: {e}")

    print()
    print("Laser stopped")
    print("Position may have been lost")
    print("Recommended: Run 'python main.py --position' to verify")
    print()
    sys.exit(130)


def main():
    """Main CLI entry point"""
    parser = argparse.ArgumentParser(
        description="GRBL Pencil Engraver - Vector text engraving on pencils"
    )

    # GRBL configuration commands
    parser.add_argument('--check-grbl-settings', action='store_true',
                       help='Display and verify GRBL settings')
    parser.add_argument('--configure-grbl', action='store_true',
                       help='Configure GRBL with recommended settings')

    # Setup & positioning
    parser.add_argument('--position', action='store_true',
                       help='Interactive positioning mode')
    parser.add_argument('--set-zero', action='store_true',
                       help='Set current position as work zero')
    parser.add_argument('--jog', nargs=2, metavar=('X', 'Y'),
                       help='Manual jog (e.g., --jog X10 Y5)')
    parser.add_argument('--goto-zero', action='store_true',
                       help='Move to work zero')
    parser.add_argument('--goto-jig', action='store_true',
                       help='Move to jig origin')
    parser.add_argument('--lock', action='store_true',
                       help='Position lock mode (keep motors energized)')

    # Testing & calibration
    parser.add_argument('--test-bounds', action='store_true',
                       help='Draw rectangle at software limits')

    # Preview
    parser.add_argument('--preview', action='store_true',
                       help='Preview mode with alignment guides')
    parser.add_argument('--preview-loop', action='store_true',
                       help='Continuous preview cycling (press any key to stop)')
    parser.add_argument('--pencil', type=int, metavar='N',
                       help='Specific pencil number (0-based)')

    # Engraving
    parser.add_argument('--engrave', action='store_true',
                       help='Engrave all pencils')
    parser.add_argument('--test-engrave', action='store_true',
                       help='Test engrave at low power (safe mode)')
    parser.add_argument('--start', type=int, metavar='N',
                       help='Start pencil index (for range)')
    parser.add_argument('--end', type=int, metavar='N',
                       help='End pencil index (for range)')
    parser.add_argument('--yes', action='store_true',
                       help='Skip confirmation prompts')
    parser.add_argument('--dry-run', action='store_true',
                       help='Generate G-code but don\'t send to GRBL')
    parser.add_argument('--output', type=str, metavar='FILE',
                       help='Output G-code file (with --dry-run)')

    # Information & diagnostics
    parser.add_argument('--status', action='store_true',
                       help='Show GRBL status and position')
    parser.add_argument('--show-config', action='store_true',
                       help='Display loaded configuration')
    parser.add_argument('--verify', action='store_true',
                       help='Verify system (config, fonts, bounds)')

    # Configuration files
    parser.add_argument('--config', type=str, default='config.yaml',
                       help='Configuration file (default: config.yaml)')
    parser.add_argument('--text', type=str, default='pencils.txt',
                       help='Text file (default: pencils.txt)')

    # Verbosity
    parser.add_argument('-v', '--verbose', action='store_true',
                       help='Verbose output (DEBUG logging)')

    args = parser.parse_args()

    # Setup logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    setup_logging(level=log_level)

    logger = logging.getLogger(__name__)

    try:
        # Load configuration
        config = load_config(args.config)
        logger.info(f"Loaded configuration from {args.config}")

        # Show config if requested
        if args.show_config:
            display_config(config)
            return 0

        # Connect to GRBL
        global grbl_controller
        grbl = GRBLController(config.port, config.baud)

        # Set up emergency stop handler if enabled
        if config.emergency_stop_enabled:
            signal.signal(signal.SIGINT, emergency_stop_handler)

        grbl.connect()
        grbl_controller = grbl

        # Query GRBL settings
        max_power = config.max_power

        # Skip verification if user is trying to configure or check settings
        skip_verification = args.check_grbl_settings or args.configure_grbl

        if config.verify_grbl_settings and not skip_verification:
            result = verify_grbl_settings(
                grbl,
                require_motor_hold=config.require_position_hold,
                require_laser_mode=True
            )

            if not result.passed:
                display_settings_report(result)
                grbl.disconnect()
                return 1

            # Get actual max power from GRBL
            settings = parse_grbl_settings(result.settings)
            max_power = settings.max_spindle

        # Initialize state manager
        state_mgr = StateManager(config.state_file)
        state_mgr.load_state()

        # Check for power cycle if enabled
        if config.detect_power_cycle:
            power_cycled, message = state_mgr.detect_power_cycle(grbl)
            if power_cycled:
                print()
                print("=" * 60)
                print("❌ POSITION LOST - POWER CYCLE DETECTED")
                print("=" * 60)
                print()
                print(f"GRBL has been reset to (0, 0, 0)")
                print(f"State file shows last position: {message}")
                print()
                print("Your work zero has been LOST.")
                print()
                print("Required actions:")
                print("  1. Manually position laser at jig reference point")
                print("  2. Run: python main.py --set-zero")
                print("  3. Run: python main.py --preview (verify alignment)")
                print("  4. Run: python main.py --engrave")
                print()
                print("Position marked as unreliable - cannot continue.")
                print()
                grbl.disconnect()
                return 1

        # Verify position if enabled
        if config.warn_on_position_mismatch and state_mgr.state.last_position:
            ok, drift, msg = state_mgr.verify_position(grbl, config.max_position_drift)
            if not ok:
                logger.warning(msg)
                print(f"\n⚠ WARNING: {msg}\n")

        # Execute commands
        result = 0

        # GRBL configuration commands
        if args.check_grbl_settings:
            result = check_grbl_settings_cmd(grbl, config)
        elif args.configure_grbl:
            result = configure_grbl_cmd(grbl)

        # Positioning commands
        elif args.position:
            positioning = Positioning(config, grbl, state_mgr)
            positioning.interactive_mode(max_power)
        elif args.set_zero:
            result = set_zero_cmd(grbl, state_mgr)
        elif args.jog:
            result = jog_cmd(grbl, args.jog, config)
        elif args.goto_zero:
            result = goto_zero_cmd(grbl, config)
        elif args.goto_jig:
            result = goto_jig_cmd(grbl, config, state_mgr)
        elif args.lock:
            result = lock_cmd(grbl)

        # Testing commands
        elif args.test_bounds:
            result = test_bounds_cmd(grbl, config, state_mgr, max_power)

        # Preview command
        elif args.preview:
            result = preview_cmd(grbl, config, state_mgr, max_power,
                               args.text, args.pencil)

        # Preview loop command
        elif args.preview_loop:
            result = preview_loop_cmd(grbl, config, state_mgr, max_power, args.text)

        # Engrave command
        elif args.engrave:
            result = engrave_cmd(grbl, config, state_mgr, max_power,
                               args.text, args.pencil, args.start, args.end,
                               args.yes, args.dry_run, args.output, test_mode=False)

        # Test engrave command (low power)
        elif args.test_engrave:
            result = engrave_cmd(grbl, config, state_mgr, max_power,
                               args.text, args.pencil, args.start, args.end,
                               args.yes, args.dry_run, args.output, test_mode=True)

        # Status command
        elif args.status:
            result = status_cmd(grbl, state_mgr)

        # Verify command
        elif args.verify:
            result = verify_cmd(config, args.text)

        else:
            parser.print_help()
            result = 0

        # Update state before disconnecting
        state_mgr.update_position(grbl)
        state_mgr.save_state()

        # Disconnect
        grbl.disconnect()

        return result

    except FileNotFoundError as e:
        print(f"\nError: {e}\n")
        return 1
    except ValueError as e:
        print(f"\nConfiguration Error: {e}\n")
        return 1
    except CommunicationError as e:
        print(f"\nCommunication Error: {e}\n")
        return 1
    except KeyboardInterrupt:
        print("\n\nInterrupted by user\n")
        return 130
    except Exception as e:
        logger.exception("Unexpected error")
        print(f"\nUnexpected error: {e}\n")
        return 1


def check_grbl_settings_cmd(grbl: GRBLController, config: Config) -> int:
    """Check GRBL settings command"""
    result = verify_grbl_settings(
        grbl,
        require_motor_hold=config.require_position_hold,
        require_laser_mode=True
    )
    display_settings_report(result)
    return 0 if result.passed else 1


def configure_grbl_cmd(grbl: GRBLController) -> int:
    """Configure GRBL command"""
    success = configure_grbl(grbl, confirm=True)
    return 0 if success else 1


def set_zero_cmd(grbl: GRBLController, state_mgr: StateManager) -> int:
    """Set work zero command"""
    status = grbl.query_status()
    print(f"\nCurrent position: X={status.work_position.x:.3f} "
          f"Y={status.work_position.y:.3f}")
    print("\nSetting current position as work zero (0, 0)...")

    grbl.set_work_zero()
    state_mgr.set_work_zero(command="set-zero")
    state_mgr.update_position(grbl)
    state_mgr.save_state()

    print("✓ Work zero set\n")
    return 0


def jog_cmd(grbl: GRBLController, jog_args: List[str], config: Config) -> int:
    """Manual jog command"""
    try:
        x_str, y_str = jog_args
        x = float(x_str.replace('X', '').replace('x', ''))
        y = float(y_str.replace('Y', '').replace('y', ''))

        print(f"\nJogging: X{x:+.3f} Y{y:+.3f}")
        grbl.move_relative(x, y, feed_rate=config.positioning_speed)

        status = grbl.query_status()
        print(f"New position: X={status.work_position.x:.3f} "
              f"Y={status.work_position.y:.3f}\n")
        return 0

    except ValueError as e:
        print(f"\nError: Invalid jog values: {e}\n")
        return 1


def goto_zero_cmd(grbl: GRBLController, config: Config) -> int:
    """Go to zero command"""
    print("\nMoving to work zero (0, 0)...")
    grbl.move_absolute(0, 0, feed_rate=config.positioning_speed)
    print("✓ At work zero\n")
    return 0


def goto_jig_cmd(grbl: GRBLController, config: Config, state_mgr: StateManager) -> int:
    """Go to jig origin command"""
    if not state_mgr.state or not state_mgr.state.jig_origin:
        jig_x = config.jig_origin_x
        jig_y = config.jig_origin_y
        print("\nNo saved jig origin, using config values")
    else:
        jig_x = state_mgr.state.jig_origin.x
        jig_y = state_mgr.state.jig_origin.y

    print(f"\nMoving to jig origin ({jig_x:.3f}, {jig_y:.3f})...")
    grbl.move_absolute(jig_x, jig_y, feed_rate=config.positioning_speed)
    print("✓ At jig origin\n")
    return 0


def lock_cmd(grbl: GRBLController) -> int:
    """Position lock command"""
    print()
    print("=" * 60)
    print("Position Lock Enabled")
    print("=" * 60)
    print("Motors: ENERGIZED")

    import time
    try:
        while True:
            status = grbl.query_status()
            print(f"\rCurrent position: X={status.work_position.x:.3f} "
                  f"Y={status.work_position.y:.3f}  Status: {status.state.value}  "
                  f"Press Ctrl+C to release  ", end='')
            time.sleep(1)

    except KeyboardInterrupt:
        print("\n\n✓ Lock released\n")
        return 0


def test_bounds_cmd(grbl: GRBLController, config: Config,
                   state_mgr: StateManager, max_power: int) -> int:
    """Test bounds command"""
    print("\nTesting work area bounds...")
    print(f"  Limits: X=[{config.min_x:.1f}, {config.max_x:.1f}] "
          f"Y=[{config.min_y:.1f}, {config.max_y:.1f}]")
    print("  This will trace a rectangle at the configured limits")
    print("  Using low power for safety\n")

    response = input("Continue? (y/n): ").strip().lower()
    if response != 'y':
        print("Cancelled\n")
        return 0

    jig = Point(config.jig_origin_x, config.jig_origin_y)
    gcode_gen = GCodeGenerator(config, max_power)
    gcode = gcode_gen.generate_bounds_test_gcode(
        config.min_x, config.max_x, config.min_y, config.max_y,
        return_position=jig
    )

    print("\nRunning bounds test...\n")
    for line in gcode:
        if line and not line.startswith(';'):
            grbl.send_command(line)

    print("✓ Bounds test complete\n")
    return 0


def preview_cmd(grbl: GRBLController, config: Config,
               state_mgr: StateManager, max_power: int,
               text_file: str, pencil_num: Optional[int]) -> int:
    """Preview command"""
    texts = load_text_file(text_file)

    jig = state_mgr.state.jig_origin if (state_mgr.state and state_mgr.state.jig_origin) \
          else Point(config.jig_origin_x, config.jig_origin_y)

    preview = Preview(config, grbl)

    if pencil_num is not None:
        if 0 <= pencil_num < len(texts):
            preview.preview_single_pencil(texts[pencil_num], pencil_num, jig, max_power)
        else:
            print(f"\nError: Pencil {pencil_num} out of range (0-{len(texts)-1})\n")
            return 1
    else:
        preview.preview_pencils(texts, jig, max_power)

    return 0


def preview_loop_cmd(grbl: GRBLController, config: Config,
                    state_mgr: StateManager, max_power: int,
                    text_file: str) -> int:
    """Continuous preview loop command"""
    import select
    import sys
    import termios
    import tty

    texts = load_text_file(text_file)

    jig = state_mgr.state.jig_origin if (state_mgr.state and state_mgr.state.jig_origin) \
          else Point(config.jig_origin_x, config.jig_origin_y)

    preview = Preview(config, grbl)

    print()
    print("=" * 60)
    print("CONTINUOUS PREVIEW MODE")
    print("=" * 60)
    print()
    print(f"  Pencils: {len(texts)}")
    print(f"  Power: {config.preview_power}%")
    print()
    print("Cycling through:")
    print("  1. Bounding box for each pencil")
    print("  2. Centerlines for all pencils")
    print()
    print("Press any key to stop...")
    print()

    # Save terminal settings
    old_settings = termios.tcgetattr(sys.stdin)

    try:
        # Set terminal to non-blocking mode
        tty.setcbreak(sys.stdin.fileno())

        cycle = 0
        while True:
            # Check if key pressed
            if select.select([sys.stdin], [], [], 0)[0]:
                sys.stdin.read(1)  # Consume the key
                break

            # Cycle through previews
            if cycle < len(texts):
                # Show individual pencil bounding box
                print(f"\rCycle {cycle + 1}/{len(texts) + 1}: Pencil {cycle} bounding box", end='', flush=True)
                preview.preview_single_pencil(texts[cycle], cycle, jig, max_power, return_to_origin=False)
            else:
                # Show all centerlines
                print(f"\rCycle {cycle + 1}/{len(texts) + 1}: All centerlines        ", end='', flush=True)
                preview.preview_pencils(texts, jig, max_power, return_to_origin=False)

            cycle += 1
            if cycle > len(texts):
                cycle = 0
                print()  # New line after full cycle

    finally:
        # Restore terminal settings
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)

        # Ensure laser is off
        grbl.laser_off()

    print("\n\n✓ Preview loop stopped\n")
    return 0


def _replace_test_placeholders(texts: List[str], power: int, speed: float,
                              second_pass: bool, pass2_power: int,
                              pass2_speed: float) -> List[str]:
    """
    Replace **TEST** placeholder with actual engraving parameters

    Args:
        texts: List of text strings
        power: First pass power %
        speed: First pass speed mm/min
        second_pass: Whether second pass is enabled
        pass2_power: Second pass power %
        pass2_speed: Second pass speed mm/min

    Returns:
        List of text strings with **TEST** replaced
    """
    result = []
    for text in texts:
        if text.strip() == "**TEST**":
            if second_pass:
                replacement = f"1)spd:{int(speed)} pwr:{power}  2)spd:{int(pass2_speed)} pwr:{pass2_power}"
            else:
                replacement = f"spd:{int(speed)} pwr:{power}"
            result.append(replacement)
        else:
            result.append(text)
    return result


def engrave_cmd(grbl: GRBLController, config: Config,
               state_mgr: StateManager, max_power: int,
               text_file: str, pencil_num: Optional[int],
               start: Optional[int], end: Optional[int],
               skip_confirm: bool, dry_run: bool, output_file: Optional[str],
               test_mode: bool = False) -> int:
    """Engrave command (test_mode uses low power for safe testing)"""
    texts = load_text_file(text_file)

    jig = state_mgr.state.jig_origin if (state_mgr.state and state_mgr.state.jig_origin) \
          else Point(config.jig_origin_x, config.jig_origin_y)

    # Determine which pencils to engrave
    if pencil_num is not None:
        if 0 <= pencil_num < len(texts):
            selected_texts = [texts[pencil_num]]
            pencil_indices = [pencil_num]
        else:
            print(f"\nError: Pencil {pencil_num} out of range (0-{len(texts)-1})\n")
            return 1
    elif start is not None or end is not None:
        start_idx = start if start is not None else 0
        end_idx = end if end is not None else len(texts)
        selected_texts = texts[start_idx:end_idx]
        pencil_indices = list(range(start_idx, end_idx))
    else:
        selected_texts = texts
        pencil_indices = list(range(len(texts)))

    # Determine power settings before replacing placeholders
    power = config.preview_power if test_mode else config.engraving_power
    second_pass_override = config.preview_power if test_mode else None
    pass2_power = second_pass_override if second_pass_override is not None else config.second_pass_power

    # Replace **TEST** placeholder with actual engraving parameters
    selected_texts = _replace_test_placeholders(
        selected_texts,
        power,
        config.default_speed,
        config.second_pass,
        pass2_power,
        config.second_pass_speed
    )

    # Render paths
    text_renderer = TextRenderer(config)
    all_paths = []
    for i, idx in enumerate(pencil_indices):
        pencil_y = jig.y + config.offset_y + (idx * config.pencil_spacing)
        text_x = jig.x + config.offset_x + config.text_offset_x
        text_y = pencil_y + config.text_offset_y
        paths = text_renderer.render_text(selected_texts[i], text_x, text_y)
        all_paths.extend(paths)

    # Bounds check
    bounds_checker = BoundsChecker(config)
    passed, error = bounds_checker.validate_job(all_paths, len(selected_texts))

    if not passed:
        print(error)
        return 1

    # Display summary
    summary = bounds_checker.get_job_summary(all_paths, len(selected_texts))
    print()
    print(summary)
    print()

    # Confirm if not skipped
    if config.confirm_before_engrave and not skip_confirm:
        response = input("Proceed with engraving? (y/n): ").strip().lower()
        if response != 'y':
            print("Cancelled\n")
            return 0

    # Generate G-code
    gcode_gen = GCodeGenerator(config, max_power)
    return_pos = jig if config.return_after_engrave else None

    # Power already determined above (for **TEST** replacement)

    gcode = gcode_gen.generate_gcode(
        all_paths,
        power,
        config.default_speed,
        return_position=return_pos,
        second_pass_power_override=second_pass_override
    )

    # Dry run - save to file
    if dry_run:
        output = output_file if output_file else 'output.gcode'
        gcode_gen.save_gcode(gcode, output)
        mode_str = " (test mode)" if test_mode else ""
        print(f"\n✓ G-code saved to {output} (dry run{mode_str})\n")
        return 0

    # Send to GRBL
    if test_mode:
        print("\n⚠ TEST ENGRAVING (Low Power - Safe Mode)...")
    else:
        print("\nEngraving...")
    print(f"  Power: {power}%")
    print(f"  Speed: {config.default_speed} mm/min")
    if config.second_pass:
        if test_mode:
            print(f"  Second pass: {power}% (test mode) @ {config.second_pass_speed} mm/min")
        else:
            print(f"  Second pass: {config.second_pass_power}% @ {config.second_pass_speed} mm/min")
    print(f"  Lines: {len(gcode)}")
    print()

    for i, line in enumerate(gcode):
        if line and not line.startswith(';'):
            # Don't wait for ok on G4 or M5 - they execute after motion buffer empties
            wait_for_ok = not (line.startswith('G4') or line.startswith('M5'))
            grbl.send_command(line, wait_for_ok=wait_for_ok)
            if i % 100 == 0:
                print(f"\rProgress: {i}/{len(gcode)} lines", end='')

    print(f"\rProgress: {len(gcode)}/{len(gcode)} lines")

    # Small delay to ensure M5 is processed
    import time
    time.sleep(0.2)
    if test_mode:
        print("\n✓ Test engraving complete (low power)")
        print("  Review the result, then run --engrave for full power\n")
    else:
        print("\n✓ Engraving complete\n")
    return 0


def status_cmd(grbl: GRBLController, state_mgr: StateManager) -> int:
    """Status command"""
    status = grbl.query_status()

    print()
    print("=" * 60)
    print("GRBL STATUS")
    print("=" * 60)
    print()
    print(f"State: {status.state.value}")
    print(f"Work position: X={status.work_position.x:.3f} "
          f"Y={status.work_position.y:.3f} Z={status.work_position.z:.3f}")
    print(f"Machine position: X={status.machine_position.x:.3f} "
          f"Y={status.machine_position.y:.3f} Z={status.machine_position.z:.3f}")
    print()

    if state_mgr.state and state_mgr.state.last_position:
        ok, drift, msg = state_mgr.verify_position(grbl, 1.0)
        print(f"Position verification: {msg}")
        if drift is not None:
            print(f"  Drift: {drift:.3f}mm")
    print()

    return 0


def verify_cmd(config: Config, text_file: str) -> int:
    """Verify system command"""
    print()
    print("=" * 60)
    print("SYSTEM VERIFICATION")
    print("=" * 60)
    print()

    errors = []
    warnings = []

    # Check text file
    try:
        texts = load_text_file(text_file)
        print(f"✓ Text file: {text_file} ({len(texts)} pencils)")
    except FileNotFoundError as e:
        errors.append(f"Text file not found: {text_file}")
        print(f"✗ Text file: {text_file}")

    # Check font files
    if config.hershey_font:
        if os.path.exists(config.hershey_font):
            print(f"✓ Hershey font: {config.hershey_font}")
        else:
            errors.append(f"Hershey font not found: {config.hershey_font}")
            print(f"✗ Hershey font: {config.hershey_font}")

    if config.ttf_font:
        if os.path.exists(config.ttf_font):
            print(f"✓ TTF font: {config.ttf_font}")
        else:
            errors.append(f"TTF font not found: {config.ttf_font}")
            print(f"✗ TTF font: {config.ttf_font}")

    # Check serial port
    print(f"Serial port: {config.port} (not tested - requires connection)")

    print()
    if errors:
        print("Errors:")
        for error in errors:
            print(f"  - {error}")
        print()
        return 1
    else:
        print("✓ All checks passed")
        print()
        return 0


def display_config(config: Config) -> None:
    """Display configuration"""
    print()
    print("=" * 60)
    print("CONFIGURATION")
    print("=" * 60)
    print()
    print(f"Machine:")
    print(f"  Port: {config.port}")
    print(f"  Bounds: X=[{config.min_x}, {config.max_x}] "
          f"Y=[{config.min_y}, {config.max_y}]")
    print()
    print(f"Laser:")
    print(f"  Engraving power: {config.engraving_power}%")
    print(f"  Preview power: {config.preview_power}%")
    print()
    print(f"Layout:")
    print(f"  Font type: {config.font_type}")
    print(f"  Font size: {config.font_size}mm")
    print(f"  Pencil spacing: {config.pencil_spacing}mm")
    print()


if __name__ == '__main__':
    sys.exit(main())
