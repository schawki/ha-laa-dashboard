# LAA Dashboard

*Location & Activity Aware Dashboard* for Home Assistant: a dashboard that adapts to who is looking at it. [Français](docs/README.fr.md)

> **Honest limits.** LAA Dashboard filters what the dashboard it builds *displays*. It is **not access control**: every logged-in Home Assistant user can still reach every entity through the API or by typing a page address. Do not rely on it to protect something sensitive.

## 0.1 — what it does

- **Profiles** (adult, child, guest…) attached to Home Assistant users. Each profile limits the rooms, the types of entities (domains) and the single entities shown.
- **Deny wins.** Order: hidden entity → shown entity → hidden type → rooms → types. **Cameras are hidden by default** for non-administrators; a profile can show them.
- **A dashboard strategy** (`custom:laa-dashboard`) that builds one view per floor with a section per room and native tile cards, from your areas and floors.
- **"View as"** preview in the administrators' panel.
- **Optional redirect** of non-administrators to the dashboard when they open Home Assistant (once per browser session).
- Users without a profile see the default profile, or nothing. Administrators see everything.

## 0.2 — where each person is, and "Now"

- **Location of each person**, set up in the panel's **Location** tab, in one of two ways:
  - **from the person's devices** (phone, watch, ring…): each device can have a *room source* (an entity giving the room, such as the Bermuda *Area* sensor), *presence trackers* (iCloud3, companion app…) and a *charging entity*. The person is where the device that **moved last** is: a phone forgotten on a desk does not move, the watch that leaves does. A new room is accepted after a few seconds of stability (setting); leaving and coming home count at once. A device's own trackers saying *away* override its room. Optionally, a device on charge is ignored.
  - **from an existing entity**: an `input_text` or sensor holding a room name, a `person` or a `device_tracker`.
  - With nothing set, the `person` linked to the user still gives *home* or *away*.
  - **Activities** (0.2.3) come first: an entity whose state says the person is busy somewhere precise (playing on the console of the living room, for example), with a condition (*is one of* / *is none of*), a room (the entity's own, or one chosen) and an optional confirmation entity. While one is going on, the person is in its room; when it ends, the devices count again.
- **Room hints** (0.2.4, optional per person): a presence sensor or a media player of a room says someone may be there, not who. It is used only as a hint, when the room is unknown or the devices have not moved for a while (30 minutes by default), and is shown as such. It never wins over an activity or a device that just moved. Two ways: from Home Structure (the presence sensor it chose and the media players of the rooms the person is the only usual occupant of), or entities chosen in the panel.
- **Plugs and switches hidden by default** (0.2.7): a plug can power something important, so none is shown in the dashboard unless listed in the panel (a box turns this off). Lights made from a plug stay. Display filter only, like the rest.
- **Guided setup**: a proposal built from the trackers already attached to the user's `person` in Home Assistant, with the room source and charging entity found on the same devices. Computers with the companion app are left out. Nothing is guessed from names, and **nothing is created** in Home Assistant (no entity, no helper).
- **Home Structure is optional.** When it is installed, a person at home in an unknown room who has a single usual room is assumed to be there (marked as such; can be turned off per person).
- **"Now" view**, first in the dashboard and live: where you are; in a room, its **essential controls always**, on or off, lit ones first (lights, climate, fans, covers by default, a setting in the panel, since 0.2.8; *turn the lights off* when two or more are on), then the other devices that are running (three or more of one type folded into one line, with *turn all off*) and, folded, the rest of the room; away, what is still on at home, by room. Only what the person's profile allows.
- **Preview** of anyone's "Now", with a simulated location (a room, or away), in the Location tab.

## 0.3 — the rooms around you

- **"Now" around the person**, at home: the room and the **rooms that go with it** with all their essential controls; then only what is on in the **adjacent rooms** (Home Structure), in the **rest of the floor** (folded by room) and **still on elsewhere**.
- **Rooms that go together**, two ways: chosen in the panel (bedroom → dressing, bathroom), or from Home Structure: a room without a presence sensor goes with its only neighbour that has one (a corridor leading to several rooms with a sensor goes with none). In an attached room, the whole group is shown.
- **"Still on elsewhere"** is a profile setting: *always*, *only where nobody is* (a room counts as occupied when LAA places someone there or its presence sensor is on, the main room counting for its attached rooms) or *never*. Administrators: always. Who is where is never sent, only which rooms are occupied, and only for that rule.
- **The tabs of the whole home** (one per floor) are no longer shown, unless a box in the panel keeps them.
- **0.3.1:** a room may go with several rooms (a bathroom and a corridor shared by two bedrooms; in the shared room itself, it is shown alone). **Neighbours** are chosen per room in the panel, or, for a room without a list, taken from Home Structure: ways through and, by default, rooms sharing a wall.

- **0.3.2 — "Where is everyone"**: a tab right after "Now", live, with each person of the home: the room or the zone, since when and from which device (a usual room or a hint is marked as such). A profile setting says what it shows: *the room*, *home or away only* or *hidden* (no tab, the default for a profile). Administrators see the rooms. Only what the level allows leaves Home Assistant.
- **0.3.3 — added tabs**: tabs of your own after "Now" and "Where is everyone" (prayer times, for example), set in the panel: a view copied from one of your dashboards (Home Assistant sends its cards, so it shows even to someone who cannot open that dashboard, and it follows the changes made to it) or a list of entities. Each tab can be limited to some profiles. The cards of a copied view are shown as they are: the profile's filters do not apply inside them.
- **0.3.4 — "Security"**: a tab with a live summary at the top ("everything is closed", or what needs attention: a leak, smoke, a triggered or disarmed alarm, an unlocked lock, an open door or window), then locks, alarm, doors and windows, detectors and cameras. Everything is found by type, nothing to create, and cut to what the profile may see (cameras included). A profile setting shows or hides the tab (shown by default). Since 0.3.5, a "Never in Security" list in the panel leaves out duplicates or devices still being tested.
- **0.3.6 — measures of the room**: in "Now", the temperature, humidity and air quality (CO₂, PM2.5, PM10, VOC, AQI, ozone, NO₂, CO) of the room and of the rooms that go with it, as chips above its controls; a tap opens the sensor and its history. They follow the person from room to room. Which sensor, two ways: the one Home Structure retains for each type (default, when installed) or every sensor of the room. Humidifiers and dehumidifiers join the types always shown by default.
- **0.3.7 — what plays here**: in "Now", a player of the room that plays (or is paused) gets Home Assistant's big media card (picture, title, controls) above the room's controls; the others stay small tiles. Duplicates of one device (the same TV seen by several integrations) are best left out with "Never in Now", keeping the entity with the most controls.
- **0.3.8 — activity priority**: each activity is either *always* first while it lasts, or first *until a device moves*: it then counts as a move when it starts, and a device that later goes to another room, or leaves, wins (the last that moved).
- **0.3.9 — shared accounts and presence check** (both off until set up, in the Location tab): an activity on an *account several people use* (a console session opened with a parent's account) places someone only when exactly one of the people it may be is at home, marked "probably"; otherwise nobody. And *presence sensors you trust*, chosen in the panel or taken from Home Structure, can contradict a location: a move to a room where they see nobody waits up to two minutes, and a person placed in a room empty for five minutes is marked "to check" (both times are settings). A shared account is also ignored in a room empty for that long.
- **0.3.10 — more careful locations**: the *owner of a shared account* can be named: while the owner is in the room, nobody else is placed there. An activity survives an entity that is *unavailable* for a moment (2 minutes by default, a setting per activity) and keeps its start time. And, per person, a device that has *not moved for some hours* can stop giving its room (off by default): its owner is still at home, in an unknown or usual room.

## Install

1. HACS → custom repository → this repository (category *Integration*), install, restart.
2. Settings → Devices & services → add **LAA Dashboard**.
3. Open **LAA Dashboard** in the sidebar (administrators): create profiles, assign users, then **Create the dashboard** (an ordinary storage dashboard using the strategy, visible to non-administrators) and save.

## Develop

`pip install pytest-homeassistant-custom-component && pytest`; `cd panel && npm ci && npm run build` (the bundles in `frontend/` are committed); `python panel/test/run.py` for the browser checks.

Roadmap: 0.3 situations such as the night · 0.4 permanent panels and per-person blocks, "away" content chosen by interest · 0.5 each person edits their own dashboard.
