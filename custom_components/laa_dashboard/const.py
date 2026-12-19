"""Constants of LAA Dashboard (Location & Activity Aware Dashboard)."""
DOMAIN = "laa_dashboard"
OPT_PROFILES = "profiles"
OPT_DEFAULT_PROFILE = "default_profile_id"
OPT_REDIRECT = "redirect_non_admins"
OPT_DASHBOARD_PATH = "dashboard_path"
DEFAULT_DASHBOARD_PATH = "laa-maison"            # Home Assistant needs a hyphen in a new dashboard address
DEFAULT_DENY_DOMAINS = ["camera"]       # cameras are hidden from non-administrators unless a profile says otherwise
PANEL_PATH = "laa-dashboard"
PANEL_URL = "/laa_dashboard_static"
PANEL_FILE = "laa-dashboard-panel.js"
GLOBAL_FILE = "laa-dashboard.js"
OPT_LOCATIONS = "locations"             # {user id: location settings}, see location.normalize_location
SIGNAL_NOW = "laa_dashboard_now"        # dispatcher signal: the "Now" content of a user (or of everyone, with None) may have changed
DATA_MANAGER = "manager"
OPT_NOW_HIDDEN = "now_hidden"            # entities never shown in "Now" (indicators the rules cannot tell from devices)
OPT_HIDE_SWITCHES = "hide_switches"      # plugs and switches are left out of the dashboard unless listed in OPT_SHOWN_SWITCHES (default: True)
OPT_SHOWN_SWITCHES = "shown_switches"
