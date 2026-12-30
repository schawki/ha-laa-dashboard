"""Browser checks of the built bundles (Playwright). Run: python panel/test/run.py"""
import json, pathlib, sys
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[2] / "custom_components/laa_dashboard/frontend"
VIEW = {"profile": {"id": "p", "name": "Kid"}, "other": {"light": [{"entity_id": "light.x", "name": "X"}]},
        "floors": [{"id": "ground", "name": "Ground", "rooms": [{"id": "salon", "name": "Salon", "entities": {"light": [{"entity_id": "light.a", "name": "A"}]}}]}]}
CFG = {"profiles": [{"id": "p", "name": "Kid", "user_ids": [], "rooms_mode": "all", "rooms": [], "domains_mode": "all", "domains": [], "deny_domains": ["camera"], "deny_entities": [], "allow_entities": []}],
       "default_profile_id": None, "redirect_non_admins": False, "dashboard_path": "maison", "locations": {}}  # an old address, without hyphen
LOC = {"state": "home", "area_id": "salon", "area_name": "Salon", "zone": None, "since": "2026-12-19T10:00:00+00:00", "source": "Watch", "assumed_room": False,
       "mode": "calculated", "usual_area_ids": [], "home_structure": True}
NOW_HOME = {"location": LOC, "room": {"id": "salon", "name": "Salon"}, "areas": {"salon": "Salon", "bureau": "Bureau"},
            "entities": [{"entity_id": f"light.l{i}", "domain": "light", "area_id": "salon"} for i in range(3)]
                        + [{"entity_id": "light.off", "domain": "light", "area_id": "salon"}, {"entity_id": "media_player.tv", "domain": "media_player", "area_id": "salon"},
                           {"entity_id": "media_player.hp", "domain": "media_player", "area_id": "salon"},
                           {"entity_id": "switch.plug", "domain": "switch", "area_id": "salon"}, {"entity_id": "light.desk", "domain": "light", "area_id": "bureau"}],
            "essential_domains": ["climate", "cover", "fan", "light"]}
NEAR_ROOMS = {"salon": "Salon", "dressing": "Dressing", "bureau": "Bureau", "cuisine": "Cuisine", "chambre": "Chambre", "garage": "Garage"}
NOW_NEAR = {"location": LOC, "room": {"id": "salon", "name": "Salon"}, "areas": NEAR_ROOMS, "essential_domains": ["light"],
            "entities": [{"entity_id": f"light.n_{r}", "domain": "light", "area_id": r} for r in NEAR_ROOMS],
            "group": ["salon", "dressing"], "adjacent": ["bureau"], "floor": ["cuisine"], "elsewhere": "empty",
            "occupied": [], "presence": {"chambre": "binary_sensor.chambre"}, "main_of": {"dressing": ["salon"]},
            "measures": {"salon": ["sensor.salon_temp", "sensor.salon_missing"]}}
PEOPLE = {"level": "room", "people": [
    {"entity_id": "person.zayn", "name": "Zayn", "picture": None, "state": "home", "zone": None, "area_name": "Chambre de Zayn",
     "since": "2026-12-20T09:05:00+00:00", "source": "Montre", "assumed_room": False, "activity": False, "hint": True},
    {"entity_id": "person.adam", "name": "Adam", "picture": None, "state": "away", "zone": "École", "area_name": None, "since": None,
     "source": "iPhone", "assumed_room": False, "activity": False, "hint": False},
    {"entity_id": "person.lea", "name": "Lea", "picture": None, "state": "home", "zone": None, "area_name": "Salon", "since": None,
     "source": "Console", "assumed_room": False, "activity": True, "hint": False, "probable": True, "to_check": False},
    {"entity_id": "person.max", "name": "Max", "picture": None, "state": "home", "zone": None, "area_name": "Bureau", "since": None,
     "source": "iPhone", "assumed_room": False, "activity": False, "hint": False, "probable": False, "to_check": True}]}
NOW_AWAY = {**NOW_HOME, "location": {**LOC, "state": "away", "area_id": None, "zone": "Gym"}, "room": None}
LCAT = {"room_sources": [{"entity_id": "sensor.phone_area", "name": "Phone Area", "device": "Phone", "platform": "bermuda"}],
        "trackers": [{"entity_id": "device_tracker.phone", "name": "Phone", "device": "Phone", "platform": "icloud3"}], "charging": [], "entity_sources": [],
        "home_structure": True, "entities": [{"entity_id": "sensor.ban_now_playing", "name": "Now playing"}], "users": [{"id": "u1", "name": "Adam", "person": "person.adam", "proposal": {"mode": "calculated", "entity_id": None,
        "devices": [{"id": "d1", "name": "Phone", "room_entity": "sensor.phone_area", "trackers": [], "charging_entity": None}], "stable_seconds": 10,
        "ignore_charging": False, "use_usual_rooms": True}, "private_rooms": ["salon"]},
        {"id": "svc", "name": "Mosquitto", "person": None, "proposal": {"mode": "none", "entity_id": None, "devices": [], "stable_seconds": 10,
         "ignore_charging": False, "use_usual_rooms": True}, "private_rooms": []}]}
STATES = {**{f"light.l{i}": {"state": "on", "attributes": {"friendly_name": f"Lamp {i}"}} for i in range(3)},
          "light.off": {"state": "off", "attributes": {"friendly_name": "Off lamp"}}, "media_player.tv": {"state": "on", "attributes": {"friendly_name": "TV"}},
          "media_player.hp": {"state": "playing", "attributes": {"friendly_name": "HomePod"}},
          "switch.plug": {"state": "off", "attributes": {"friendly_name": "Plug"}}, "light.desk": {"state": "on", "attributes": {"friendly_name": "Desk"}},
          **{f"light.n_{r}": {"state": "off" if r == "dressing" else "on", "attributes": {"friendly_name": r}} for r in NEAR_ROOMS},
          "binary_sensor.chambre": {"state": "on", "attributes": {}},
          "sensor.salon_temp": {"state": "21.5", "attributes": {"unit_of_measurement": "°C", "device_class": "temperature", "friendly_name": "Salon T"}},
          "person.adam": {"state": "home", "attributes": {"device_trackers": ["device_tracker.phone"]}}}
CAT = {"users": [{"id": "u1", "name": "Adam", "is_admin": False}], "floors": [], "areas": [{"id": "salon", "name": "Salon", "floor_id": None},
       {"id": "dressing", "name": "Dressing", "floor_id": None}], "domains": ["camera", "light", "switch"],
       "entities": [{"entity_id": "switch.kettle", "name": "Kettle", "domain": "switch"}, {"entity_id": "light.a", "name": "A", "domain": "light"}]}

HASS = """window.calls=[]; window.subs=[]; const R=%s; window.R=R; window.loadCardHelpers=async()=>({createCardElement:(c)=>{const d=document.createElement('div'); d.className=c.type==='media-control'?'media-control':'tile'; d.textContent=c.entity; return d;}});
 window.hass={language:'en',states:R.states,localize:()=>'',callService:async(...a)=>window.calls.push({service:a}),
 connection:{subscribeMessage:async(cb,m)=>{window.calls.push(m); window.subs.push(cb); if(m.type==='laa_dashboard/subscribe_now') cb(R.now); if(m.type==='laa_dashboard/locations_state') cb({u1:R.now.location}); if(m.type==='laa_dashboard/subscribe_people') cb(R.people); return ()=>{};}},
 callWS:async(m)=>{window.calls.push(m); if(m.type==='laa_dashboard/location_catalog')return R.lcat;
 if(m.type==='laa_dashboard/view')return R.view; if(m.type==='laa_dashboard/me')return R.me; if(m.type==='laa_dashboard/get_config')return R.cfg;
 if(m.type==='laa_dashboard/catalog')return R.cat; if(m.type==='laa_dashboard/save_config')return m; if(m.type==='lovelace/dashboards/list')return [{url_path:'prieres',title:'Prières',mode:'storage'}];
 if(m.type==='lovelace/config')return {views:[{path:'p',title:'Prières'}]}; return {};}};"""


def main():
    ok = True
    def check(name, cond):
        nonlocal ok
        print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page()
        errors = []; pg.on("pageerror", lambda e: errors.append(str(e)))
        data = json.dumps({"view": VIEW, "me": {"redirect": True, "dashboard_path": "maison", "is_admin": False}, "cfg": CFG, "cat": CAT,
                           "people": PEOPLE, "now": NOW_HOME, "lcat": LCAT, "states": STATES})
        # strategy + redirect
        pg.route("http://t/", lambda r: r.fulfill(content_type="text/html", body="<home-assistant></home-assistant>"))
        pg.route("http://t/maison", lambda r: r.fulfill(content_type="text/html", body="x"))
        pg.goto("http://t/")
        pg.evaluate("(h)=>{const ha=document.querySelector('home-assistant'); " + (HASS % data) + " ha.hass=window.hass;}", None)
        pg.add_script_tag(content=(ROOT / "laa-dashboard.js").read_text(), type="module")
        pg.wait_for_function("location.pathname==='/maison'", timeout=5000)
        check("non-admin redirected from / to the dashboard once", pg.evaluate("location.pathname") == "/maison")
        # the element name Home Assistant itself looks for: ll-strategy-<config type>-<type without "custom:">
        ha_name = "ll-strategy-dashboard-" + "custom:laa-dashboard"[len("custom:"):]
        check("the strategy is registered under the names Home Assistant looks for",
              pg.evaluate(f"!!customElements.get('{ha_name}') && !!customElements.get('ll-strategy-laa-dashboard')"))
        cfg = pg.evaluate(f"customElements.get('{ha_name}').generate({{}}, window.hass)")
        check("'Now' first, then one view per floor plus 'Other'", [v["title"] for v in cfg["views"]] == ["Now", "Ground", "Other"])
        check("the Now view holds the live card", cfg["views"][0]["sections"][0]["cards"][0]["type"] == "custom:laa-now-card")
        cfg2 = pg.evaluate(f"customElements.get('{ha_name}').generate({{}}, {{...window.hass, callWS: async()=>({{...window.R.view, whole_house:false}})}})")
        check("without the whole-home tabs, only 'Now'", [v["title"] for v in cfg2["views"]] == ["Now"])
        cfg3 = pg.evaluate(f"customElements.get('{ha_name}').generate({{}}, {{...window.hass, callWS: async()=>({{...window.R.view, whole_house:false, people:'presence'}})}})")
        check("'Where is everyone' right after 'Now' when the profile allows it", [v["title"] for v in cfg3["views"]] == ["Now", "Where is everyone"])
        tabs = [{"id": "pr", "title": "Prières", "icon": "mdi:mosque", "view": {"cards": [{"type": "markdown", "content": "x"}]}},
                {"id": "ex", "title": "Extra", "icon": "", "entities": ["light.a"]}, {"id": "lost", "title": "Lost", "icon": "", "missing": True}]
        sec = {"lock": [{"entity_id": "lock.front", "name": "Front", "area": "Hall"}],
               "opening": [{"entity_id": "binary_sensor.win", "name": "Window", "area": ""}],
               "detector": [{"entity_id": "binary_sensor.leak", "name": "Leak", "area": "Bath"}],
               "camera": [{"entity_id": "camera.garden", "name": "Garden", "area": ""}]}
        cfg5 = pg.evaluate(f"(sec)=>customElements.get('{ha_name}').generate({{}}, {{...window.hass, callWS: async()=>({{...window.R.view, whole_house:false, security: sec}})}})", sec)
        secv = next((v for v in cfg5["views"] if v["title"] == "Security"), None)
        check("a 'Security' tab: live summary, then a section per kind, cameras as pictures",
              secv is not None and secv["sections"][0]["cards"][0]["type"] == "custom:laa-security-card"
              and [c["heading"] for c in [sec_["cards"][0] for sec_ in secv["sections"][1:]]] == ["Locks", "Doors and windows", "Detectors", "Cameras"]
              and secv["sections"][-1]["cards"][1]["type"] == "picture-entity")
        pg.evaluate("""(sec)=>{ const el=document.createElement('laa-security-card'); el.id='sec'; el.setConfig({groups: sec});
          el.hass={...window.hass, states:{...window.hass.states, 'lock.front':{state:'locked'}, 'binary_sensor.win':{state:'off'}, 'binary_sensor.leak':{state:'off'}}};
          document.body.appendChild(el); }""", sec)
        pg.wait_for_timeout(100)
        check("security summary: all closed", "Everything is closed" in pg.evaluate("document.querySelector('#sec').shadowRoot.textContent"))
        pg.evaluate("""()=>{ const el=document.querySelector('#sec'); el.hass={...el.hass, states:{...el.hass.states, 'binary_sensor.win':{state:'on'}, 'binary_sensor.leak':{state:'on'}, 'lock.front':{state:'unlocked'}}}; }""")
        pg.wait_for_timeout(100)
        rows = pg.evaluate("[...document.querySelector('#sec').shadowRoot.querySelectorAll('.row')].map(r=>r.textContent.replace(/\\s+/g,' ').trim())")
        check("security summary: the leak first, then the unlocked lock and the open window", len(rows) == 3 and rows[0].startswith("Leak") and "unlocked" in rows[1] and "open" in rows[2])
        cfg4 = pg.evaluate(f"(tabs)=>customElements.get('{ha_name}').generate({{}}, {{...window.hass, callWS: async()=>({{...window.R.view, whole_house:false, people:'room', tabs}})}})", tabs)
        check("added tabs after 'Where is everyone', a copied view keeps its cards under the tab's title",
              [v["title"] for v in cfg4["views"]] == ["Now", "Where is everyone", "Prières", "Extra", "Lost"]
              and cfg4["views"][2]["cards"] == [{"type": "markdown", "content": "x"}] and cfg4["views"][2]["icon"] == "mdi:mosque"
              and cfg4["views"][3]["sections"][0]["cards"] == [{"type": "tile", "entity": "light.a"}] and "not found" in json.dumps(cfg4["views"][4]))
        pg.evaluate("()=>{const el=document.createElement('laa-people-card'); el.id='ppl'; el.setConfig({}); el.hass=window.hass; document.body.appendChild(el);}")
        pg.wait_for_selector("#ppl >> text=Chambre de Zayn")
        txt = pg.evaluate("document.querySelector('#ppl').shadowRoot.textContent")
        check("people card: probable and to-check marks", "(probably)" in txt and "(to check: nobody is seen there)" in txt)
        check("people card: room with its hint mark, zone when away, source", "(hint)" in txt and "École" in txt and "Montre" in txt)
        check("tiles for each entity", cfg["views"][1]["sections"][0]["cards"][1] == {"type": "tile", "entity": "light.a"})
        # the "Now" card
        pg.evaluate("()=>{const c=document.createElement('laa-now-card'); c.setConfig({}); c.hass=window.hass; c.id='now'; document.body.appendChild(c);}")
        pg.wait_for_selector("#now >> text=You are in")
        check("headline names the room", "Salon" in pg.locator("#now .head").inner_text())
        tiles = pg.evaluate("[...document.querySelector('#now').shadowRoot.querySelectorAll('.tile')].map(t=>t.textContent)")
        check("the room's lights are always there, on ones first, the off one too", tiles[:4] == ["light.l0", "light.l1", "light.l2", "light.off"])
        check("a TV that is on (not playing) shows as running, in a small tile", "media_player.tv" in tiles and pg.locator("#now >> text=Running here").count() >= 1)
        big = pg.evaluate("[...document.querySelector('#now').shadowRoot.querySelectorAll('.players .media-control')].map(t=>t.textContent)")
        check("a playing player gets a big media card, not a tile", big == ["media_player.hp"] and "media_player.hp" not in tiles
              and pg.locator("#now >> text=Playing here").count() == 1)
        shadow = "document.querySelector('#now').shadowRoot.textContent"
        check("a light on in another room is under 'Still on elsewhere', not with the room's controls",
              tiles[-1] == "light.desk" and pg.locator("#now >> text=Still on elsewhere").count() == 1 and "Salon" in pg.evaluate(shadow))
        check("a plug that is off is folded", pg.locator("#now >> text=Also in this room (1)").count() == 1 and "switch.plug" not in tiles)
        pg.locator("#now >> text=Turn the lights off").click()
        check("turning the lights off calls the service for the 3 lit ones", any(c.get("service", [None, None, {}])[2].get("entity_id") == ["light.l0", "light.l1", "light.l2"] for c in pg.evaluate("window.calls") if "service" in c))
        pg.evaluate("(n)=>window.subs[window.subs.length-1](n)", NOW_NEAR)
        pg.wait_for_selector("#now >> text=Next door")
        tiles = pg.evaluate("[...document.querySelector('#now').shadowRoot.querySelectorAll('.tile')].map(t=>t.textContent)")
        check("the attached room comes with all its controls, even off", "light.n_dressing" in tiles and "light.n_salon" in tiles)
        check("an adjacent room shows what is on", "light.n_bureau" in tiles)
        ms = pg.evaluate("[...document.querySelector('#now').shadowRoot.querySelectorAll('.measure')].map(m=>m.textContent.trim())")
        check("the room's measures are shown with its controls (a missing sensor left out)", ms == ["21.5 °C"])
        check("the rest of the floor is folded by room", pg.locator("#now >> text=Cuisine · 1 on").count() == 1 and "light.n_cuisine" not in tiles)
        check("far away: shown where nobody is, not where the presence sensor is on",
              "light.n_garage" in tiles and "light.n_chambre" not in tiles and pg.locator("#now >> text=Still on elsewhere").count() == 1)
        pg.evaluate("(n)=>window.subs[window.subs.length-1](n)", {**NOW_NEAR, "elsewhere": "always"})
        pg.wait_for_timeout(100)
        check("parents: far rooms always", "light.n_chambre" in pg.evaluate("[...document.querySelector('#now').shadowRoot.querySelectorAll('.tile')].map(t=>t.textContent)"))
        pg.evaluate("(n)=>window.subs[window.subs.length-1](n)", NOW_AWAY)
        pg.wait_for_selector("#now >> text=Still on at home")
        txt = pg.evaluate(shadow)
        check("away: zone and what is still on, by room", "Gym" in txt and "Bureau" in txt and "Salon" in txt and "3 on" in txt)
        # panel
        pg2 = b.new_page(); pg2.on("pageerror", lambda e: errors.append(str(e)))
        pg2.route("http://t/", lambda r: r.fulfill(content_type="text/html", body="<body></body>")); pg2.goto("http://t/")
        pg2.evaluate(HASS % data); pg2.add_script_tag(content=(ROOT / "laa-dashboard-panel.js").read_text(), type="module")
        pg2.evaluate("()=>{const el=document.createElement('laa-dashboard-panel'); el.hass=window.hass; document.body.appendChild(el);}")
        pg2.wait_for_selector("laa-dashboard-panel >> text=Profiles")
        check("panel lists the profile", pg2.locator("laa-dashboard-panel >> .tabs:not(.main) button.plain.on").inner_text() == "Kid")
        check("camera is hidden by default (checked)", pg2.locator("laa-dashboard-panel >> text=camera").count() >= 1)
        pg2.locator("laa-dashboard-panel >> select").last.select_option("p")
        pg2.wait_for_selector("laa-dashboard-panel >> text=Salon")
        check("preview shows rooms", pg2.locator("laa-dashboard-panel >> text=Salon").count() >= 1)
        pg2.locator("laa-dashboard-panel >> text=Save").click()
        pg2.wait_for_selector("laa-dashboard-panel >> text=Saved")
        pg2.locator("laa-dashboard-panel >> text=Create the dashboard").click()
        pg2.wait_for_selector("laa-dashboard-panel >> text=needs a hyphen")
        check("an address without hyphen is refused with a clear message", not any(c.get("type") == "lovelace/dashboards/create" for c in pg2.evaluate("window.calls")))
        tas = pg2.locator("laa-dashboard-panel textarea")
        tas.nth(tas.count() - 1).fill("light.plug_dnd"); tas.nth(tas.count() - 1).dispatch_event("change")
        check("save sends the config", any(c.get("type") == "laa_dashboard/save_config" for c in pg2.evaluate("window.calls")))
        pg2.locator("laa-dashboard-panel >> label:has-text('Kettle') input").check()
        pg2.locator("laa-dashboard-panel >> button:text-is('Save')").click(); pg2.wait_for_timeout(200)
        last = [c for c in pg2.evaluate("window.calls") if c.get("type") == "laa_dashboard/save_config"][-1]
        check("plugs are hidden by default and a chosen one is listed", last.get("hide_switches", True) is True and last.get("shown_switches") == ["switch.kettle"])
        check("only switches are offered in the plug list", pg2.locator("laa-dashboard-panel >> label:has-text('A light.a')").count() == 0)
        pg2.locator("laa-dashboard-panel >> details[data-room=salon] summary").click()
        pg2.locator("laa-dashboard-panel >> details[data-room=salon] .checks").first.locator("label:has-text('Dressing') input").check()
        pg2.locator("laa-dashboard-panel >> details[data-room=salon] .checks").last.locator("label:has-text('Dressing') input").check()
        pg2.locator("laa-dashboard-panel >> text=rooms sharing a wall").click()
        pg2.locator("laa-dashboard-panel >> select:has(option[value=empty])").select_option("empty")
        pg2.locator("laa-dashboard-panel >> select:has(option[value=presence])").select_option("presence")
        pg2.locator("laa-dashboard-panel >> select:has(option[value=shown])").select_option("hidden")
        pg2.locator("laa-dashboard-panel >> button:text-is('Save')").click(); pg2.wait_for_timeout(200)
        last = [c for c in pg2.evaluate("window.calls") if c.get("type") == "laa_dashboard/save_config"][-1]
        check("rooms that go together and the far-rooms rule are saved",
              last.get("attached_rooms") == {"salon": ["dressing"]} and last.get("attached_mode", "manual") == "manual" and last["profiles"][0].get("elsewhere") == "empty")
        pg2.locator("laa-dashboard-panel >> text=Add a tab").click()
        pg2.locator("laa-dashboard-panel .tab-edit input[type=text]").first.fill("Prières")
        pg2.locator("laa-dashboard-panel .tab-edit select").first.select_option("prieres")
        pg2.wait_for_selector("laa-dashboard-panel .tab-edit option[value=p]", state="attached")
        pg2.locator("laa-dashboard-panel .tab-edit select").nth(1).select_option("p")
        pg2.locator("laa-dashboard-panel >> button:text-is('Save')").click(); pg2.wait_for_timeout(200)
        last = [c for c in pg2.evaluate("window.calls") if c.get("type") == "laa_dashboard/save_config"][-1]
        tb = (last.get("tabs") or [{}])[0]
        check("an added tab copying a dashboard's view is saved", tb.get("title") == "Prières" and tb.get("dashboard") == "prieres" and tb.get("view") == "p" and tb.get("source") == "view")
        pg2.locator("laa-dashboard-panel textarea.sec-hidden").fill("lock.cloud\ncamera.dup")
        pg2.locator("laa-dashboard-panel textarea.sec-hidden").dispatch_event("change")
        pg2.locator("laa-dashboard-panel >> button:text-is('Save')").click(); pg2.wait_for_timeout(200)
        last = [c for c in pg2.evaluate("window.calls") if c.get("type") == "laa_dashboard/save_config"][-1]
        pg2.locator("laa-dashboard-panel >> text=Every sensor of the room").click()
        pg2.locator("laa-dashboard-panel >> button:text-is('Save')").click(); pg2.wait_for_timeout(200)
        last2 = [c for c in pg2.evaluate("window.calls") if c.get("type") == "laa_dashboard/save_config"][-1]
        check("the measures source is saved", last2.get("measures_source") == "all")
        check("the 'Never in Security' list is saved", last.get("security_hidden") == ["lock.cloud", "camera.dup"])
        check("the 'Security' tab setting of the profile is saved", last["profiles"][0].get("security") == "hidden")
        check("the 'Where is everyone' level of the profile is saved", last["profiles"][0].get("people") == "presence")
        check("chosen neighbours and the walls setting are saved", last.get("neighbours") == {"salon": ["dressing"]} and last.get("count_walls") is False)
        check("the 'never in Now' list is saved", [c for c in pg2.evaluate("window.calls") if c.get("type") == "laa_dashboard/save_config"][-1].get("now_hidden") == ["light.plug_dnd"])
        # Location tab
        pg2.locator("laa-dashboard-panel >> text=Location").first.click()
        pg2.wait_for_selector("laa-location-tab >> text=Adam")
        check("live location shown", pg2.locator("laa-location-tab >> text=At home · in Salon").count() >= 1)
        check("accounts without a person are folded", pg2.locator("laa-location-tab details:not([open]) >> text=Accounts without a person (1)").count() == 1)
        check("Home Structure detected", pg2.locator("laa-location-tab >> text=Home Structure is installed").count() == 1)
        pg2.locator("laa-location-tab select").first.select_option("calculated")
        pg2.locator("laa-location-tab >> text=Propose from the person's trackers").click()
        check("proposal fills a device with its room source", pg2.locator("laa-location-tab .device").count() == 1)
        pg2.locator("laa-dashboard-panel >> button:text-is('Save')").click()
        pg2.wait_for_timeout(200)
        saved = [c for c in pg2.evaluate("window.calls") if c.get("type") == "laa_dashboard/save_config"][-1]
        check("save sends the locations", saved["locations"]["u1"]["devices"][0]["room_entity"] == "sensor.phone_area")
        pg2.locator("laa-location-tab >> text=+ Add an activity").first.click()
        ent = pg2.locator("laa-location-tab input[list=laa-entities]").first
        ent.fill("sensor.ban_now_playing"); ent.dispatch_event("change")
        pg2.locator("laa-location-tab select:has(option[value=is_not])").first.select_option("is_not")
        pg2.locator("laa-location-tab select.priority").first.select_option("until_move")
        pg2.locator("laa-dashboard-panel >> button:text-is('Save')").click()
        pg2.wait_for_timeout(200)
        saved = [c for c in pg2.evaluate("window.calls") if c.get("type") == "laa_dashboard/save_config"][-1]
        act = saved["locations"]["u1"]["activities"]
        check("an activity is added and saved", len(act) == 1 and act[0]["entity_id"] == "sensor.ban_now_playing" and act[0]["op"] == "is_not")
        check("its priority is saved", act[0].get("priority") == "until_move")
        pg2.locator("laa-location-tab >> text=Use room hints").first.click()
        check("hints from Home Structure name the private room", pg2.locator("laa-location-tab >> text=Salon").count() >= 1)
        pg2.locator("laa-dashboard-panel >> button:text-is('Save')").click()
        pg2.wait_for_timeout(200)
        saved = [c for c in pg2.evaluate("window.calls") if c.get("type") == "laa_dashboard/save_config"][-1]
        check("hints are saved", saved["locations"]["u1"]["hints"] == {"enabled": True, "source": "home_structure", "minutes": 30, "entities": []})
        pg2.locator("laa-location-tab >> text=+ Add a shared account").click()
        ent = pg2.locator("laa-location-tab .shared input[list=laa-entities]").first
        ent.fill("sensor.ban_now_playing"); ent.dispatch_event("change")
        pg2.locator("laa-location-tab .shared input[value=u1]").check()
        pg2.locator("laa-location-tab .shared select.owner").select_option("u1")
        out = pg2.locator("laa-location-tab .shared input.outage"); out.fill("0"); out.dispatch_event("change")
        st = pg2.locator("laa-location-tab input.stale").first; st.fill("12"); st.dispatch_event("change")
        pg2.locator("laa-location-tab >> text=Check locations with presence sensors").click()
        pg2.locator("laa-location-tab .check >> text=+ Add an entity").click()
        ent = pg2.locator("laa-location-tab .check input[list=laa-entities]")
        ent.fill("binary_sensor.salon"); ent.dispatch_event("change")
        pg2.locator("laa-location-tab .check select").select_option("salon")
        hold = pg2.locator("laa-location-tab .check input[data-k=hold_seconds]"); hold.fill("0"); hold.dispatch_event("change")
        pg2.locator("laa-dashboard-panel >> button:text-is('Save')").click(); pg2.wait_for_timeout(200)
        saved = [c for c in pg2.evaluate("window.calls") if c.get("type") == "laa_dashboard/save_config"][-1]
        sh = saved["shared_activities"]
        check("a shared account is saved with its people", len(sh) == 1 and sh[0]["user_ids"] == ["u1"] and sh[0]["entity_id"] == "sensor.ban_now_playing")
        check("its owner and its outage (0 included) are saved", sh[0].get("owner_id") == "u1" and sh[0].get("outage_seconds") == 0)
        check("the hours before a still device is no longer trusted are saved", saved["locations"]["u1"].get("stale_hours") == 12)
        check("the presence check is saved, a hold of 0 included", saved["presence_check"] == {"enabled": True, "source": "manual", "hold_seconds": 0,
              "empty_minutes": 5, "entities": [{"entity_id": "binary_sensor.salon", "area_id": "salon"}]})
        check("the personal settings are kept", len(saved["locations"]["u1"]["activities"]) == 1 and saved["locations"]["u1"]["hints"]["enabled"])
        check("the entity picker lists the entities", pg2.locator("laa-location-tab datalist#laa-entities option").count() == 1)
        sels = pg2.locator("laa-location-tab select")
        sels.nth(sels.count() - 2).select_option("u1")
        sels.nth(sels.count() - 1).select_option("__away__")
        sub = [c for c in pg2.evaluate("window.calls") if c.get("type") == "laa_dashboard/subscribe_now"][-1]
        check("preview subscribes with the user and the simulated location", sub.get("as_user") == "u1" and sub.get("simulate") == {"state": "away"})
        check("no page errors", not errors)
        if errors: print(errors)
        b.close()
    sys.exit(0 if ok else 1)


main()
