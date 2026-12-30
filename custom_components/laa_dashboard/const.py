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
OPT_SHARED = "shared_activities"         # activities on an account several people use, see location.normalize_shared
OPT_PRESENCE_CHECK = "presence_check"   # rooms whose presence sensors may contradict a location, see location.normalize_presence_check
DATA_MANAGER = "manager"
OPT_NOW_HIDDEN = "now_hidden"            # entities never shown in "Now" (indicators the rules cannot tell from devices)
OPT_HIDE_SWITCHES = "hide_switches"      # plugs and switches are left out of the dashboard unless listed in OPT_SHOWN_SWITCHES (default: True)
OPT_SHOWN_SWITCHES = "shown_switches"
OPT_ESSENTIAL_DOMAINS = "essential_domains"   # in the room where the person is, these are always shown, on or off
DEFAULT_ESSENTIAL_DOMAINS = ["climate", "cover", "fan", "humidifier", "light"]
OPT_ATTACHED_MODE = "attached_mode"     # how rooms are attached to the room one is in: "manual" (OPT_ATTACHED) or "auto" (Home Structure)
OPT_ATTACHED = "attached_rooms"         # {main area id: [attached area id]}, used in "manual" mode
OPT_WHOLE_HOUSE = "whole_house"         # keep the tabs of the whole home (one per floor) after "Now" (default: False)
ATTACHED_MODES = ("manual", "auto")
OPT_NEIGHBOURS = "neighbours"           # {area id: [neighbouring area id]} chosen per room; replaces Home Structure for that room
OPT_COUNT_WALLS = "count_walls"         # with Home Structure, rooms sharing a wall are neighbours too (default: True)
OPT_TABS = "tabs"                       # tabs added after "Now" (see tabs.py)
OPT_SECURITY_HIDDEN = "security_hidden" # entities never shown in "Security" (duplicates, devices still being tested)
OPT_MEASURES_SOURCE = "measures_source" # "home_structure" (the sensor it retains for each type) or "all" (every sensor of the room)
MEASURES_SOURCES = ("home_structure", "all")
# measures shown with the room's controls, in this order
MEASURE_CLASSES = ("temperature", "humidity", "carbon_dioxide", "pm25", "pm10", "pm1", "volatile_organic_compounds",
                   "volatile_organic_compounds_parts", "aqi", "ozone", "nitrogen_dioxide", "carbon_monoxide")
