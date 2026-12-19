"""Constants for the Glowforge integration."""
from __future__ import annotations

DOMAIN = "glowforge"

CONF_SCAN_INTERVAL = "scan_interval"
DEFAULT_SCAN_INTERVAL = 15  # seconds, used while the machine is idle

CONF_ACTIVE_SCAN_INTERVAL = "active_scan_interval"
DEFAULT_ACTIVE_SCAN_INTERVAL = 5  # seconds, used whenever any activity is in progress

ACCOUNTS_BASE = "https://accounts.glowforge.com"
API_BASE = "https://api.glowforge.com"

# Map the raw activity type/status (or top-level machine state/condition) that
# Glowforge's web app receives into a small, stable set of human-friendly
# status slugs used by the status sensor.
PRINT_STATUS_MAP: dict[str, str] = {
    "autofocusing": "scanning",
    "motion_planning": "centering",
    "sending": "starting",
    "waiting": "waiting_for_button",
    "warming": "starting",
    "printing": "running",
    "taking_post_lid_image": "finishing",
    "cancelling": "canceling",
    "succeeded": "finished",
    "cancelled": "cancelled",
    "cooling": "cooling_down",
    "failed": "failed",
    "expired": "expired",
    # Mid-print pauses (pressing the machine's button again while running
    # pauses the job; these are the reasons a pause can also happen on its
    # own, straight from the Glowforge app's own state machine).
    "pausing": "pausing",
    "paused_for_user": "paused",
    "paused_for_unknown": "paused",
    "paused_for_coolant_temperature": "paused_cooling",
    "paused_for_accel_event": "paused_obstacle",
    "paused_for_intake_fans": "paused_fan_fault",
    "paused_for_exhaust_fans": "paused_fan_fault",
    "paused_for_air_assist_fans": "paused_fan_fault",
    "paused_for_interior_temperature": "paused_overheated",
}

ACTIVITY_TYPE_MAP: dict[str, str] = {
    "head_homing": "centering",
    "hunt_action": "calibrating",
    "bed_image_request": "scanning",
}

# Every condition string the Glowforge app's own source recognizes
# (pulled from its MACHINE_CONDITIONS enum),
# plus "connecting" which isn't in that enum but has been observed live on
# the wire while a machine is reconnecting. Human labels match the app's own
# short-form translations.
CONDITION_LABELS: dict[str, str] = {
    "lid_open": "Lid Open",
    "coolant_too_cold": "Coolant Too Cold",
    "coolant_too_hot": "Coolant Too Hot",
    "accelerometer_fault": "Obstacle Detected",
    "beam_fault": "Beam Fault",
    "head_lost": "Centering",
    "focus_lost": "Focusing",
    "bed_changed": "Scanning",
    "intake_fan_fault": "Intake Fan Fault",
    "exhaust_fan_fault": "Exhaust Fan Fault",
    "air_assist_fan_fault": "Air Assist Fan Fault",
    "wifi_setup": "Wi-Fi Setup",
    "rear_interlock_open": "Rear Interlock Open",
    "interior_critically_hot": "Critically Overheated",
    "interior_too_hot": "Overheated",
    "air_filter_connected": "Air Filter Connected",
    "updating": "Updating",
    "connecting": "Connecting",
}

# Conditions that represent an actual fault/alert (used by the Problem
# binary sensor). Everything else in CONDITION_LABELS is the machine
# routinely doing something (recentering, rescanning, reconnecting, etc.),
# not an error.
FAULT_CONDITIONS: frozenset[str] = frozenset(
    {
        "coolant_too_cold",
        "coolant_too_hot",
        "accelerometer_fault",
        "beam_fault",
        "intake_fan_fault",
        "exhaust_fan_fault",
        "air_assist_fan_fault",
        "rear_interlock_open",
        "interior_critically_hot",
        "interior_too_hot",
    }
)

# Non-fault conditions that should drive the status sensor when no more
# specific print activity is in progress.
CONDITION_STATUS_MAP: dict[str, str] = {
    "head_lost": "centering",
    "focus_lost": "focusing",
    "bed_changed": "scanning",
    "wifi_setup": "wifi_setup",
    "updating": "updating",
    "connecting": "connecting",
}

STATUS_OFFLINE = "offline"
STATUS_CONNECTING = "connecting"
STATUS_LID_OPEN = "lid_open"
STATUS_READY = "ready"
STATUS_BUSY = "busy"
STATUS_UNKNOWN = "unknown"
STATUS_WAITING_FOR_BUTTON = "waiting_for_button"
STATUS_FAULT = "fault"

# Every value compute_status() can return. Declared as the status sensor's
# enum options so Home Assistant applies the "state" translations below
# everywhere a state gets displayed (dashboards, history, logbook) instead
# of showing these raw slugs verbatim.
STATUS_OPTIONS: list[str] = [
    STATUS_READY,
    STATUS_BUSY,
    STATUS_OFFLINE,
    STATUS_CONNECTING,
    STATUS_LID_OPEN,
    STATUS_FAULT,
    STATUS_UNKNOWN,
    STATUS_WAITING_FOR_BUTTON,
    "scanning",
    "centering",
    "focusing",
    "starting",
    "running",
    "finishing",
    "canceling",
    "finished",
    "cancelled",
    "cooling_down",
    "failed",
    "expired",
    "pausing",
    "paused",
    "paused_cooling",
    "paused_obstacle",
    "paused_fan_fault",
    "paused_overheated",
    "calibrating",
    "wifi_setup",
    "updating",
]
