"""
GRBL Settings - Verification and configuration of critical GRBL settings
"""
import logging
from typing import Dict
from src.types import VerificationResult, GRBLSettings
from src.grbl_controller import GRBLController, CommunicationError

logger = logging.getLogger(__name__)


def verify_grbl_settings(grbl: GRBLController,
                         require_motor_hold: bool = True,
                         require_laser_mode: bool = True) -> VerificationResult:
    """
    Query and verify critical GRBL settings

    Args:
        grbl: Connected GRBL controller instance
        require_motor_hold: Require $1=255 (motors always energized)
        require_laser_mode: Require $32=1 (laser mode enabled)

    Returns:
        VerificationResult with pass/fail status, errors, warnings

    Raises:
        CommunicationError: If cannot query GRBL
    """
    logger.info("Verifying GRBL settings...")

    try:
        settings = grbl.query_settings()
    except CommunicationError as e:
        return VerificationResult(
            passed=False,
            errors=[f"Cannot query GRBL settings: {e}"],
            settings={}
        )

    errors = []
    warnings = []

    # CRITICAL: Motor holding ($1)
    step_idle = settings.get('$1', 'unknown')
    if require_motor_hold and step_idle != '255':
        errors.append(
            f"CRITICAL: $1 (step idle delay) must be 255\n"
            f"  Current value: {step_idle}\n"
            f"  Required: 255 (motors always energized)\n"
            f"  Risk: Position WILL drift between operations\n"
            f"  Fix: Send $1=255 to GRBL"
        )
    elif not require_motor_hold and step_idle != '255':
        warnings.append(
            f"WARNING: $1 (step idle delay) is {step_idle}, not 255\n"
            f"  Motors will de-energize after {step_idle} milliseconds\n"
            f"  This may cause position drift between operations\n"
            f"  Recommended: Set $1=255"
        )

    # CRITICAL: Laser mode ($32)
    laser_mode = settings.get('$32', 'unknown')
    if require_laser_mode and laser_mode != '1':
        errors.append(
            f"CRITICAL: $32 (laser mode) must be 1\n"
            f"  Current value: {laser_mode}\n"
            f"  Required: 1 (laser mode enabled)\n"
            f"  Risk: Laser will burn during rapid moves!\n"
            f"  Fix: Send $32=1 to GRBL"
        )

    # INFORMATIONAL: Power range
    max_power = settings.get('$30', '1000')
    min_power = settings.get('$31', '0')

    if max_power != '1000':
        warnings.append(
            f"INFO: $30 (max power) is {max_power}\n"
            f"  Software will use this value for power calculations"
        )

    if min_power != '0':
        warnings.append(
            f"INFO: $31 (min power) is {min_power}\n"
            f"  Minimum laser power is not 0"
        )

    # INFORMATIONAL: Acceleration
    accel_x = settings.get('$120', None)
    accel_y = settings.get('$121', None)

    if accel_x:
        logger.debug(f"X-axis acceleration: {accel_x} mm/sec²")
    if accel_y:
        logger.debug(f"Y-axis acceleration: {accel_y} mm/sec²")

    passed = len(errors) == 0

    if passed:
        logger.info("GRBL settings verification PASSED")
    else:
        logger.error(f"GRBL settings verification FAILED with {len(errors)} errors")

    return VerificationResult(
        passed=passed,
        errors=errors,
        warnings=warnings,
        settings=settings
    )


def parse_grbl_settings(settings_dict: Dict[str, str]) -> GRBLSettings:
    """
    Parse GRBL settings dictionary into structured object

    Args:
        settings_dict: Dictionary from query_settings()

    Returns:
        GRBLSettings object
    """
    return GRBLSettings(
        step_idle_delay=int(float(settings_dict.get('$1', '25'))),
        max_spindle=int(float(settings_dict.get('$30', '1000'))),
        min_spindle=int(float(settings_dict.get('$31', '0'))),
        laser_mode=int(float(settings_dict.get('$32', '0'))),
        accel_x=float(settings_dict.get('$120', '0')) if '$120' in settings_dict else None,
        accel_y=float(settings_dict.get('$121', '0')) if '$121' in settings_dict else None,
        all_settings=settings_dict
    )


def configure_grbl(grbl: GRBLController, confirm: bool = True) -> bool:
    """
    Configure GRBL with recommended settings

    Sets:
    - $1=255 (motors always energized)
    - $32=1 (laser mode enabled)

    Args:
        grbl: Connected GRBL controller instance
        confirm: Require user confirmation before changing settings

    Returns:
        True if configuration successful, False if user cancelled

    Raises:
        CommunicationError: If cannot configure GRBL
    """
    logger.info("Configuring GRBL settings...")

    # Show what will be changed
    print()
    print("=" * 60)
    print("GRBL CONFIGURATION")
    print("=" * 60)
    print()
    print("The following settings will be configured:")
    print()
    print("  $1=255   - Step idle delay (motors always energized)")
    print("             Prevents position drift between operations")
    print()
    print("  $32=1    - Laser mode enabled")
    print("             Laser automatically turns off during rapid moves")
    print()

    if confirm:
        response = input("Apply these settings? (y/n): ").strip().lower()
        if response != 'y':
            print("Configuration cancelled")
            return False

    # Apply settings
    try:
        print()
        print("Applying settings...")

        grbl.set_setting('1', '255')
        print("  ✓ $1=255 (motors always energized)")

        grbl.set_setting('32', '1')
        print("  ✓ $32=1 (laser mode enabled)")

        print()
        print("Configuration complete!")
        print()

        # Verify
        result = verify_grbl_settings(grbl)
        if result.passed:
            print("✓ Verification PASSED - GRBL is configured correctly")
            return True
        else:
            print("✗ Verification FAILED")
            for error in result.errors:
                print(error)
            return False

    except CommunicationError as e:
        logger.error(f"Error configuring GRBL: {e}")
        print(f"\nError: {e}")
        return False


def display_settings_report(result: VerificationResult) -> None:
    """
    Display formatted settings verification report

    Args:
        result: VerificationResult from verify_grbl_settings()
    """
    print()
    print("=" * 60)
    print("GRBL SETTINGS REPORT")
    print("=" * 60)
    print()

    # Critical settings
    print("Critical Settings:")
    print(f"  $1  (step idle delay): {result.settings.get('$1', 'unknown')}")
    print(f"  $32 (laser mode):      {result.settings.get('$32', 'unknown')}")
    print()

    # Power settings
    print("Power Settings:")
    print(f"  $30 (max power): {result.settings.get('$30', 'unknown')}")
    print(f"  $31 (min power): {result.settings.get('$31', 'unknown')}")
    print()

    # Acceleration settings
    accel_x = result.settings.get('$120', 'unknown')
    accel_y = result.settings.get('$121', 'unknown')
    print("Acceleration Settings:")
    print(f"  $120 (X accel): {accel_x} mm/sec²")
    print(f"  $121 (Y accel): {accel_y} mm/sec²")
    print()

    # Errors
    if result.errors:
        print("=" * 60)
        print("CRITICAL ISSUES DETECTED:")
        print("=" * 60)
        print()
        for i, error in enumerate(result.errors, 1):
            print(f"{i}. {error}")
            print()

        print("CANNOT CONTINUE - Configuration unsafe")
        print()
        print("Fix options:")
        print("  1. Automatic: Run 'python main.py --configure-grbl'")
        print("  2. Manual: Connect to GRBL and send:")
        for error in result.errors:
            if '$1=255' in error:
                print("     $1=255")
            if '$32=1' in error:
                print("     $32=1")
        print("  3. Then restart this software")
        print()

    # Warnings
    if result.warnings:
        print("Warnings:")
        for warning in result.warnings:
            print(f"  {warning}")
        print()

    # Overall result
    if result.passed:
        print("✓ VERIFICATION PASSED")
    else:
        print("✗ VERIFICATION FAILED")

    print()
