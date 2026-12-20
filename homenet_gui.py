"""Point-and-click window for Homenet, the home network check-up (a project of nDessk).

    homenet --gui        (or run homenet with no options; homenet --text asks in the terminal)

A small web server on this computer only (127.0.0.1) serves a page to the web browser; the page drives the same
scan, questions, walk-around and to-do tracker as the terminal version. Nothing here is reachable from other
devices: the server listens on the loopback address and every request must carry a random key that is printed
in the terminal and put into the link it opens.

The page (gui/page.html, styled with Tailwind) is built into the PAGE_HTML string at the bottom of this file by
packaging/build_gui.py, so running it needs only Python.
"""
import base64
import datetime as dt
import http.server
import json
import os
import re
import secrets
import socketserver
import threading
import time
import traceback
import urllib.parse
import webbrowser

import homenet as H

FAVICON_SVG_B64 = "PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAxMDAgMTAwIj48cmVjdCB3aWR0aD0iMTAwIiBoZWlnaHQ9IjEwMCIgcng9IjIyIiBmaWxsPSIjMmY2ZmVkIi8+PHBhdGggZmlsbD0iI2ZmZiIgZD0iTTg0IDE2VjY0TDM2IDE2WiBNMTYgODRWMzZMNjQgODRaIi8+PGxpbmUgeDE9IjM1LjIiIHkxPSI2NC44IiB4Mj0iNjQuOCIgeTI9IjM1LjIiIHN0cm9rZT0iI2ZmZiIgc3Ryb2tlLXdpZHRoPSIyMCIvPjwvc3ZnPg=="  # nDessk square logo
MAX_BODY = 1 << 20
SERVED = re.compile(r"^(latest-report\.html|fridge-sheet\.html|fix-guides\.html|share-report\.html|next-checkup\.ics|"
                    r"network-report-[\w.-]+\.html)$")


class Job:
    """One long task (a scan, the guest test, writing the report) running in the background."""

    def __init__(self, kind):
        self.kind, self.state, self.log, self.error, self.result = kind, "running", [], None, None
        self.started = dt.datetime.now().isoformat(timespec="seconds")

    def view(self, since=0):
        return {"kind": self.kind, "state": self.state, "log": self.log[since:], "log_total": len(self.log),
                "error": self.error, "result": self.result}


class App:
    def __init__(self, home, defaults):
        self.home, self.defaults = home, defaults
        self.token = secrets.token_urlsafe(24)
        self.lock = threading.Lock()
        self.job = None
        self.scan = None  # the check-up in progress: {"data", "tr", "out_dir", "opts"}
        self.finder = None
        self.find_lock = threading.Lock()
        H.LOG_LISTENERS.append(self._log)

    # ---------------------------------------------------------------- jobs
    def _log(self, msg):
        if self.job and self.job.state == "running":
            self.job.log.append(str(msg).strip())

    def start(self, kind, fn):
        with self.lock:
            if self.job and self.job.state == "running":
                raise ValueError("Something is already running. Wait for it to finish.")
            job = self.job = Job(kind)

        def work():
            try:
                job.result = fn()
                job.state = "done"
            except Exception as ex:  # shown on the page; the terminal keeps the details
                traceback.print_exc()
                job.error, job.state = str(ex) or ex.__class__.__name__, "error"
        threading.Thread(target=work, daemon=True).start()
        return job.view()

    # ---------------------------------------------------------- households
    def folder(self, slug):
        if not re.match(r"^[\w.-]+$", slug or "") or slug.startswith("."):
            raise ValueError("Unknown household.")
        f = os.path.join(self.home, slug)
        real_home = os.path.realpath(self.home)
        if os.path.commonpath([real_home, os.path.realpath(f)]) != real_home:
            raise ValueError("Unknown household.")
        if not os.path.exists(os.path.join(f, "tracker.json")):
            raise ValueError("Unknown household.")
        return f

    def households(self):
        out = []
        if not os.path.isdir(self.home):
            return out
        real_home = os.path.realpath(self.home)
        for name in sorted(os.listdir(self.home)):
            f = os.path.join(self.home, name)
            # Skip links that point outside the reports folder (same rule as folder()).
            if os.path.commonpath([real_home, os.path.realpath(f)]) != real_home:
                continue
            if not os.path.exists(os.path.join(f, "tracker.json")):
                continue
            tr = H.load_tracker(f)
            cnt, sev = H.tracker_summary(tr)
            due, why = H.suggested_next_visit(tr)
            days = (due - dt.date.today()).days
            visits = tr.get("visits") or []
            out.append({"slug": name, "household": tr.get("household") or name, "current": tr.get("current") or {},
                        "open": cnt["open"] + cnt["reopened"], "done": cnt["done"], "fixed": cnt["fixed"],
                        "accepted": cnt["accepted"], "urgent": sev["critical"], "week": sev["high"],
                        "visits": len(visits), "last_visit": visits[-1]["date"] if visits else None,
                        "next_due": due.isoformat(), "due_why": why, "due_days": days,
                        "has_report": os.path.exists(os.path.join(f, "latest-report.html"))})
        out.sort(key=lambda h: h["next_due"])
        return out

    def household(self, slug):
        f = self.folder(slug)
        tr = H.load_tracker(f)
        latest = self._latest_data(f, tr)
        items = []
        for it in tr.get("items", {}).values():
            view = {k: it.get(k) for k in ("key", "title", "severity", "status", "detail", "fix", "first_seen",
                                           "fixed_on", "accepted_reason")}
            view["history"] = (it.get("history") or [])[-4:]
            view["guide"] = H.guide_for(it, latest) if latest else None
            if isinstance(view["fix"], str):
                view["fix"] = [view["fix"]]
            items.append(view)
        rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        items.sort(key=lambda i: (i["status"] not in H.ACTIVE, rank.get(i["severity"], 9), i.get("first_seen") or ""))
        due, why = H.suggested_next_visit(tr)
        devices = []
        if latest:
            names = [v["name"] for v in (tr.get("room_layout") or {}).values()]
            for d, key, label, guess in H.placement_list(latest["devices"], latest.get("gateway"), latest.get("my_ip"),
                                                          names, tr.get("device_rooms") or {}):
                devices.append(self._device_view(d, key, label, guess))
        return {"slug": slug, "household": tr.get("household") or slug, "current": tr.get("current") or {},
                "visits": [{k: v.get(k) for k in ("date", "score", "grade")} for v in tr.get("visits") or []],
                "items": items, "next_due": due.isoformat(), "due_why": why,
                "house": tr.get("house"), "room_layout": tr.get("room_layout") or {}, "devices": devices,
                "rooms": (latest or {}).get("rooms") or [], "gateway": (latest or {}).get("gateway"),
                "unknown": unknown_views(latest["devices"], latest.get("gateway"), latest.get("my_ip")) if latest else [],
                "files": {k: os.path.exists(os.path.join(f, v)) for k, v in
                          (("report", "latest-report.html"), ("fridge", "fridge-sheet.html"), ("ics", "next-checkup.ics"),
                           ("guides", "fix-guides.html"), ("share", "share-report.html"))},
                "guide_titles": H.GUIDE_TITLES,
                "tiers": [{"key": t[0], "name": t[1], "blurb": t[2]} for t in H.TIERS]}

    @staticmethod
    def _latest_data(folder, tr):
        visits = tr.get("visits") or []
        if not visits:
            return None
        try:
            with open(os.path.join(folder, visits[-1]["scan"]), encoding="utf-8") as fh:
                return json.load(fh)["data"]
        except (OSError, ValueError, KeyError):
            return None

    @staticmethod
    def _device_view(d, key, label, guess):
        c = d.get("class") or H.classify(d)
        return {"key": key, "ip": d["ip"], "label": label, "guess": guess, "category": H.CATS[c["category"]][0],
                "icon": H.CATS[c["category"]][1], "make_model": H.make_model(c) or "", "mac": d.get("mac") or "",
                "hostname": d.get("hostname") or ""}

    def track(self, slug, key, action, note):
        f = self.folder(slug)
        tr = H.load_tracker(f)
        it = tr.get("items", {}).get(key)
        if not it:
            raise ValueError("That to-do item isn't in this household's list.")
        if action not in ("d", "a", "r", "n"):
            raise ValueError("Unknown action.")
        if H.apply_track(tr, it, action, (note or "").strip()[:500] or None) and action != "n":
            tr.setdefault("work_log", []).append({"date": H.today(), "time": dt.datetime.now().strftime("%Y%m%d-%H%M%S"),
                                                  "items": [it["title"]]})
        H.save_tracker(f, tr)
        src = os.path.join(f, tr["visits"][-1]["scan"])
        with open(src, encoding="utf-8") as fh:
            d = json.load(fh)["data"]
        d["_kev"] = H.load_kev(offline=True)
        H.write_outputs(d, f, source=src, mode="track", only_latest=True, home=self.home)
        return self.household(slug)

    def save_rooms(self, slug, body):
        f = self.folder(slug)
        rooms = [clean_room(r) for r in body.get("rooms") or []]
        placed = clean_placed(body.get("device_rooms"))
        house = clean_house(body.get("house"))
        layout, renames = clean_layout(body.get("layout")), clean_renames(body.get("renames"))
        if not rooms and not placed and not house and layout is None and not renames:
            return self.household(slug)
        H.update_rooms(f, rooms, placed, house, self.home, layout=layout, renames=renames)
        return self.household(slug)

    # --------------------------------------------------------------- scan
    def start_scan(self, body):
        if body.get("permission") is not True:
            raise ValueError("Tick the box to confirm this is your network or that its owner has agreed.")
        household = str(body.get("household") or "").strip()[:60]
        if not household:
            raise ValueError("Give the home a name, e.g. 'The Smiths'.")
        house = clean_house(body.get("house"))
        offline = bool(body.get("offline"))
        net = str(body.get("network") or "").strip() or None
        if net:
            try:
                parsed = H.ipaddress.ip_network(net, strict=False)
            except ValueError:
                raise ValueError("The network range should look like 192.168.1.0/24.") from None
            if parsed.version != 4:
                raise ValueError("The network range must be IPv4, like 192.168.1.0/24.")
            if not parsed.is_private:
                raise ValueError("That isn't a private home network range (like 192.168.x.x or 10.x.x.x).")
        months = body.get("recheck_months")
        opts = Opts(household=household, auditor=str(body.get("auditor") or "").strip()[:60] or "you", network=net,
                    offline=offline, no_exposure_check=not body.get("exposure", True), no_dns_check=not body.get("dns", True),
                    oui_file=self.defaults.get("oui_file"), router_brand=None)
        out_dir = os.path.join(self.home, H.slugify(household))
        tr = H.load_tracker(out_dir, household)

        def run():
            H.log(f"Check-up for {household}" + (f" (visit {len(tr.get('visits', [])) + 1})" if tr.get("visits") else ""))
            data = H.collect_scan(opts, tr)
            data["house"] = house or tr.get("house")
            if months:
                data["recheck_months"] = max(1, min(24, int(months)))
            self.scan = {"data": data, "tr": tr, "out_dir": out_dir, "slug": H.slugify(household)}
            H.log(f"Scan finished: {len(data['devices'])} devices found.")
            return {"devices": len(data["devices"])}
        self.scan = None
        return self.start("scan", run)

    def review(self):
        s = self.need_scan()
        data, tr = s["data"], s["tr"]
        gw, me = data["gateway"], data["my_ip"]
        unknown = unknown_views(data["devices"], gw, me)
        names = [v["name"] for v in (tr.get("room_layout") or {}).values()]
        devices = [self._device_view(d, k, label, guess) for d, k, label, guess in
                   H.placement_list(data["devices"], gw, me, names, tr.get("device_rooms") or {})]
        detected = H.router_brand({k: v for k, v in data.items() if k != "router_brand"})[0]
        prev = tr.get("answers") or {}
        wifi = data.get("wifi") or {}
        return {"household": data["household"], "slug": s["slug"], "devices_found": len(data["devices"]),
                "ssid": wifi.get("ssid"), "gateway": gw, "network": data.get("network"),
                "unknown": unknown, "devices": devices, "router_detected": detected,
                "router_hint": data.get("router_brand") or tr.get("router_brand") or "",
                "brands": sorted({g[1] for g in H.ROUTER_GUIDES}),
                "wps_found": bool(data.get("wps")), "wps_on": bool((data.get("wps") or {}).get("on")),
                "questions": [{"key": k, "text": q, "prev": prev.get(k, "unset")} for k, q in H.QUESTIONS],
                "house": data.get("house") or tr.get("house"), "room_layout": tr.get("room_layout") or {},
                "visit": len(tr.get("visits") or []) + 1, "guest_test": data.get("guest_test")}

    def find_start(self, body):
        """Watch one device from the current check-up, or from a household's latest one."""
        ip, slug = str(body.get("ip") or ""), body.get("slug")
        if slug:
            f = self.folder(str(slug))
            tr = H.load_tracker(f)
            data = self._latest_data(f, tr) or {}
        else:
            data = self.need_scan()["data"]
        try:
            addr = H.ipaddress.ip_address(ip)
        except ValueError:
            raise ValueError("Pick a device from the check-up.") from None
        if addr.version != 4 or not addr.is_private or addr.is_loopback:
            raise ValueError("Pick a device from the check-up.")
        dev = next((d for d in data.get("devices") or [] if d["ip"] == ip), None)
        if not dev or ip == data.get("my_ip"):
            raise ValueError("Pick a device from the check-up.")
        if slug and dev.get("mac") and not H.mac_is_randomized(dev["mac"]):
            now = {m: i for i, m in H.arp_table().items()}.get(dev["mac"])  # it may have a new address since that visit
            if now and H.ipaddress.ip_address(now) in H.ipaddress.ip_network(data["network"]):
                dev = dict(dev, ip=now)
        c = H.classify(dev)
        label = dev.get("user_label") or c.get("name") or H.make_model(c) or H.CATS[c["category"]][0]
        ports = []
        for p in list(dev.get("ports") or [])[:4]:
            try:
                p = int(p.get("port") if isinstance(p, dict) else p)
            except (TypeError, ValueError):
                continue
            if 0 < p < 65536:
                ports.append(p)
        with self.find_lock:
            if self.finder:
                self.finder.stop()
            self.finder = Finder(dict(dev, ports=ports), label)
            return self.finder.view()

    def find_view(self):
        if not self.finder:
            return {"state": "stopped", "running": False}
        return self.finder.view()

    def find_stop(self):
        with self.find_lock:
            if self.finder:
                self.finder.stop()
        return {"ok": True}

    def save_device(self, slug, body):
        f = self.folder(slug)
        label = str(body.get("label") or "").strip()[:60]
        room = str(body.get("room") or "").strip()[:40]
        if not label and not room:
            raise ValueError("Type what it is, or which room it's in.")
        H.update_device(f, str(body.get("ip") or ""), label, room, self.home)
        return self.household(slug)

    def need_scan(self):
        if not self.scan:
            raise ValueError("No check-up in progress. Start one from the first page.")
        return self.scan

    def guest_test(self):
        s = self.need_scan()

        def run():
            H.log("Testing whether the guest network can reach the main network's devices ...")
            res = H.guest_isolation_test(s["data"])
            s["data"]["guest_test"] = res
            H.log("Isolated: guest devices can't reach the main network." if res.get("isolated") else
                  f"{len(res.get('reachable', []))} main-network device(s) reachable from the guest network."
                  + (f" ({res['warning']})" if res.get("warning") else ""))
            return res
        return self.start("guest", run)

    def measure(self, body):
        gw = None
        if self.scan:
            gw = self.scan["data"]["gateway"]
        else:
            try:
                gw = H.gateway_and_prefix(H.local_ip())[0]
            except OSError:
                pass
        name = str(body.get("room") or "").strip()[:40]
        if not name:
            raise ValueError("Type the room's name first.")
        pos = None
        if body.get("floor") is not None:
            pos = clean_pos(body)
        return H.measure_room(name, gw, pos)

    def finish(self, body):
        s = self.need_scan()
        data = s["data"]
        by_ip = {d["ip"]: d for d in data["devices"]}
        for ip, label in (body.get("labels") or {}).items():
            label = str(label or "").strip()[:60]
            if ip in by_ip and label:
                by_ip[ip]["user_label"] = label
        brand = str(body.get("router_brand") or "").strip()[:40]
        if brand:
            data["router_brand"] = brand
        house = clean_house(body.get("house"))
        if house:
            data["house"] = house
        data["rooms"] = [clean_room(r) for r in body.get("rooms") or []]
        placed = clean_placed(body.get("device_rooms"))
        if placed:
            data["device_rooms"] = placed
        layout, renames = clean_layout(body.get("layout")), clean_renames(body.get("renames"))
        if layout is not None or renames:
            tr_edit = H.load_tracker(s["out_dir"])
            H.apply_layout_edits(data, tr_edit, layout, renames)
            H.save_tracker(s["out_dir"], tr_edit)
        answers = {}
        for k, _ in H.QUESTIONS:
            v = (body.get("answers") or {}).get(k, "unset")
            if v in (True, False, None):
                answers[k] = v
        data["answers"] = answers

        def run():
            H.log("Writing the report ...")
            H.finish_scan(data, s["out_dir"], self.home)
            tr = H.load_tracker(s["out_dir"])
            self.scan = None
            return {"slug": s["slug"], "current": tr.get("current") or {}}
        return self.start("finish", run)

    def state(self):
        return {"version": H.VERSION, "home": self.home, "households": self.households(),
                "defaults": {"auditor": self.defaults.get("auditor") or "", "network": self.defaults.get("network") or "",
                             "offline": bool(self.defaults.get("offline"))},
                "job": self.job.view() if self.job else None, "scan_ready": bool(self.scan),
                "max_floors": H.MAX_FLOORS, "system": H.SYSTEM}


def download_name(household):
    """Content-Disposition value for the shareable report. The household name is reduced to plain ASCII
    letters, digits, spaces, dots, dashes and underscores, so quotes, CR/LF or other characters can't break out
    of the header; the original name is offered separately, UTF-8 encoded (RFC 5987)."""
    raw = str(household or "").strip()
    ascii_name = re.sub(r"[^A-Za-z0-9 ._-]", "", raw.encode("ascii", "ignore").decode("ascii")).strip(" .")[:60]
    base = "Homenet report - " + (ascii_name or "home")
    full = "Homenet report - " + (re.sub(r'[\\/:*?"<>|\x00-\x1f\x7f]', "", raw)[:60].strip(" .") or "home")
    return ('attachment; filename="' + base + '.html"; filename*=UTF-8' + "''" + urllib.parse.quote(full, safe="") + '.html')


def unknown_views(devices, gw, me):
    out = []
    for d in H.unidentified_devices(devices, gw, me)[:25]:
        c = H.classify(d)
        out.append({"ip": d["ip"], "key": H.place_key(d), "category": H.CATS[c["category"]][0], "icon": H.CATS[c["category"]][1],
                    "hint": ", ".join(str(x) for x in (c["vendor"], c["model"], d.get("hostname"), d.get("mac")) if x)
                    or "no clues", "label": d.get("user_label") or ""})
    return out


class Finder:
    """'Find this device': checks one device every 1.5 s while the household switches things off one at a time.
    It only knocks on the one device that was picked from the scan; it stops when the page stops asking."""
    EVERY, MISSES, IDLE, LONGEST = 1.5, 3, 20, 20 * 60

    def __init__(self, dev, label):
        self.ip, self.label = dev["ip"], label
        self.ports = list(dev.get("ports") or [])
        self.t0 = time.time()
        self.polled = self.t0
        self.checks, self.events = [], []
        self.state, self.since, self.misses = "checking", self.t0, 0
        self.stop_flag = threading.Event()
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while not self.stop_flag.is_set():
            start = time.time()
            if start - self.polled > self.IDLE or start - self.t0 > self.LONGEST:
                break
            ok = H.answers_now(self.ip, self.ports)
            now = time.time()
            self.checks = (self.checks + [ok])[-60:]
            self.misses = 0 if ok else self.misses + 1
            new = "online" if ok else "offline" if self.misses >= self.MISSES else self.state
            if new != self.state:
                if self.state != "checking":  # the first answer isn't news; every change after it is
                    self.events.append({"at": round(now - self.t0), "state": new})
                self.state, self.since = new, now
            self.stop_flag.wait(max(0.0, self.EVERY - (time.time() - start)))
        self.stop_flag.set()

    def view(self):
        self.polled = time.time()
        return {"ip": self.ip, "label": self.label, "state": self.state, "for": round(time.time() - self.since),
                "elapsed": round(time.time() - self.t0), "checks": self.checks, "events": self.events[-12:],
                "running": not self.stop_flag.is_set()}

    def stop(self):
        self.stop_flag.set()


class Opts:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def clean_house(h):
    if not isinstance(h, dict) or not h.get("floors"):
        return None
    return {"floors": max(1, min(H.MAX_FLOORS, int(h["floors"]))), "basement": bool(h.get("basement"))}


def clean_pos(r):
    f = str(r.get("floor"))
    if f != "B" and not (f.isdigit() and 1 <= int(f) <= H.MAX_FLOORS):
        raise ValueError("Unknown floor.")
    return {"floor": f, "row": max(0, min(2, int(r.get("row", 1)))), "col": max(0, min(2, int(r.get("col", 1))))}


def clean_room(r):
    out = {"room": str(r.get("room") or "Room").strip()[:40] or "Room", "word": str(r.get("word") or "")[:20]}
    for k in ("dbm", "ping_ms", "loss_pct"):
        v = r.get(k)
        out[k] = v if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    if r.get("floor") is not None:
        out.update(clean_pos(r))
    return out


def clean_renames(r):
    if r is None:
        return []
    if not isinstance(r, list):
        raise ValueError("Bad room renames.")
    out = []
    for x in r[:200]:
        if not isinstance(x, dict):
            raise ValueError("Bad room renames.")
        old, new = str(x.get("from") or "").strip()[:40], str(x.get("to") or "").strip()[:40]
        if not old or not new:
            raise ValueError("A room name can't be empty.")
        out.append({"from": old, "to": new})
    return out


def clean_layout(layout):
    """The edited home layout grid: one entry per room on it, or None if the window didn't send it."""
    if layout is None:
        return None
    if not isinstance(layout, list):
        raise ValueError("Bad home layout.")
    out, seen, cells = [], set(), set()
    for e in layout[:100]:
        if not isinstance(e, dict):
            raise ValueError("Bad home layout.")
        name = str(e.get("name") or "").strip()[:40]
        if not name:
            raise ValueError("A room name can't be empty.")
        if name.lower() in seen:
            raise ValueError(f"There is already a room called {name}.")
        seen.add(name.lower())
        pos = clean_pos(e)
        cell = (pos["floor"], pos["row"], pos["col"])
        if cell in cells:
            raise ValueError("Two rooms can't be on the same square.")
        cells.add(cell)
        out.append(dict(pos, name=name))
    return out


def clean_placed(p):
    if not isinstance(p, dict):
        return {}
    return {str(k)[:60]: str(v).strip()[:40] for k, v in p.items() if str(v or "").strip()}


# ===================================================================== HTTP
class Handler(http.server.BaseHTTPRequestHandler):
    app = None
    server_version = "Homenet"

    def log_message(self, fmt, *args):  # keep the terminal for the scan's own messages
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, default=str)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _host_ok(self):
        # refuse requests addressed to any other name (DNS rebinding) and from other sites' pages
        port = self.server.server_address[1]
        if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return False
        origin = self.headers.get("Origin")
        return origin in (None, f"http://127.0.0.1:{port}", f"http://localhost:{port}")

    def _authed(self, query):
        t = self.headers.get("X-Token") or (query.get("t") or [""])[0]
        return secrets.compare_digest(t, self.app.token)

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        q = urllib.parse.parse_qs(url.query)
        if not self._host_ok():
            return self._send(403, {"error": "forbidden"})
        if url.path in ("/favicon.ico", "/favicon.svg"):
            return self._send(200, base64.b64decode(FAVICON_SVG_B64), "image/svg+xml")
        if not self._authed(q):
            return self._send(403, "<!doctype html><meta charset=utf-8><title>Homenet</title>"
                                   "<p style='font:16px system-ui;margin:3em'>Open the link shown in the check-up's terminal "
                                   "window (it includes a private key).</p>", "text/html; charset=utf-8")
        try:
            if url.path == "/":
                return self._send(200, PAGE_HTML, "text/html; charset=utf-8",
                                  {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                   "script-src 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; "
                                   "frame-src 'self'; form-action 'none'; base-uri 'none'"})
            if url.path == "/api/state":
                return self._send(200, self.app.state())
            if url.path == "/api/job":
                job = self.app.job
                since = int((q.get("since") or ["0"])[0] or 0)
                return self._send(200, job.view(since) if job else {"state": "idle"})
            if url.path == "/api/find":
                return self._send(200, self.app.find_view())
            if url.path == "/api/review":
                return self._send(200, self.app.review())
            m = re.match(r"^/api/household/([\w.-]+)$", url.path)
            if m:
                return self._send(200, self.app.household(m.group(1)))
            m = re.match(r"^/files/([\w.-]+)/([\w.-]+)$", url.path)
            if m and SERVED.match(m.group(2)):
                path = os.path.join(self.app.folder(m.group(1)), m.group(2))
                if os.path.exists(path):
                    with open(path, "rb") as fh:
                        body = fh.read()
                    if m.group(2) == "share-report.html" and (q.get("download") or [""])[0] == "1":
                        return self._send(200, body, "text/html; charset=utf-8",
                                          {"Content-Disposition": download_name(
                                              H.load_tracker(os.path.dirname(path)).get("household"))})
                    if path.endswith(".ics"):
                        return self._send(200, body, "text/calendar; charset=utf-8",
                                          {"Content-Disposition": "attachment; filename=next-checkup.ics"})
                    return self._send(200, body, "text/html; charset=utf-8",
                                      {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:; "
                                       "script-src 'unsafe-inline'; frame-ancestors 'self'"})
            return self._send(404, {"error": "not found"})
        except ValueError as ex:
            return self._send(400, {"error": str(ex)})
        except Exception as ex:
            traceback.print_exc()
            return self._send(500, {"error": str(ex)})

    def do_POST(self):
        url = urllib.parse.urlsplit(self.path)
        if not self._host_ok() or not self.headers.get("X-Token") or not self._authed({}):
            return self._send(403, {"error": "forbidden"})
        if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
            return self._send(415, {"error": "send JSON"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._send(400, {"error": "bad Content-Length"})
        if n < 0:
            return self._send(400, {"error": "bad Content-Length"})
        if n > MAX_BODY:
            return self._send(413, {"error": "too large"})
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("send a JSON object")
            a = self.app
            if url.path == "/api/scan":
                return self._send(200, a.start_scan(body))
            if url.path == "/api/guest":
                return self._send(200, a.guest_test())
            if url.path == "/api/measure":
                return self._send(200, a.measure(body))
            if url.path == "/api/finish":
                return self._send(200, a.finish(body))
            if url.path == "/api/find/start":
                return self._send(200, a.find_start(body))
            if url.path == "/api/find/stop":
                return self._send(200, a.find_stop())
            if url.path == "/api/cancel":
                a.scan = None
                return self._send(200, {"ok": True})
            m = re.match(r"^/api/household/([\w.-]+)/(track|rooms|device)$", url.path)
            if m and m.group(2) == "device":
                return self._send(200, a.save_device(m.group(1), body))
            if m and m.group(2) == "track":
                return self._send(200, a.track(m.group(1), str(body.get("key")), str(body.get("action")), body.get("note")))
            if m:
                return self._send(200, a.save_rooms(m.group(1), body))
            if url.path == "/api/quit":
                self._send(200, {"ok": True})
                self.app.find_stop()  # stop watching a device when the window closes
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return None
            return self._send(404, {"error": "not found"})
        except ValueError as ex:
            return self._send(400, {"error": str(ex)})
        except Exception as ex:
            traceback.print_exc()
            return self._send(500, {"error": str(ex)})


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def serve(home, defaults=None, open_browser=True, port=0):
    """Run the window until it's closed (the page's Close button or Ctrl+C)."""
    if os.name != "nt":
        os.umask(0o077)
    app = App(home, defaults or {})
    Handler.app = app
    srv = Server(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{srv.server_address[1]}/?t={app.token}"
    print("\nHomenet is open in your web browser.\n"
          f"If it didn't open, copy this link into the browser:\n\n  {url}\n\n"
          "Keep this window open while you use it. Close it (or press Ctrl+C) when you're finished.\n", flush=True)
    if open_browser:
        threading.Timer(0.3, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        H.LOG_LISTENERS.remove(app._log)
        H._make_private(home)
    print("Closed.")
    return url


# ---- generated by packaging/build_gui.py from gui/page.html and Tailwind: don't edit by hand ----
PAGE_HTML = "".join([
    '<!doctype html>\n'
    '<html lang="en">\n'
    '<head>\n'
    '<meta charset="utf-8">\n'
    '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
    '<title>Homenet</title>\n'
    '<link rel="icon" type="image/svg+xml" href="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAxMDAgMTAwIj48cmVjdCB3aWR0aD0iMTAwIiBoZWlnaHQ9IjEwMCIgcng9IjIyIiBmaWxsPSIjMmY2ZmVkIi8+PHBhdGggZmlsbD0iI2ZmZiIgZD0iTTg0IDE2VjY0TDM2IDE2WiBNMTYgODRWMzZMNjQgODRaIi8+PGxpbmUgeDE9IjM1LjIiIHkxPSI2NC44IiB4Mj0iNjQuOCIgeTI9IjM1LjIiIHN0cm9rZT0iI2ZmZiIgc3Ryb2tlLXdpZHRoPSIyMCIvPjwvc3ZnPg==">\n'
    '<style>/*! tailwindcss v4.3.5 | MIT License | https://tailwindcss.com */\n'
    '@layer properties{@supports (((-webkit-hyphens:none)) and (not (margin-trim:block))) or ((-moz-orient:inline) and (not (color:rgb(from red r g b)))){*,:before,:after,::backdrop{--tw-space-y-reverse:0;--tw-divide-y-reverse:0;--tw-border-style:solid;--tw-leading:initial;--tw-font-weight:initial;--tw-tracking:initial;--tw-ordinal:initial;--tw-slashed-zero:initial;--tw-numeric-figure:initial;--tw-numeric-spacing:initial;--tw-numeric-fraction:initial;--tw-shadow:0 0 #0000;--tw-shadow-color:initial;--tw-shadow-alpha:100%;--tw-inset-shadow:0 0 #0000;--tw-inset-shadow-color:initial;--tw-inset-shadow-alpha:100%;--tw-ring-color:initial;--tw-ring-shadow:0 0 #0000;--tw-inset-ring-color:initial;--tw-inset-ring-shadow:0 0 #0000;--tw-ring-inset:initial;--tw-ring-offset-width:0px;--tw-ring-offset-color:#fff;--tw-ring-offset-shadow:0 0 #0000;--tw-backdrop-blur:initial;--tw-backdrop-brightness:initial;--tw-backdrop-contrast:initial;--tw-backdrop-grayscale:initial;--tw-backdrop-hue-rotate:initial;--tw-backdrop-invert:initial;--tw-backdrop-opacity:initial;--tw-backdrop-saturate:initial;--tw-backdrop-sepia:initial;--tw-outline-style:solid}}}@layer theme{:root,:host{--font-sans:-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", "Noto Sans", Arial, sans-serif, "Apple Color Emoji", "Segoe UI Emoji", "Segoe UI Symbol", "Noto Color Emoji";--font-mono:ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;--color-red-50:oklch(97.1% .013 17.38);--color-red-200:oklch(88.5% .062 18.334);--color-red-900:oklch(39.6% .141 25.723);--color-orange-50:oklch(98% .016 73.684);--color-orange-200:oklch(90.1% .076 70.697);--color-amber-50:oklch(98.7% .022 95.277);--color-amber-200:oklch(92.4% .12 95.746);--color-amber-800:oklch(47.3% .137 46.201);--color-amber-900:oklch(41.4% .112 45.904);--color-lime-50:oklch(98.6% .031 120.757);--color-lime-200:oklch(93.8% .127 124.321);--color-lime-800:oklch(45.3% .124 130.933);--color-emerald-50:oklch(97.9% .021 166.113);--color-emerald-200:oklch(90.5% .093 164.15);--color-emerald-600:oklch(59.6% .145 163.225);--color-emerald-800:oklch(43.2% .095 166.913);--color-emerald-900:oklch(37.8% .077 168.94);--color-blue-50:oklch(97% .014 254.604);--color-blue-200:oklch(88.2% .059 254.128);--color-slate-50:oklch(98.4% .003 247.858);--color-slate-100:oklch(96.8% .007 247.896);--color-slate-200:oklch(92.9% .013 255.508);--color-slate-300:oklch(86.9% .022 252.894);--color-slate-400:oklch(70.4% .04 256.788);--color-slate-500:oklch(55.4% .046 257.417);--color-slate-600:oklch(44.6% .043 257.281);--color-slate-700:oklch(37.2% .044 257.287);--color-slate-800:oklch(27.9% .041 260.031);--color-slate-900:oklch(20.8% .042 265.755);--color-white:#fff;--spacing:.25rem;--container-xs:20rem;--container-sm:24rem;--container-lg:32rem;--container-xl:36rem;--container-2xl:42rem;--container-5xl:64rem;--text-xs:.75rem;--text-xs--line-height:calc(1 / .75);--text-sm:.875rem;--text-sm--line-height:calc(1.25 / .875);--text-base:1rem;--text-base--line-height:calc(1.5 / 1);--text-lg:1.125rem;--text-lg--line-height:calc(1.75 / 1.125);--text-xl:1.25rem;--text-xl--line-height:calc(1.75 / 1.25);--text-2xl:1.5rem;--text-2xl--line-height:calc(2 / 1.5);--text-3xl:1.875rem;--text-3xl--line-height:calc(2.25 / 1.875);--text-4xl:2.25rem;--text-4xl--line-height:calc(2.5 / 2.25);--font-weight-normal:400;--font-weight-medium:500;--font-weight-semibold:600;--font-weight-bold:700;--tracking-tight:-.025em;--tracking-wide:.025em;--leading-tight:1.25;--leading-snug:1.375;--leading-relaxed:1.625;--radius-sm:.25rem;--radius-md:.375rem;--radius-lg:.5rem;--radius-xl:.75rem;--radius-2xl:1rem;--animate-spin:spin 1s linear infinite;--default-font-family:var(--font-sans);--default-mono-font-family:var(--font-mono);--color-brand-50:#eef4fc;--color-brand-100:#d9e6f8;--color-brand-600:#2a64b8;--color-brand-700:#22528f;--color-critical:#c0262d;--color-high:#c2410c;--color-medium:#a16207;--color-low:#3a7bd5;--color-grade-a:#1f8a4c;--color-grade-b:#4c9a2a;--color-grade-c:#c9a400;--color-grade-d:#e07b00;--color-grade-f:#c0262d}}@layer base{*,:after,:before,::backdrop{box-sizing:border-box;border:0 solid;margin:0;padding:0}::file-selector-button{box-sizing:border-box;border:0 solid;margin:0;padding:0}html,:host{-webkit-text-size-adjust:100%;tab-size:4;line-height:1.5;font-family:var(--default-font-family,-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", "Noto Sans", Arial, sans-serif, "Apple Color Emoji", "Segoe UI Emoji", "Segoe UI Symbol", "Noto Color Emoji");font-feature-settings:var(--default-font-feature-settings,normal);font-variation-settings:var(--default-font-variation-settings,normal);-webkit-tap-highlight-color:transparent}hr{height:0;color:inherit;border-top-width:1px}abbr:where([title]){-webkit-text-decoration:underline dotted;text-decoration:underline dotted}h1,h2,h3,h4,h5,h6{font-size:inherit;font-weight:inherit}a{color:inherit;-webkit-text-decoration:inherit;-webkit-text-decoration:inherit;-webkit-text-decoration:inherit;text-decoration:inherit}b,strong{font-weight:bolder}code,kbd,samp,pre{font-family:var(--default-mono-font-family,ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace);font-feature-settings:var(--default-mono-font-feature-settings,normal);font-variation-settings:var(--default-mono-font-variation-settings,normal);font-size:1em}small{font-size:80%}sub,sup{vertical-align:baseline;font-size:75%;line-height:0;position:relative}sub{bottom:-.25em}sup{top:-.5em}table{text-indent:0;border-color:inherit;border-collapse:collapse}:-moz-focusring:where(:not(iframe)){outline:auto}progress{vertical-align:baseline}summary{display:list-item}ol,ul,menu{list-style:none}img,svg,video,canvas,audio,iframe,embed,object{vertical-align:middle;display:block}img,video{max-width:100%;height:auto}button,input,select,optgroup,textarea{font:inherit;font-feature-settings:inherit;font-variation-settings:inherit;letter-spacing:inherit;color:inherit;opacity:1;background-color:#0000;border-radius:0}::file-selector-button{font:inherit;font-feature-settings:inherit;font-variation-settings:inherit;letter-spacing:inherit;color:inherit;opacity:1;background-color:#0000;border-radius:0}:where(select:is([multiple],[size])) optgroup{font-weight:bolder}:where(select:is([multiple],[size])) optgroup option{padding-inline-start:20px}::file-selector-button{margin-inline-end:4px}::placeholder{opacity:1}@supports (not ((-webkit-appearance:-apple-pay-button))) or (contain-intrinsic-size:1px){::placeholder{color:currentColor}@supports (color:color-mix(in lab, red, red)){::placeholder{color:color-mix(in oklab, currentcolor 50%, transparent)}}}textarea{resize:vertical}::-webkit-search-decoration{-webkit-appearance:none}::-webkit-date-and-time-value{min-height:1lh;text-align:inherit}::-webkit-datetime-edit{display:inline-flex}::-webkit-datetime-edit-fields-wrapper{padding:0}::-webkit-datetime-edit{padding-block:0}::-webkit-datetime-edit-year-field{padding-block:0}::-webkit-datetime-edit-month-field{padding-block:0}::-webkit-datetime-edit-day-field{padding-block:0}::-webkit-datetime-edit-hour-field{padding-block:0}::-webkit-datetime-edit-minute-field{padding-block:0}::-webkit-datetime-edit-second-field{padding-block:0}::-webkit-datetime-edit-millisecond-field{padding-block:0}::-webkit-datetime-edit-meridiem-field{padding-block:0}::-webkit-calendar-picker-indicator{line-height:1}:-moz-ui-invalid{box-shadow:none}button,input:where([type=button],[type=reset],[type=submit]){appearance:button}::file-selector-button{appearance:button}::-webkit-inner-spin-button{height:auto}::-webkit-outer-spin-button{height:auto}[hidden]:where(:not([hidden=until-found])){display:none!important}button:not(:disabled),[role=button],summary{cursor:pointer}}@layer components;@layer utilities{.pointer-events-auto{pointer-events:auto}.pointer-events-none{pointer-events:none}.absolute{position:absolute}.fixed{position:fixed}.relative{position:relative}.sticky{position:sticky}.inset-0{inset:0}.inset-x-0{inset-inline:0}.top-0{top:0}.-right-6{right:calc(var(--spacing) * -6)}.right-0{right:0}.-bottom-8{bottom:calc(var(--spacing) * -8)}.bottom-6{bottom:calc(var(--spacing) * 6)}.z-20{z-index:20}.z-40{z-index:40}.z-50{z-index:50}.mx-auto{margin-inline:auto}.mt-0\\.5{margin-top:calc(var(--spacing) * .5)}.mt-1{margin-top:var(--spacing)}.mt-1\\.5{margin-top:calc(var(--spacing) * 1.5)}.mt-2{margin-top:calc(var(--spacing) * 2)}.mt-3{margin-top:calc(var(--spacing) * 3)}.mt-4{margin-top:calc(var(--spacing) * 4)}.mt-5{margin-top:calc(var(--spacing) * 5)}.mt-6{margin-top:calc(var(--spacing) * 6)}.mt-8{margin-top:calc(var(--spacing) * 8)}.mt-10{margin-top:calc(var(--spacing) * 10)}.mt-auto{margin-top:auto}.mb-1\\.5{margin-bottom:calc(var(--spacing) * 1.5)}.mb-6{margin-bottom:calc(var(--spacing) * 6)}.line-clamp-3{-webkit-line-clamp:3;-webkit-box-orient:vertical;display:-webkit-box;overflow:hidden}.block{display:block}.flex{display:flex}.grid{display:grid}.hidden{display:none}.inline-flex{display:inline-flex}.size-2{width:calc(var(--spacing) * 2);height:calc(var(--spacing) * 2)}.size-2\\.5{width:calc(var(--spacing) * 2.5);height:calc(var(--spacing) * 2.5)}.size-4{width:calc(var(--spacing) * 4);height:calc(var(--spacing) * 4)}.size-5{width:calc(var(--spacing) * 5);height:calc(var(--spacing) * 5)}.size-6{width:calc(var(--spacing) * 6);height:calc(var(--spacing) * 6)}.size-9{width:calc(var(--spacing) * 9);height:calc(var(--spacing) * 9)}.size-12{width:calc(var(--spacing) * 12);height:calc(var(--spacing) * 12)}.size-20{width:calc(var(--spacing) * 20);height:calc(var(--spacing) * 20)}.h-6{height:calc(var(--spacing) * 6)}.h-12{height:calc(var(--spacing) * 12)}.h-56{height:calc(var(--spacing) * 56)}.h-\\[80vh\\]{height:80vh}.h-full{height:100%}.max-h-60{max-height:calc(var(--spacing) * 60)}.max-h-72{max-height:calc(var(--spacing) * 72)}.max-h-\\[92vh\\]{max-height:92vh}.min-h-screen{min-height:100vh}.w-1\\.5{width:calc(var(--spacing) * 1.5)}.w-36{width:calc(var(--spacing) * 36)}.w-full{width:100%}.max-w-2xl{max-width:var(--container-2xl)}.max-w-5xl{max-width:var(--container-5xl)}.max-w-lg{max-width:var(--container-lg)}.max-w-sm{max-width:var(--container-sm)}.max-w-xl{max-width:var(--container-xl)}.max-w-xs{max-width:var(--container-xs)}.min-w-0{min-width:0}.flex-1{flex:1}.flex-none{flex:none}.animate-spin{animation:var(--animate-spin)}.cursor-grab{cursor:grab}.list-decimal{list-style-type:decimal}.list-disc{list-style-type:disc}.grid-cols-3{grid-template-columns:repeat(3,minmax(0,1fr))}.flex-col{flex-direction:column}.flex-wrap{flex-wrap:wrap}.place-items-center{place-items:center}.items-baseline{align-items:baseline}.items-center{align-items:center}.items-end{align-items:flex-end}.items-start{align-items:flex-start}.justify-between{justify-content:space-between}.justify-center{justify-content:center}.justify-end{justify-content:flex-end}.gap-0\\.5{gap:calc(var(--spacing) * .5)}.gap-1{gap:var(--spacing)}.gap-2{gap:calc(var(--spacing) * 2)}.gap-3{gap:calc(var(--spacing) * 3)}.gap-4{gap:calc(var(--spacing) * 4)}.gap-5{gap:calc(var(--spacing) * 5)}.gap-6{gap:calc(var(--spacing) * 6)}:where(.space-y-0\\.5>:not(:last-child)){--tw-space-y-reverse:0;margin-block-start:calc(calc(var(--spacing) * .5) * var(--tw-space-y-reverse));margin-block-end:calc(calc(var(--spacing) * .5) * calc(1 - var(--tw-space-y-reverse)))}:where(.space-y-1>:not(:last-child)){--tw-space-y-reverse:0;margin-block-start:calc(var(--spacing) * var(--tw-space-y-reverse));margin-block-end:calc(var(--spacing) * calc(1 - var(--tw-space-y-reverse)))}:where(.space-y-1\\.5>:not(:last-child)){--tw-space-y-reverse:0;margin-block-start:calc(calc(var(--spacing) * 1.5) * var(--tw-space-y-reverse));margin-block-end:calc(calc(var(--spacing) * 1.5) * calc(1 - var(--tw-space-y-reverse)))}:where(.space-y-2>:not(:last-child)){--tw-space-y-reverse:0;margin-block-start:calc(calc(var(--spacing) * 2) * var(--tw-space-y-reverse));margin-block-end:calc(calc(var(--spacing) * 2) * calc(1 - var(--tw-space-y-reverse)))}:where(.space-y-3>:not(:last-child)){--tw-space-y-reverse:0;margin-block-start:calc(calc(var(--spacing) * 3) * var(--tw-space-y-reverse));margin-block-end:calc(calc(var(--spacing) * 3) * calc(1 - var(--tw-space-y-reverse)))}:where(.space-y-4>:not(:last-child)){--tw-space-y-reverse:0;margin-block-start:calc(calc(var(--spacing) * 4) * var(--tw-space-y-reverse));margin-block-end:calc(calc(var(--spacing) * 4) * calc(1 - var(--tw-space-y-reverse)))}:where(.space-y-6>:not(:last-child)){--tw-space-y-reverse:0;margin-block-start:calc(calc(var(--spacing) * 6) * var(--tw-space-y-reverse));margin-block-end:calc(calc(var(--spacing) * 6) * calc(1 - var(--tw-space-y-reverse)))}.gap-x-3{column-gap:calc(var(--spacing) * 3)}.gap-x-4{column-gap:calc(var(--spacing) * 4)}.gap-y-1{row-gap:var(--spacing)}.gap-y-2{row-gap:calc(var(--spacing) * 2)}:where(.divide-y>:not(:last-child)){--tw-divide-y-reverse:0;border-bottom-style:var(--tw-border-style);border-top-style:var(--tw-border-style);border-top-width:calc(1px * var(--tw-divide-y-reverse));border-bottom-width:calc(1px * calc(1 - var(--tw-divide-y-reverse)))}:where(.divide-slate-100>:not(:last-child)){border-color:var(--color-slate-100)}.truncate{text-overflow:ellipsis;white-space:nowrap;overflow:hidden}.overflow-auto{overflow:auto}.overflow-hidden{overflow:hidden}.overflow-y-auto{overflow-y:auto}.rounded{border-radius:.25rem}.rounded-2xl{border-radius:var(--radius-2xl)}.rounded-full{border-radius:2147483647px}.rounded-lg{border-radius:var(--radius-lg)}.rounded-md{border-radius:var(--radius-md)}.rounded-sm{border-radius:var(--radius-sm)}.rounded-xl{border-radius:var(--radius-xl)}.rounded-tr-md{border-top-right-radius:var(--radius-md)}.rounded-bl-md{border-bottom-left-radius:var(--radius-md)}.border{border-style:var(--tw-border-style);border-width:1px}.border-0{border-style:var(--tw-border-style);border-width:0}.border-b{border-bottom-style:var(--tw-border-style);border-bottom-width:1px}.border-l-4{border-left-style:var(--tw-border-style);border-left-width:4px}.border-dashed{--tw-border-style:dashed;border-style:dashed}.border-brand-600{border-color:var(--color-brand-600)}.border-critical{border-color:var(--color-critical)}.border-high{border-color:var(--color-high)}.border-low{border-color:var(--color-low)}.border-medium{border-color:var(--color-medium)}.border-slate-200{border-color:var(--color-slate-200)}.border-slate-300{border-color:var(--color-slate-300)}.bg-amber-50{background-color:var(--color-amber-50)}.bg-blue-50{background-color:var(--color-blue-50)}.bg-brand-50{background-color:var(--color-brand-50)}.bg-brand-100{background-color:var(--color-brand-100)}.bg-brand-600{background-color:var(--color-brand-600)}.bg-critical{background-color:var(--color-critical)}.bg-emerald-50{background-color:var(--color-emerald-50)}.bg-emerald-600{background-color:var(--color-emerald-600)}.bg-grade-a{background-color:var(--color-grade-a)}.bg-grade-b{background-color:var(--color-grade-b)}.bg-grade-c{background-color:var(--color-grade-c)}.bg-grade-d{background-color:var(--color-grade-d)}.bg-grade-f{background-color:var(--color-grade-f)}.bg-high{background-color:var(--color-high)}.bg-lime-50{background-color:var(--color-lime-50)}.bg-low{background-color:var(--color-low)}.bg-medium{background-color:var(--color-medium)}.bg-orange-50{background-color:var(--color-orange-50)}.bg-red-50{background-color:var(--color-red-50)}.bg-slate-50{background-color:var(--color-slate-50)}.bg-slate-100{background-color:var(--color-slate-100)}.bg-slate-200{background-color:var(--color-slate-200)}.bg-slate-900{background-color:var(--color-slate-900)}.bg-slate-900\\/40{background-color:#0f172b66}@supports (color:color-mix(in lab, red, red)){.bg-slate-900\\/40{background-color:color-mix(in oklab, var(--color-slate-900) 40%, transparent)}}.bg-transparent{background-color:#0000}.bg-white{background-color:var(--color-white)}.bg-white\\/90{background-color:#ffffffe6}@supports (color:color-mix(in lab, red, red)){.bg-white\\/90{background-color:color-mix(in oklab, var(--color-white) 90%, transparent)}}.p-1{padding:var(--spacing)}.p-3{padding:calc(var(--spacing) * 3)}.p-4{padding:calc(var(--spacing) * 4)}.p-5{padding:calc(var(--spacing) * 5)}.p-6{padding:calc(var(--spacing) * 6)}.px-1{padding-inline:var(--spacing)}.px-2{padding-inline:calc(var(--spacing) * 2)}.px-2\\.5{padding-inline:calc(var(--spacing) * 2.5)}.px-3{padding-inline:calc(var(--spacing) * 3)}.px-4{padding-inline:calc(var(--spacing) * 4)}.px-5{padding-inline:calc(var(--spacing) * 5)}.py-0\\.5{padding-block:calc(var(--spacing) * .5)}.py-1{padding-block:var(--spacing)}.py-1\\.5{padding-block:calc(var(--spacing) * 1.5)}.py-2{padding-block:calc(var(--spacing) * 2)}.py-2\\.5{padding-block:calc(var(--spacing) * 2.5)}.py-3{padding-block:calc(var(--spacing) * 3)}.py-4{padding-block:calc(var(--spacing) * 4)}.py-8{padding-block:calc(var(--spacing) * 8)}.pt-2{padding-top:calc(var(--spacing) * 2)}.pl-5{padding-left:calc(var(--spacing) * 5)}.text-center{text-align:center}.text-left{text-align:left}.text-right{text-align:right}.font-mono{font-family:var(--font-mono)}.text-2xl{font-size:var(--text-2xl);line-height:var(--tw-leading,var(--text-2xl--line-height))}.text-4xl{font-size:var(--text-4xl);line-height:var(--tw-leading,var(--text-4xl--line-height))}.text-base{font-size:var(--text-base);line-height:var(--tw-leading,var(--text-base--line-height))}.text-lg{font-size:var(--text-lg);line-height:var(--tw-leading,var(--text-lg--line-height))}.text-sm{font-size:var(--text-sm);line-height:var(--tw-leading,var(--text-sm--line-height))}.text-xl{font-size:var(--text-xl);line-height:var(--tw-leading,var(--text-xl--line-height))}.text-xs{font-size:var(--text-xs);line-height:var(--tw-leading,var(--text-xs--line-height))}.text-\\[10px\\]{font-size:10px}.text-\\[11px\\]{font-size:11px}.leading-none{--tw-leading:1;line-height:1}.leading-relaxed{--tw-leading:var(--leading-relaxed);line-height:var(--leading-relaxed)}.leading-snug{--tw-leading:var(--leading-snug);line-height:var(--leading-snug)}.leading-tight{--tw-leading:var(--leading-tight);line-height:var(--leading-tight)}.font-bold{--tw-font-weight:var(--font-weight-bold);font-weight:var(--font-weight-bold)}.font-medium{--tw-font-weight:var(--font-weight-medium);font-weight:var(--font-weight-medium)}.font-normal{--tw-font-weight:var(--font-weight-normal);font-weight:var(--font-weight-normal)}.font-semibold{--tw-font-weight:var(--font-weight-semibold);font-weight:var(--font-weight-semibold)}.tracking-tight{--tw-tracking:var(--tracking-tight);letter-spacing:var(--tracking-tight)}.tracking-wide{--tw-tracking:var(--tracking-wide);letter-spacing:var(--tracking-wide)}.whitespace-nowrap{white-space:nowrap}.whitespace-pre-wrap{white-space:pre-wrap}.text-amber-800{color:var(--color-amber-800)}.text-amber-900{color:var(--color-amber-900)}.text-brand-100{color:var(--color-brand-100)}.text-brand-600{color:var(--color-brand-600)}.text-brand-700{color:var(--color-brand-700)}.text-critical{color:var(--color-critical)}.text-emerald-800{color:var(--color-emerald-800)}.text-emerald-900{color:var(--color-emerald-900)}.text-high{color:var(--color-high)}.text-lime-800{color:var(--color-lime-800)}.text-medium{color:var(--color-medium)}.text-red-900{color:var(--color-red-900)}.text-slate-100{color:var(--color-slate-100)}.text-slate-400{color:var(--color-slate-400)}.text-slate-500{color:var(--color-slate-500)}.text-slate-600{color:var(--color-slate-600)}.text-slate-700{color:var(--color-slate-700)}.text-slate-800{color:var(--color-slate-800)}.text-slate-900{color:var(--color-slate-900)}.text-white{color:var(--color-white)}.uppercase{text-transform:uppercase}.tabular-nums{--tw-numeric-spacing:tabular-nums;font-variant-numeric:var(--tw-ordinal, ) var(--tw-slashed-zero, ) var(--tw-numeric-figure, ) var(--tw-numeric-spacing, ) var(--tw-numeric-fraction, )}.underline{text-decoration-line:underline}.antialiased{-webkit-font-smoothing:antialiased;-moz-osx-font-smoothing:grayscale}.accent-brand-600{accent-color:var(--color-brand-600)}.opacity-50{opacity:.5}.shadow-lg{--tw-shadow:0 10px 15px -3px var(--tw-shadow-color,#0000001a), 0 4px 6px -4px var(--tw-shadow-color,#0000001a);box-shadow:var(--tw-inset-shadow), var(--tw-inset-ring-shadow), var(--tw-ring-offset-shadow), var(--tw-ring-shadow), var(--tw-shadow)}.shadow-sm{--tw-shadow:0 1px 3px 0 var(--tw-shadow-color,#0000001a), 0 1px 2px -1px var(--tw-shadow-color,#0000001a);box-shadow:var(--tw-inset-shadow), var(--tw-inset-ring-shadow), var(--tw-ring-offset-shadow), var(--tw-ring-shadow), var(--tw-shadow)}.shadow-xl{--tw-shadow:0 20px 25px -5px var(--tw-shadow-color,#0000001a), 0 8px 10px -6px var(--tw-shadow-color,#0000001a);box-shadow:var(--tw-inset-shadow), var(--tw-inset-ring-shadow), var(--tw-ring-offset-shadow), var(--tw-ring-shadow), var(--tw-shadow)}.ring-1{--tw-ring-shadow:var(--tw-ring-inset, ) 0 0 0 calc(1px + var(--tw-ring-offset-width)) var(--tw-ring-color,currentcolor);box-shadow:var(--tw-inset-shadow), var(--tw-inset-ring-shadow), var(--tw-ring-offset-shadow), var(--tw-ring-shadow), var(--tw-shadow)}.ring-2{--tw-ring-shadow:var(--tw-ring-inset, ) 0 0 0 calc(2px + var(--tw-ring-offset-width)) var(--tw-ring-color,currentcolor);box-shadow:var(--tw-inset-shadow), var(--tw-inset-ring-shadow), var(--tw-ring-offset-shadow), var(--tw-ring-shadow), var(--tw-shadow)}.ring-amber-200{--tw-ring-color:var(--color-amber-200)}.ring-blue-200{--tw-ring-color:var(--color-blue-200)}.ring-brand-100{--tw-ring-color:var(--color-brand-100)}.ring-brand-600{--tw-ring-color:var(--color-brand-600)}.ring-emerald-200{--tw-ring-color:var(--color-emerald-200)}.ring-lime-200{--tw-ring-color:var(--color-lime-200)}.ring-orange-200{--tw-ring-color:var(--color-orange-200)}.ring-red-200{--tw-ring-color:var(--color-red-200)}.ring-slate-200{--tw-ring-color:var(--color-slate-200)}.ring-slate-300{--tw-ring-color:var(--color-slate-300)}.backdrop-blur{--tw-backdrop-blur:blur(8px);-webkit-backdrop-filter:var(--tw-backdrop-blur, ) var(--tw-backdrop-brightness, ) var(--tw-backdrop-contrast, ) var(--tw-backdrop-grayscale, ) var(--tw-backdrop-hue-rotate, ) var(--tw-backdrop-invert, ) var(--tw-backdrop-opacity, ) var(--tw-backdrop-saturate, ) var(--tw-backdrop-sepia, );backdrop-filter:var(--tw-backdrop-blur, ) var(--tw-backdrop-brightness, ) var(--tw-backdrop-contrast, ) var(--tw-backdrop-grayscale, ) var(--tw-backdrop-hue-rotate, ) var(--tw-backdrop-invert, ) var(--tw-backdrop-opacity, ) var(--tw-backdrop-saturate, ) var(--tw-backdrop-sepia, )}.outline-none{--tw-outline-style:none;outline-style:none}.select-none{-webkit-user-select:none;user-select:none}.ring-inset{--tw-ring-inset:inset}.placeholder\\:text-slate-400::placeholder{color:var(--color-slate-400)}.first\\:rounded-l-lg:first-child{border-top-left-radius:var(--radius-lg);border-bottom-left-radius:var(--radius-lg)}.first\\:rounded-l-md:first-child{border-top-left-radius:var(--radius-md);border-bottom-left-radius:var(--radius-md)}.last\\:rounded-r-lg:last-child{border-top-right-radius:var(--radius-lg);border-bottom-right-radius:var(--radius-lg)}.last\\:rounded-r-md:last-child{border-top-right-radius:var(--radius-md);border-bottom-right-radius:var(--radius-md)}.open\\:pb-4:is([open],:popover-open,:open){padding-bottom:calc(var(--spacing) * 4)}@media (hover:hover){.hover\\:bg-brand-100:hover{background-color:var(--color-brand-100)}.hover\\:bg-brand-600:hover{background-color:var(--color-brand-600)}.hover\\:bg-brand-700:hover{background-color:var(--color-brand-700)}.hover\\:bg-slate-50:hover{background-color:var(--color-slate-50)}.hover\\:bg-slate-100:hover{background-color:var(--color-slate-100)}.hover\\:bg-slate-200:hover{background-color:var(--color-slate-200)}.hover\\:text-critical:hover{color:var(--color-critical)}.hover\\:text-slate-700:hover{color:var(--color-slate-700)}.hover\\:text-white:hover{color:var(--color-white)}.hover\\:underline:hover{text-decoration-line:underline}}.focus\\:ring-2:focus{--tw-ring-shadow:var(--tw-ring-inset, ) 0 0 0 calc(2px + var(--tw-ring-offset-width)) var(--tw-ring-color,currentcolor);box-shadow:var(--tw-inset-shadow), var(--tw-inset-ring-shadow), var(--tw-ring-offset-shadow), var(--tw-ring-shadow), var(--tw-shadow)}.focus\\:ring-brand-600:focus{--tw-ring-color:var(--color-brand-600)}.focus\\:outline-none:focus{--tw-outline-style:none;outline-style:none}.focus-visible\\:outline-2:focus-visible{outline-style:var(--tw-outline-style);outline-width:2px}.focus-visible\\:outline-offset-2:focus-visible{outline-offset:2px}.focus-visible\\:outline-offset-4:focus-visible{outline-offset:4px}.focus-visible\\:outline-brand-600:focus-visible{outline-color:var(--color-brand-600)}.active\\:cursor-grabbing:active{cursor:grabbing}.disabled\\:cursor-not-allowed:disabled{cursor:not-allowed}.disabled\\:opacity-50:disabled{opacity:.5}@media (min-width:40rem){.sm\\:col-span-2{grid-column:span 2/span 2}.sm\\:block{display:block}.sm\\:inline{display:inline}.sm\\:w-auto{width:auto}.sm\\:flex-none{flex:none}.sm\\:grid-cols-2{grid-template-columns:repeat(2,minmax(0,1fr))}.sm\\:grid-cols-\\[1fr_14rem\\]{grid-template-columns:1fr 14rem}.sm\\:grid-cols-\\[1fr_16rem_auto\\]{grid-template-columns:1fr 16rem auto}.sm\\:items-center{align-items:center}.sm\\:p-6{padding:calc(var(--spacing) * 6)}.sm\\:p-8{padding:calc(var(--spacing) * 8)}.sm\\:px-4{padding-inline:calc(var(--spacing) * 4)}.sm\\:px-6{padding-inline:calc(var(--spacing) * 6)}.sm\\:text-3xl{font-size:var(--text-3xl);line-height:var(--tw-leading,var(--text-3xl--line-height))}}@media (min-width:48rem){.md\\:sticky{position:sticky}.md\\:top-20{top:calc(var(--spacing) * 20)}.md\\:block{display:block}.md\\:grid-cols-2{grid-template-columns:repeat(2,minmax(0,1fr))}.md\\:grid-cols-\\[14rem_1fr\\]{grid-template-columns:14rem 1fr}}@media (min-width:64rem){.lg\\:col-span-2{grid-column:span 2/span 2}.lg\\:grid-cols-3{grid-template-columns:repeat(3,minmax(0,1fr))}.lg\\:grid-cols-\\[1fr_15rem\\]{grid-template-columns:1fr 15rem}}}@property --tw-space-y-reverse{syntax:"*";inherits:false;initial-value:0}@property --tw-divide-y-reverse{syntax:"*";inherits:false;initial-value:0}@property --tw-border-style{syntax:"*";inherits:false;initial-value:solid}@property --tw-leading{syntax:"*";inherits:false}@property --tw-font-weight{syntax:"*";inherits:false}@property --tw-tracking{syntax:"*";inherits:false}@property --tw-ordinal{syntax:"*";inherits:false}@property --tw-slashed-zero{syntax:"*";inherits:false}@property --tw-numeric-figure{syntax:"*";inherits:false}@property --tw-numeric-spacing{syntax:"*";inherits:false}@property --tw-numeric-fraction{syntax:"*";inherits:false}@property --tw-shadow{syntax:"*";inherits:false;initial-value:0 0 #0000}@property --tw-shadow-color{syntax:"*";inherits:false}@property --tw-shadow-alpha{syntax:"<percentage>";inherits:false;initial-value:100%}@property --tw-inset-shadow{syntax:"*";inherits:false;initial-value:0 0 #0000}@property --tw-inset-shadow-color{syntax:"*";inherits:false}@property --tw-inset-shadow-alpha{syntax:"<percentage>";inherits:false;initial-value:100%}@property --tw-ring-color{syntax:"*";inherits:false}@property --tw-ring-shadow{syntax:"*";inherits:false;initial-value:0 0 #0000}@property --tw-inset-ring-color{syntax:"*";inherits:false}@property --tw-inset-ring-shadow{syntax:"*";inherits:false;initial-value:0 0 #0000}@property --tw-ring-inset{syntax:"*";inherits:false}@property --tw-ring-offset-width{syntax:"<length>";inherits:false;initial-value:0}@property --tw-ring-offset-color{syntax:"*";inherits:false;initial-value:#fff}@property --tw-ring-offset-shadow{syntax:"*";inherits:false;initial-value:0 0 #0000}@property --tw-backdrop-blur{syntax:"*";inherits:false}@property --tw-backdrop-brightness{syntax:"*";inherits:false}@property --tw-backdrop-contrast{syntax:"*";inherits:false}@property --tw-backdrop-grayscale{syntax:"*";inherits:false}@property --tw-backdrop-hue-rotate{syntax:"*";inherits:false}@property --tw-backdrop-invert{syntax:"*";inherits:false}@property --tw-backdrop-opacity{syntax:"*";inherits:false}@property --tw-backdrop-saturate{syntax:"*";inherits:false}@property --tw-backdrop-sepia{syntax:"*";inherits:false}@property --tw-outline-style{syntax:"*";inherits:false;initial-value:solid}@keyframes spin{to{transform:rotate(360deg)}}</style>\n'
    '</head>\n'
    '<body class="min-h-screen bg-slate-50 text-slate-900 antialiased">\n'
    '<header class="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">\n'
    '  <div class="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3 sm:px-6">\n'
    '    <button type="button" data-act="home" class="flex items-center gap-3 rounded-lg text-left focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-brand-600">\n'
    '      <img src="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAHw0lEQVR42uWbbYhcVxnH/89zz713Zl8y241i+0FpoYqGmuxSUkwUksYmwQYEu8w2ak1bk6KozQsV/CLurhWRYkl2U8SXRtLYYrqjIJRS8tpIUyotks2GVoitLYhUxV12sjs7M/fecx4/3Lnr7Lg7uzt7Z2d2e+B+GWZnz/93zvN6zyHMNfqEMQABSAChTY8VtsH4eyD6cxC5XcR0EJFCEw0RCYh4AqC3wdZlsP3i1ScTf4w0oA+EATKVf0eVH6TTYmUypAFg05HsAwAfJJjNrJIQ45ceA0DQXINAzCC2QWzDBHkI+A3ADF09mnq2UtucANLDYmV6SXcd/PvHYaV+zk7bDtFFGD8HATQJCAQCiNCUQwQCEYIQYLHdBrIcGG/qInT2myNDH/1rpPH/AER07vj2P3eqRPtpZqczKGYDAhhEjNU4RIwARrkpZXRxXHtT91976ubz5TuBSktvIdOrN37n/R3stL8EiGOCYtBsdr4c/8DKVQB7xrvxhdGnbrkYaabI4X36cPY2i/jPIOowQVETkYU1NEREs3ItiExomb7z2rGPvIs+EPch9GdsgpNsJztKK7+mxAMAEVkmKAZsJzvIqJPo66f0W5nQmW08NHG/nUid9vNja2bbVzMHO7le+YXxvaOD65+ndFqs67eMvc5OW7fxcwZArKvPDYgXEsaD+YZmu5WNN3XlE++vv4u6Hh3fBmVdEuNLnOGNKJxErigrDoEJcG2qug+IbUJQ3K6E5D5WSRjPNxTT6jMBeU/w4I4k7r3TQa4gsFbAq4gBiIHr/9D48e9ycG2acycIYFglLaO9+5RAtsL4KCU5caUjcBTh968VsO0OG1s+aa/oDmhxCcaEMX4uSyABwfgQ0FYG4TYxPuKTH/5TZiBfBB4avIEzVzwAgBcAxtTvCUq/P12UBbNmMT4AupUhSIW5fbzpbbgLQls8cmIS50Y8OAowEsKp60MLeygJt0iKw7BXn8LGCKAYUBbh0NMhBGUBgW6KgAgC7Lrn+JUQzjYVBGBFipxyCIebDMKKVXmzdsKvJnH2SnNAWNEyN4Jgq9AczkQQzAcEQDkER4XmcOaKB8Xh5x8IABEEqwThyIlJ/OFPRTA1BsKiAXDMjTABoCwg7wHjU9LcJkCl3F6beCBEvzGREzz+lVZ8/Z5EmCBRkwIQAR76fBIJm+AHy5toJP7GtKD/y614YHsC2jRG/KIAMIW5dc8WF0f3t8HXgqDGCVeK/1pJvNXAlisv1v7/c8Pgs5+ycfyRdgQ1QGhG8UtygsoKvfSubgeDS4QQic9OC/r2huKDJhC/5DDIFJa0OzctHsKsld/bin13h+JVk7xpWPI0FIfp685NDgYPVIdQLv4HyxRvTH3yhJrWIcrhd3bND6FS/IPLES//q/PjhlDzRqwGIU7xUYg8cT6PF14PM0ZtmgDAfBCiCWdjEm8xcOrlAn40PI3vnZrCuREPFsdXRS7bFZVDOHagHb4WjE+FDm854qMo8czLBfSfzqGzjWDXobMUiy+OStpdXQ5+sq8N3+9twb67wzhfq3hVEv/D0zmkWmimgIq7vRZbMIpK2i/e5WL/PcmZCS9X/LoWmknH69FjjDUaR17a1JgqVxM/Z2fp6Umcu7o8CLGnI0xhyKpV/Kkq4udrr81AME0AoJZRLr5/AfHVIETvHVYVgMhR/uZSAQMlh7eQ+PkgnB3xwLQ0c+BGi7dK4vt/u7iVrwbh4C8n8epffHxoHS96J6jVLL4SgrEIR05MoWerG74glSbdAVGIfDYG8eW/aSug4AtOXsgvunWnGiGeCfj1+QIeH87hprbwHb7EUORIlCw5tGgTaJgPuKmNkLBDU4izHRglTE3rBKNk6UufcXHsQDs8X5q7KVovCIEBdneHBZQXNA5Cw0wg6izt7g5LaS+ovdu8KgGUl9K7ShD8BkBoeCY4C8Ij7ct677AqAcyC0OVg6EBt7x1qBiCAH28giq+9Vl8IBAF8hiBLzAvmYVGdX89n5r1Dl4Oj+9tR9AVeUI/rGSLEDAiyDMK7xDYg1Y+KtbgEZkCp+h5xc0q56e5uBycPrkPSxcyhx/j0Q4htAHhPQfAq2N4slBea87vhxEb+FmC6KDPHUeteLGmgNUHo2ZLAMxfzSDgU22k+IQjYBlC4TF2P/nsblLvgYemiLyt+gsMI0OrSzMHreE1AQRtvO6WHxbp+eewNdtq6qh2XJ2qMq6wD9FnH5TnTS1pAT5DlkMj8nKMiY6Wf+N2fCFkOCdETmQxpTqeHrdGhzud1fvwVlUgpEQmwRoeIBCqRUkF+/JXRwc5hpIctzmxICwAEoh7Wfj7LylUiRq898UazcpX281kt6mEAwIa0MAbIIJ3hN493vGN0sQdgj1XCWks7Ibw2l7AA8oye7nnzeMc7SGcYA2TCgJbp1em0WNeGPnxBe5N7AB5TbskcRMxqXnYRCZSbUgCN6cLUvdeGbr6QTouFTG/ZxcnSiG5UbvjWv2533OQvVv/V2dbS1dncRa848Y23fvaxtyvvD1e/PH148qsgHCLIZlIJwPgQE0BExx2YY0jtCUQWiBXANiS6PC168Oqxjucqtc0LAEDF9fk+3vjYd7eTkT0QswVibgWkE4DbZMtfBGgcxO+B+DVhenH0yZ9eAgZMtevz/wXn2A6xtvAS1wAAAABJRU5ErkJggg==" alt="nDessk logo" width="36" height="36" class="size-9 flex-none">\n'
    '      <span>\n'
    '        <span class="block text-base font-semibold leading-tight">Homenet</span>\n'
    '        <span class="block text-xs text-slate-500">Home network check-up · a project of nDessk<span id="ver" class="hidden sm:inline"></span></span>\n'
    '      </span>\n'
    '    </button>\n'
    '    <nav class="flex items-center gap-2">\n'
    '      <button type="button" data-act="home" class="hidden rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 sm:block">Households</button>\n'
    '      <button type="button" data-act="quit" class="rounded-lg px-3 py-2 text-sm font-medium text-slate-700 ring-1 ring-slate-300 hover:bg-slate-100">Close</button>\n'
    '    </nav>\n'
    '  </div>\n'
    '</header>\n'
    '\n'
    '<main id="app" class="mx-auto max-w-5xl px-4 py-8 sm:px-6" aria-live="polite"></main>\n'
    '\n'
    '<div id="toast" class="pointer-events-none fixed inset-x-0 bottom-6 z-50 flex justify-center px-4"></div>\n'
    '<div id="modal"></div>\n'
    '\n'
    '<datalist id="brandlist"></datalist>\n'
    '<datalist id="roomlist"></datalist>\n'
    '\n'
    '<script>\n'
    '"use strict";\n'
    'const T = new URLSearchParams(location.search).get("t") || "";\n'
    'const app = document.getElementById("app");\n'
    'const S = { view: "loading", st: null, review: null, w: null, hh: null, job: null, edit: null, banner: null, busy: false };\n'
    'const COMMON_ROOMS = ["Living room", "Kitchen", "Dining room", "Office", "Main bedroom", "Bedroom", "Kids\' room", "Guest room",\n'
    '  "Family room", "Hallway", "Garage", "Basement", "Attic", "Laundry", "Porch", "Patio", "Garden"];\n'
    '\n'
    '// ------------------------------------------------------------------ helpers\n'
    'const esc = (s) => String(s ?? "").replace(/[&<>"\']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", \'"\': "&quot;", "\'": "&#39;" }[c]));\n'
    'const fileUrl = (slug, name) => `/files/${encodeURIComponent(slug)}/${name}?t=${encodeURIComponent(T)}`;\n'
    'const plural = (n, one, many) => `${n} ${n === 1 ? one : (many || one + "s")}`;\n'
    'const fmtDate = (iso) => { if (!iso) return ""; const d = new Date(iso + "T12:00:00"); return d.toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" }); };\n'
    '\n'
    'async function api(path, body) {\n'
    '  const opt = { method: body === undefined ? "GET" : "POST", headers: { "X-Token": T } };\n'
    '  if (body !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }\n'
    '  let r;\n'
    '  try { r = await fetch(path, opt); } catch (e) { throw new Error("The check-up program isn\'t answering. Is its window still open?"); }\n'
    '  const j = await r.json().catch(() => ({ error: "Unexpected reply (" + r.status + ")" }));\n'
    '  if (!r.ok) throw new Error(j.error || "Error " + r.status);\n'
    '  return j;\n'
    '}\n'
    '\n'
    'function toast(msg, kind) {\n'
    '  const box = document.getElementById("toast");\n'
    '  const tone = kind === "error" ? "bg-critical text-white" : "bg-slate-900 text-white";\n'
    '  box.innerHTML = `<div role="status" class="pointer-events-auto max-w-lg rounded-xl px-4 py-3 text-sm font-medium shadow-lg ${tone}">${esc(msg)}</div>`;\n'
    '  clearTimeout(toast.t);\n'
    '  toast.t = setTimeout(() => (box.innerHTML = ""), kind === "error" ? 7000 : 3500);\n'
    '}\n'
    '\n'
    'function go(view) { S.view = view; S.edit = null; document.getElementById("toast").innerHTML = ""; render(); window.scrollTo(0, 0); }\n'
    'function render() { app.innerHTML = (VIEWS[S.view] || VIEWS.loading)(); afterRender(); }\n'
    'function afterRender() {\n'
    '  const log = document.getElementById("joblog");\n'
    '  if (log) log.scrollTop = log.scrollHeight;\n'
    '  const f = app.querySelector("[data-autofocus]");\n'
    '  if (f) f.focus();\n'
    '}\n'
    '\n'
    'const BTN = "inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2.5 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600 disabled:opacity-50 disabled:cursor-not-allowed";\n'
    'const PRIMARY = BTN + " bg-brand-600 text-white shadow-sm hover:bg-brand-700";\n'
    'const SECOND = BTN + " bg-white text-slate-800 ring-1 ring-slate-300 hover:bg-slate-50";\n'
    'const QUIET = "rounded-md px-2.5 py-1.5 text-sm font-medium text-slate-700 ring-1 ring-slate-300 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-brand-600";\n'
    'const CARD = "rounded-2xl bg-white p-5 shadow-sm ring-1 ring-slate-200 sm:p-6";\n'
    'const INPUT = "block w-full rounded-lg border-0 bg-white px-3 py-2 text-sm text-slate-900 ring-1 ring-slate-300 placeholder:text-slate-400 focus:ring-2 focus:ring-brand-600 focus:outline-none";\n'
    'const LABEL = "block text-sm font-medium text-slate-800";\n'
    '\n'
    'const GRADE_BG = { A: "bg-grade-a text-white", B: "bg-grade-b text-white", C: "bg-grade-c text-slate-900", D: "bg-grade-d text-slate-900", F: "bg-grade-f text-white" };\n'
    'const TIER = {\n'
    '  critical: { name: "Do this now", bar: "border-critical", pill: "bg-red-50 text-critical ring-red-200", dot: "bg-critical" },\n'
    '  high: { name: "Do this week", bar: "border-high", pill: "bg-orange-50 text-high ring-orange-200", dot: "bg-high" },\n'
    '  medium: { name: "Do this month", bar: "border-medium", pill: "bg-amber-50 text-medium ring-amber-200", dot: "bg-medium" },\n'
    '  low: { name: "Good hygiene", bar: "border-low", pill: "bg-blue-50 text-brand-700 ring-blue-200", dot: "bg-low" },\n'
    '};\n'
    'const STATUS = {\n'
    '  open: ["Open", "bg-slate-100 text-slate-700 ring-slate-200"],\n'
    '  reopened: ["Back again", "bg-red-50 text-critical ring-red-200"],\n'
    '  done: ["Done, next scan confirms", "bg-blue-50 text-brand-700 ring-blue-200"],\n'
    '  fixed: ["Fixed", "bg-emerald-50 text-emerald-800 ring-emerald-200"],\n'
    '  accepted: ["Left as is", "bg-slate-100 text-slate-600 ring-slate-200"],\n'
    '};\n'
    'const SIGNAL = {\n'
    '  strong: "bg-emerald-50 text-emerald-800 ring-emerald-200", good: "bg-lime-50 text-lime-800 ring-lime-200",\n'
    '  fair: "bg-amber-50 text-amber-800 ring-amber-200", weak: "bg-red-50 text-critical ring-red-200",\n'
    '};\n'
    'const pill = (text, cls) => `<span class="inline-flex items-center whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ring-inset ${cls}">${esc(text)}</span>`;\n'
    'const spinner = (cls) => `<svg class="animate-spin ${cls || "size-4"}" viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="9" stroke="currentColor" stroke-opacity=".25" stroke-width="3"/><path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" stroke-width="3" stroke-linecap="round"/></svg>`;\n'
    '\n'
    'function grade(g, size) {\n'
    '  const big = size === "lg" ? "size-20 text-4xl" : "size-12 text-2xl";\n'
    '  return g ? `<span class="grid ${big} flex-none place-items-center rounded-full font-bold ${GRADE_BG[g] || "bg-slate-200"}" aria-label="Grade ${esc(g)}">${esc(g)}</span>`\n'
    '           : `<span class="grid ${big} flex-none place-items-center rounded-full bg-slate-100 font-bold text-slate-400" aria-label="Not graded yet">?</span>`;\n'
    '}\n'
    '\n'
    'function floorsOf(house) {\n'
    '  const n = Math.max(1, Math.min(3, (house && house.floors) || 1));\n'
    '  const out = [];\n'
    '  for (let i = n; i >= 1; i--) out.push(String(i));\n'
    '  if (house && house.basement) out.push("B");\n'
    '  return out;\n'
    '}\n'
    'function floorName(f, house) {\n'
    '  const n = (house && house.floors) || 1;\n'
    '  if (f === "B") return "Basement";\n'
    '  if (f === "1") return n === 1 ? "Ground floor" : "Ground floor (1)";\n'
    '  if (n === 2 && f === "2") return "Upstairs (2)";\n'
    '  return "Floor " + f + (n >= 3 && f === String(n) ? " (top)" : "");\n'
    '}\n'
    'const SPOT_ROW = ["front", "middle", "back"], SPOT_COL = ["left", "centre", "right"];\n'
    'function spotText(r, house) {\n'
    '  if (r.floor == null) return "";\n'
    '  const where = r.row === 1 && r.col === 1 ? "middle" : [r.row === 1 ? "" : SPOT_ROW[r.row], r.col === 1 ? "" : SPOT_COL[r.col]].filter(Boolean).join(" ");\n'
    '  return `${floorName(r.floor, house)}, ${where}`;\n'
    '}\n'
    '\n'
    '// ------------------------------------------------------------------ views\n'
    'const VIEWS = {};\n'
    '\n'
    'VIEWS.loading = () => `<div class="flex items-center gap-3 text-slate-500">${spinner("size-5")} Loading…</div>`;\n'
    '\n'
    'VIEWS.closed = () => `<div class="${CARD} mx-auto max-w-lg text-center">\n'
    '  <h1 class="text-xl font-semibold">The check-up program has closed</h1>\n'
    '  <p class="mt-2 text-slate-600">You can close this tab. Everything is saved in the household folders and will be here next time.</p></div>`;\n'
    '\n'
    'VIEWS.home = () => {\n'
    '  const hs = (S.st && S.st.households) || [];\n'
    '  const banner = S.banner ? `<div class="mb-6 rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-900 ring-1 ring-emerald-200">${esc(S.banner)}</div>` : "";\n'
    '  const cards = hs.map((h) => {\n'
    '    const due = h.due_days < 0 ? pill("Overdue", "bg-red-50 text-critical ring-red-200")\n'
    '      : h.due_days <= 30 ? pill("Due soon", "bg-amber-50 text-amber-800 ring-amber-200") : "";\n'
    '    const counts = [h.urgent ? `<span class="font-semibold text-critical">${h.urgent} to do now</span>` : "",\n'
    '      `${h.open} open`, h.fixed ? `${h.fixed} fixed` : ""].filter(Boolean).join(" · ");\n'
    '    return `<li class="${CARD} flex flex-col gap-4">\n'
    '      <div class="flex items-start gap-4">\n'
    '        ${grade(h.current.grade)}\n'
    '        <div class="min-w-0 flex-1">\n'
    '          <h3 class="truncate text-lg font-semibold">${esc(h.household)}</h3>\n'
    '          <p class="text-sm text-slate-500">${h.current.score != null ? `Score ${esc(h.current.score)}/100 · ` : ""}${plural(h.visits, "visit")}${h.last_visit ? `, last ${esc(fmtDate(h.last_visit))}` : ""}</p>\n'
    '          <p class="mt-1 text-sm text-slate-700">${counts}</p>\n'
    '        </div>\n'
    '      </div>\n'
    '      <p class="flex flex-wrap items-center gap-2 text-sm text-slate-600">Next check-up ${esc(fmtDate(h.next_due))} ${due}</p>\n'
    '      <div class="mt-auto flex flex-wrap gap-2">\n'
    '        <button type="button" class="${PRIMARY}" data-act="open-hh" data-slug="${esc(h.slug)}">To-do list</button>\n'
    '        ${h.has_report ? `<a class="${SECOND}" href="${fileUrl(h.slug, "latest-report.html")}" target="_blank" rel="noopener">Report</a>` : ""}\n'
    '        <button type="button" class="${SECOND}" data-act="again" data-slug="${esc(h.slug)}">Check again</button>\n'
    '      </div></li>`;\n'
    '  }).join("");\n'
    '  return `${banner}\n'
    '  <section class="${CARD} relative overflow-hidden sm:p-8">\n'
    '    <div class="max-w-xl">\n'
    '      <h1 class="text-2xl font-bold tracking-tight sm:text-3xl">Check a home\'s network</h1>\n'
    '      <p class="mt-3 text-slate-600">Finds every device on the Wi-Fi this computer is connected to, spots the risky ones, and turns it into a to-do list in plain words. It doesn\'t change any settings or try any passwords.</p>\n'
    '      <div class="mt-6 flex flex-wrap gap-3">\n'
    '        <button type="button" class="${PRIMARY} px-5 py-3 text-base" data-act="setup">Start a check-up</button>\n'
    '      </div>\n'
    '      <p class="mt-4 text-xs text-slate-500">Saved in ${esc(S.st ? S.st.home : "")}</p>\n'
    '    </div>\n'
    '    <svg class="pointer-events-none absolute -right-6 -bottom-8 hidden h-56 text-brand-100 md:block" viewBox="0 0 200 160" fill="none" aria-hidden="true">\n'
    '      <path d="M20 80 100 16l80 64v72H20z" fill="currentColor"/><path d="M70 104a42 42 0 0 1 60 0M82 118a24 24 0 0 1 36 0" stroke="#2a64b8" stroke-width="7" stroke-linecap="round"/><circle cx="100" cy="132" r="6" fill="#2a64b8"/>\n'
    '    </svg>\n'
    '  </section>\n'
    '  <section class="mt-10">\n'
    '    <h2 class="text-lg font-semibold">Households</h2>\n'
    '    ${hs.length ? `<ul class="mt-4 grid gap-4 md:grid-cols-2">${cards}</ul>`\n'
    '      : `<p class="mt-3 rounded-xl border border-dashed border-slate-300 p-6 text-sm text-slate-500">No check-ups yet. Each home you check gets its own folder with its reports and to-do list, so you can come back and pick up where you left off.</p>`}\n'
    '  </section>`;\n'
    '};\n'
    '\n'
    'VIEWS.setup = () => {\n'
    '  const f = S.form;\n'
    '  const hs = (S.st && S.st.households) || [];\n'
    '  const seg = (n) => `<button type="button" data-act="floors" data-n="${n}" aria-pressed="${f.floors === n}"\n'
    '      class="flex-1 px-4 py-2 text-sm font-semibold first:rounded-l-lg last:rounded-r-lg ring-1 ring-inset ${f.floors === n ? "bg-brand-600 text-white ring-brand-600" : "bg-white text-slate-700 ring-slate-300 hover:bg-slate-50"}">${n}</button>`;\n'
    '  const toggle = (k, title, body) => `<label class="flex gap-3 rounded-xl p-3 ring-1 ring-slate-200 ${f.offline ? "opacity-50" : "hover:bg-slate-50"}">\n'
    '      <input type="checkbox" class="mt-0.5 size-4 flex-none accent-brand-600" data-f="${k}" ${f[k] && !f.offline ? "checked" : ""} ${f.offline ? "disabled" : ""}>\n'
    '      <span><span class="block text-sm font-medium">${title}</span><span class="block text-sm text-slate-500">${body}</span></span></label>`;\n'
    '  return `<button type="button" data-act="home" class="text-sm font-medium text-brand-700 hover:underline">← Households</button>\n'
    '  <div class="mt-3 grid gap-6 lg:grid-cols-3">\n'
    '    <form class="${CARD} lg:col-span-2" data-act-submit="start" novalidate>\n'
    '      <h1 class="text-xl font-semibold">New check-up</h1>\n'
    '      <p class="mt-1 text-sm text-slate-600">Connect this computer to the home\'s main Wi-Fi first. The scan takes a few minutes.</p>\n'
    '      <div class="mt-6 grid gap-5 sm:grid-cols-2">\n'
    '        <div><label for="hh" class="${LABEL}">Whose home is this?</label>\n'
    '          <input id="hh" class="${INPUT} mt-1.5" data-f="household" value="${esc(f.household)}" placeholder="e.g. The Smiths" list="hhlist" autocomplete="off" ${f.household ? "" : "data-autofocus"}>\n'
    '          <datalist id="hhlist">${hs.map((h) => `<option value="${esc(h.household)}">`).join("")}</datalist></div>\n'
    '        <div><label for="aud" class="${LABEL}">Your name (shown on the report)</label>\n'
    '          <input id="aud" class="${INPUT} mt-1.5" data-f="auditor" value="${esc(f.auditor)}" placeholder="Optional"></div>\n'
    '      </div>\n'
    '      <fieldset class="mt-6"><legend class="${LABEL}">Floors above ground, for the home map</legend>\n'
    '        <div class="mt-1.5 flex max-w-xs">${seg(1)}${seg(2)}${seg(3)}</div>\n'
    '        <label class="mt-3 inline-flex items-center gap-2 text-sm"><input type="checkbox" class="size-4 accent-brand-600" data-f="basement" ${f.basement ? "checked" : ""}> There\'s also a basement</label>\n'
    '      </fieldset>\n'
    '      <fieldset class="mt-6 space-y-3"><legend class="${LABEL} mb-1.5">Checks that use the internet</legend>\n'
    '        ${toggle("exposure", "What the internet can see", "Sends only the home\'s public IP address to ipify.org and Shodan InternetDB.")}\n'
    '        ${toggle("dns", "DNS honesty check", "Looks up a few popular site names (like google.com) through Cloudflare and Google encrypted DNS to compare answers.")}\n'
    '      </fieldset>\n'
    '      <details class="mt-5 rounded-xl ring-1 ring-slate-200 open:pb-4" ${f.advOpen ? "open" : ""}>\n'
    '        <summary class="px-3 py-2.5 text-sm font-medium text-slate-700">More options</summary>\n'
    '        <div class="grid gap-4 px-3 pt-2 sm:grid-cols-2">\n'
    '          <label class="flex items-start gap-2 text-sm sm:col-span-2"><input type="checkbox" class="mt-0.5 size-4 accent-brand-600" data-f="offline" ${f.offline ? "checked" : ""}>\n'
    '            <span><b class="font-medium">Offline:</b> no internet lookups at all; uses the saved device-maker and exploited-flaws lists.</span></label>\n'
    '          <div><label for="net" class="${LABEL}">Network range</label><input id="net" class="${INPUT} mt-1.5 font-mono" data-f="network" value="${esc(f.network)}" placeholder="Automatic"></div>\n'
    '          <div><label for="rm" class="${LABEL}">Routine re-check every (months)</label><input id="rm" type="number" min="1" max="24" class="${INPUT} mt-1.5" data-f="recheck_months" value="${esc(f.recheck_months)}" placeholder="6"></div>\n'
    '        </div>\n'
    '      </details>\n'
    '      <label class="mt-6 flex items-start gap-3 rounded-xl bg-brand-50 p-4 text-sm ring-1 ring-brand-100">\n'
    '        <input type="checkbox" class="mt-0.5 size-4 flex-none accent-brand-600" data-f="permission" ${f.permission ? "checked" : ""}>\n'
    '        <span>This is my own network, or its owner has said I can check it.</span></label>\n'
    '      <div class="mt-6 flex flex-wrap items-center gap-3">\n'
    '        <button type="submit" class="${PRIMARY} px-5 py-3 text-base">Start the scan</button>\n'
    '        <span class="text-sm text-slate-500">Nothing is changed on any device.</span>\n'
    '      </div>\n'
    '    </form>\n'
    '    <aside class="space-y-4 text-sm text-slate-600">\n'
    '      <div class="${CARD}"><h2 class="font-semibold text-slate-900">What happens</h2>\n'
    '        <ol class="mt-3 list-decimal space-y-2 pl-5">\n'
    '          <li>The scan finds the devices on this Wi-Fi and what they are.</li>\n'
    "          <li>You name any it couldn't identify, and can test the guest Wi-Fi and walk the rooms.</li>\n"
    "          <li>A few questions about things a scan can't see.</li>\n"
    "          <li>You get a report, a one-page fridge sheet and a to-do list that's kept for next time.</li>\n"
    '        </ol></div>\n'
    '      <div class="${CARD}"><h2 class="font-semibold text-slate-900">Private by design</h2>\n'
    '        <p class="mt-2">Results stay on this computer. Only the checks ticked on the left use the internet.</p></div>\n'
    '    </aside>\n'
    '  </div>`;\n'
    '};\n'
    '\n'
    'VIEWS.job = () => {\n'
    '  const j = S.job || { state: "running", log: [] };\n'
    '  const title = { scan: "Scanning the network", guest: "Testing the guest network", finish: "Writing the report" }[S.jobKind] || "Working";\n'
    '  const lines = (j.log || []);\n'
    '  const last = lines.length ? lines[lines.length - 1] : "Starting…";\n'
    '  if (j.state === "error") {\n'
    '    return `<div class="${CARD} mx-auto max-w-2xl">\n'
    '      <h1 class="text-xl font-semibold text-critical">That didn\'t work</h1>\n'
    '      <p class="mt-2 text-slate-700">${esc(j.error)}</p>\n'
    '      ${lines.length ? `<pre class="mt-4 max-h-60 overflow-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">${esc(lines.join("\\n"))}</pre>` : ""}\n'
    '      <div class="mt-6 flex gap-3"><button type="button" class="${PRIMARY}" data-act="${S.jobKind === "scan" ? "setup-again" : "wizard"}">Back</button></div></div>`;\n'
    '  }\n'
    '  return `<div class="${CARD} mx-auto max-w-2xl">\n'
    '    <div class="flex items-center gap-4">\n'
    '      <span class="grid size-12 flex-none place-items-center rounded-full bg-brand-50 text-brand-600">${spinner("size-6")}</span>\n'
    '      <div class="min-w-0"><h1 class="text-xl font-semibold">${title}…</h1>\n'
    '        <p class="truncate text-sm text-slate-600">${esc(last)}</p></div>\n'
    '    </div>\n'
    '    ${S.jobKind === "scan" ? `<p class="mt-4 text-sm text-slate-600">This usually takes 2 to 5 minutes. Keep this computer on the home\'s Wi-Fi and don\'t let it go to sleep.</p>` : ""}\n'
    '    <p class="mt-4 text-xs text-slate-500" id="elapsed"></p>\n'
    '    <details class="mt-2"><summary class="text-sm font-medium text-slate-600">Details</summary>\n'
    '      <pre id="joblog" class="mt-2 max-h-72 overflow-auto whitespace-pre-wrap rounded-lg bg-slate-900 p-3 font-mono text-xs leading-relaxed text-slate-100">${esc(lines.join("\\n"))}</pre></details>\n'
    '  </div>`;\n'
    '};\n'
    '\n'
    '// ---------------------------------------------------------------- wizard\n'
    'function wizSteps() {\n'
    '  const r = S.review, out = [];\n'
    '  if (r.unknown.length) out.push(["unknown", "Unknown devices"]);\n'
    '  if (!r.router_detected) out.push(["router", "Router brand"]);\n'
    '  out.push(["guest", "Guest Wi-Fi test"], ["walk", "Wi-Fi in each room"], ["place", "Where devices are"], ["questions", "Questions"], ["finish", "Finish"]);\n'
    '  return out;\n'
    '}\n'
    '\n'
    'VIEWS.wizard = () => {\n'
    '  const r = S.review, w = S.w, steps = wizSteps();\n'
    '  const i = Math.max(0, steps.findIndex((s) => s[0] === w.step));\n'
    '  const key = steps[i][0];\n'
    '  const nav = steps.map((s, n) => `<li><button type="button" data-act="step" data-step="${s[0]}" aria-current="${n === i ? "step" : "false"}"\n'
    '      class="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm ${n === i ? "bg-brand-50 font-semibold text-brand-700" : "text-slate-600 hover:bg-slate-100"}">\n'
    '      <span class="grid size-6 flex-none place-items-center rounded-full text-xs font-bold ${n < i ? "bg-brand-600 text-white" : n === i ? "bg-white text-brand-700 ring-2 ring-brand-600" : "bg-slate-200 text-slate-600"}">${n < i ? "✓" : n + 1}</span>${s[1]}</button></li>`).join("");\n'
    '  const body = STEP[key]();\n'
    '  const last = key === "finish";\n'
    '  return `<div class="flex flex-wrap items-baseline justify-between gap-2">\n'
    '      <h1 class="text-xl font-semibold">${esc(r.household)}<span class="font-normal text-slate-500"> · visit ${r.visit}</span></h1>\n'
    '      <p class="text-sm text-slate-600">${plural(r.devices_found, "device")} found${r.ssid ? ` on <b class="font-medium">${esc(r.ssid)}</b>` : ""}</p></div>\n'
    '    <div class="mt-5 grid gap-6 md:grid-cols-[14rem_1fr]">\n'
    '      <nav aria-label="Steps"><ol class="space-y-1 md:sticky md:top-20">${nav}</ol>\n'
    '        <button type="button" data-act="cancel-scan" class="mt-4 px-3 text-xs text-slate-500 hover:text-critical hover:underline">Cancel this check-up</button></nav>\n'
    '      <section class="min-w-0">${body}\n'
    '        <div class="mt-6 flex flex-wrap items-center justify-between gap-3">\n'
    '          <button type="button" class="${SECOND}" data-act="prev" ${i === 0 ? "disabled" : ""}>Back</button>\n'
    '          ${last ? "" : `<button type="button" class="${PRIMARY}" data-act="next">Next</button>`}\n'
    '        </div></section></div>`;\n'
    '};\n'
    '\n'
    'const STEP = {};\n'
    'STEP.unknown = () => {\n'
    '  const rows = S.review.unknown.map((d) => `<li class="grid gap-2 py-4 sm:grid-cols-[1fr_16rem_auto] sm:items-center">\n'
    '      <div class="min-w-0"><p class="font-medium"><span aria-hidden="true">${esc(d.icon)}</span> ${esc(d.category)} <span class="font-mono text-sm font-normal text-slate-500">${esc(d.ip)}</span></p>\n'
    '        <p class="truncate text-sm text-slate-500">${esc(d.hint)}</p></div>\n'
    '      <input class="${INPUT}" data-g="labels" data-k="${esc(d.ip)}" value="${esc(S.w.labels[d.ip] || "")}" placeholder="What is it? (optional)" aria-label="What is ${esc(d.ip)}?">\n'
    '      <button type="button" class="${QUIET}" data-act="find" data-ip="${esc(d.ip)}">Find it</button></li>`).join("");\n'
    '  return `<div class="${CARD}"><h2 class="text-lg font-semibold">Devices it couldn\'t identify</h2>\n'
    '    <p class="mt-1 text-sm text-slate-600">If the household recognises one, type what it is, e.g. "Wyze cam in garage" or "Kasa plug, lamp". Their answer is remembered for next time. Leave the rest blank.</p>\n'
    '    <p class="mt-2 text-sm text-slate-600">Not sure which gadget it is? <b class="font-medium">Find it</b> watches the device while you switch things off one at a time.</p>\n'
    '    <ul class="mt-2 divide-y divide-slate-100">${rows}</ul></div>`;\n'
    '};\n'
    '\n'
    'STEP.router = () => `<div class="${CARD}"><h2 class="text-lg font-semibold">What brand is the router?</h2>\n'
    '  <p class="mt-1 text-sm text-slate-600">The scan couldn\'t tell. With the brand, the report gives step-by-step menu paths for each fix. It\'s usually printed on the router\'s label.</p>\n'
    '  <label for="brand" class="${LABEL} mt-5">Router brand</label>\n'
    '  <input id="brand" class="${INPUT} mt-1.5 max-w-sm" list="brandlist" data-w="brand" value="${esc(S.w.brand)}" placeholder="e.g. Netgear, TP-Link, eero, Xfinity" data-autofocus>\n'
    '  <p class="mt-2 text-xs text-slate-500">Skip it if nobody knows; the report then gives general directions.</p></div>`;\n'
    '\n'
    'STEP.guest = () => {\n'
    '  const g = S.w.guest;\n'
    '  let result = "";\n'
    '  if (g) {\n'
    '    if (g.warning) result = `<div class="mt-5 rounded-xl bg-amber-50 p-4 text-sm text-amber-900 ring-1 ring-amber-200"><b>Not a real test:</b> ${esc(g.warning)}</div>`;\n'
    '    else if (g.isolated) result = `<div class="mt-5 rounded-xl bg-emerald-50 p-4 text-sm text-emerald-900 ring-1 ring-emerald-200"><b>Isolated.</b> From the guest network, none of the main network\'s devices could be reached.</div>`;\n'
    '    else result = `<div class="mt-5 rounded-xl bg-red-50 p-4 text-sm text-red-900 ring-1 ring-red-200"><b>Not isolated.</b> ${plural((g.reachable || []).length, "main-network device")} could be reached from the guest network:\n'
    '      <ul class="mt-2 list-disc pl-5">${(g.reachable || []).slice(0, 8).map((d) => `<li>${esc(d.name)} <span class="font-mono">${esc(d.ip)}</span></li>`).join("")}</ul></div>`;\n'
    '  }\n'
    '  return `<div class="${CARD}"><h2 class="text-lg font-semibold">Guest or smart-device Wi-Fi <span class="text-sm font-normal text-slate-500">(optional)</span></h2>\n'
    '    <p class="mt-1 text-sm text-slate-600">If the home has a separate guest or IoT Wi-Fi, this checks that devices on it can\'t reach the main network\'s computers and phones. Skip it if there isn\'t one.</p>\n'
    '    <ol class="mt-4 list-decimal space-y-1.5 pl-5 text-sm">\n'
    '      <li>Connect this computer to the <b>guest</b> Wi-Fi (this page keeps working).</li>\n'
    "      <li>Wait until it's connected, then press <b>Run the test</b>.</li>\n"
    '      <li>Afterwards, reconnect to the main Wi-Fi.</li></ol>\n'
    '    <button type="button" class="${PRIMARY} mt-5" data-act="guest">${g ? "Run it again" : "Run the test"}</button>${result}</div>`;\n'
    '};\n'
    '\n'
    '// walk-around and device placement are shared by the wizard and the household "Rooms & map" page\n'
    'function walkPanel(w) {\n'
    '  const floors = floorsOf(w.house);\n'
    '  const sel = w.sel;\n'
    '  const byCell = {};\n'
    '  [...Object.values(w.layout || {}).map((p) => ({ room: p.name, floor: p.floor, row: p.row, col: p.col, old: true })), ...w.rooms]\n'
    '    .forEach((r) => { if (r.floor != null) byCell[`${r.floor}-${r.row}-${r.col}`] = r.room; });\n'
    '  const grid = (f) => {\n'
    '    let cells = "";\n'
    '    for (const row of [2, 1, 0]) for (const col of [0, 1, 2]) {\n'
    '      const on = sel && sel.floor === f && sel.row === row && sel.col === col;\n'
    '      const name = byCell[`${f}-${row}-${col}`];\n'
    '      const editing = name && w.renaming && w.renaming.key === name.toLowerCase();\n'
    '      const look = on ? "bg-brand-600 font-semibold text-white" : name ? "bg-brand-50 text-brand-700 ring-1 ring-brand-100 hover:bg-brand-100" : "bg-slate-100 text-slate-400 hover:bg-slate-200";\n'
    '      const label = `${esc(floorName(f, w.house))}, ${SPOT_ROW[row]} ${SPOT_COL[col]}${name ? ", " + esc(name) : ""}`;\n'
    '      if (editing) {\n'
    '        cells += `<div class="relative flex h-12 items-center rounded-md bg-white ring-2 ring-brand-600">\n'
    '          <input data-rename-input class="h-full w-full min-w-0 rounded-md bg-transparent px-1 text-center text-[11px] outline-none" maxlength="40"\n'
    '            value="${esc(w.renaming.value)}" aria-label="New name for ${esc(name)}" autocomplete="off"></div>`;\n'
    '        continue;\n'
    '      }\n'
    '      cells += `<div class="relative">\n'
    '        <button type="button" data-act="cell" data-f="${f}" data-r="${row}" data-c="${col}" aria-pressed="${!!on}"\n'
    '        aria-label="${label}${name ? ". Drag to move it, or use the pencil to rename it." : ""}"${name ? ` draggable="true" data-room="${esc(name)}"` : ""}\n'
    '        class="flex h-12 w-full items-center justify-center overflow-hidden rounded-md px-1 text-center text-[11px] leading-tight ${name ? "cursor-grab select-none active:cursor-grabbing" : ""} ${look}">${esc(name || "")}</button>\n'
    '        ${name ? `<button type="button" data-act="rename-room" data-room="${esc(name)}" draggable="false" title="Rename ${esc(name)}" aria-label="Rename ${esc(name)}"\n'
    '          class="absolute right-0 top-0 flex size-4 items-center justify-center rounded-bl-md rounded-tr-md bg-white/90 text-[10px] leading-none text-brand-700 shadow-sm ring-1 ring-brand-100 hover:bg-brand-600 hover:text-white">&#9998;</button>` : ""}</div>`;\n'
    '    }\n'
    '    return `<div><p class="mb-1.5 text-xs font-semibold text-slate-600">${esc(floorName(f, w.house))}</p>\n'
    '      <div class="grid grid-cols-3 gap-1 rounded-lg p-1 ring-1 ring-slate-200">${cells}</div></div>`;\n'
    '  };\n'
    '  const list = w.rooms.map((r, n) => `<li class="flex flex-wrap items-center gap-x-3 gap-y-1 py-3">\n'
    '      <span class="min-w-0 flex-1"><span class="font-medium">${esc(r.room)}</span>\n'
    '        <span class="block text-xs text-slate-500">${esc(spotText(r, w.house) || "No spot on the map")}</span></span>\n'
    '      ${pill(r.word ? r.word[0].toUpperCase() + r.word.slice(1) : "No reading", SIGNAL[r.word] || "bg-slate-100 text-slate-600 ring-slate-200")}\n'
    '      <span class="w-36 text-right text-sm tabular-nums text-slate-600">${r.dbm != null ? esc(r.dbm) + " dBm" : "signal unreadable"}${r.ping_ms != null ? `<span class="block text-xs">${esc(r.ping_ms)} ms to router${r.loss_pct ? `, ${esc(r.loss_pct)}% lost` : ""}</span>` : ""}</span>\n'
    '      <button type="button" class="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-critical" data-act="rm-room" data-n="${n}" aria-label="Remove ${esc(r.room)}">✕</button></li>`).join("");\n'
    '  const segN = (n) => `<button type="button" data-act="wfloors" data-n="${n}" aria-pressed="${w.house.floors === n}" class="px-3 py-1 text-xs font-semibold first:rounded-l-md last:rounded-r-md ring-1 ring-inset ${w.house.floors === n ? "bg-brand-600 text-white ring-brand-600" : "bg-white text-slate-700 ring-slate-300"}">${n}</button>`;\n'
    '  return `<div class="${CARD}"><h2 class="text-lg font-semibold">Wi-Fi in each room <span class="text-sm font-normal text-slate-500">(optional)</span></h2>\n'
    '    <p class="mt-1 text-sm text-slate-600">Carry this computer to a room, wait a few seconds, type the room\'s name, tap where it is on the plan, then press <b>Measure here</b>. It records the Wi-Fi strength and how quickly the router answers. Weak rooms show up on the report\'s home map.</p>\n'
    '    <div class="mt-5 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">\n'
    '      <span class="font-medium">Floors above ground</span><span class="flex">${segN(1)}${segN(2)}${segN(3)}</span>\n'
    '      <label class="inline-flex items-center gap-2"><input type="checkbox" class="size-4 accent-brand-600" data-act-change="wbase" ${w.house.basement ? "checked" : ""}> Basement</label></div>\n'
    '    <div class="mt-5 grid gap-6 lg:grid-cols-[1fr_15rem]">\n'
    '      <div class="space-y-4">\n'
    '        <div><label for="roomname" class="${LABEL}">Room</label>\n'
    '          <input id="roomname" class="${INPUT} mt-1.5" list="roomlist" data-w="roomName" data-act-input="roomname" value="${esc(w.roomName || "")}" placeholder="e.g. Kitchen" autocomplete="off"></div>\n'
    '        <p class="text-sm text-slate-600">${sel ? `Spot: <b class="font-medium">${esc(spotText(sel, w.house))}</b>` : "Tap a square on the plan to show where the room is (optional)."}</p>\n'
    '        <button type="button" class="${PRIMARY}" data-act="measure" ${w.measuring ? "disabled" : ""}>${w.measuring ? spinner() + " Measuring…" : "Measure here"}</button>\n'
    '      </div>\n'
    '      <div><p class="flex justify-between text-[11px] font-medium uppercase tracking-wide text-slate-500"><span>Back</span></p>\n'
    '        <div class="mt-1 space-y-3">${floors.map(grid).join("")}</div>\n'
    '        <p class="mt-1 flex justify-between text-[11px] font-medium uppercase tracking-wide text-slate-500"><span>Left</span><span>Front (street)</span><span>Right</span></p>\n'
    '        ${Object.keys(byCell).length ? `<p class="mt-2 text-[11px] leading-snug text-slate-500">Drag a room to move it (dropping it on another room swaps them). Tap &#9998; to rename it.</p>` : ""}\n'
    '        ${w.renaming ? `<div class="mt-2 flex gap-1"><button type="button" class="rounded-md bg-brand-600 px-2 py-1 text-xs font-semibold text-white" data-act="rename-save">Save</button>\n'
    '          <button type="button" class="rounded-md bg-white px-2 py-1 text-xs font-semibold text-slate-700 ring-1 ring-slate-300" data-act="rename-cancel">Cancel</button></div>` : ""}</div>\n'
    '    </div>\n'
    '    ${w.rooms.length ? `<h3 class="mt-6 text-sm font-semibold text-slate-800">Measured this time</h3><ul class="divide-y divide-slate-100">${list}</ul>` : ""}\n'
    '  </div>`;\n'
    '}\n'
    '\n'
    '// ---- editing the home layout grid: drag a room to move it (or swap with another), rename it with the pencil\n'
    'function layoutRooms(w) {\n'
    '  // rooms shown on the grid, by lower-case name; a room measured this time wins over its remembered spot\n'
    '  const map = new Map();\n'
    '  Object.values(w.layout || {}).forEach((p) => {\n'
    '    if (p && p.floor != null && p.name) map.set(String(p.name).toLowerCase(), { name: p.name, floor: String(p.floor), row: Number(p.row), col: Number(p.col) });\n'
    '  });\n'
    '  (w.rooms || []).forEach((r) => {\n'
    '    if (r.floor != null) map.set(r.room.toLowerCase(), { name: r.room, floor: String(r.floor), row: Number(r.row), col: Number(r.col) });\n'
    '  });\n'
    '  return [...map.values()];\n'
    '}\n'
    '\n'
    'function layoutPayload(w) {\n'
    '  return layoutRooms(w).map((r) => ({ name: r.name, floor: r.floor, row: r.row, col: r.col }));\n'
    '}\n'
    '\n'
    'function setRoomPos(w, name, pos) {\n'
    '  const k = name.toLowerCase();\n'
    '  let found = false;\n'
    '  (w.rooms || []).forEach((r) => { if (r.room.toLowerCase() === k) { Object.assign(r, pos); found = true; } });\n'
    '  const lp = (w.layout || {})[k];\n'
    '  if (lp) { Object.assign(lp, pos); found = true; }\n'
    '  if (!found) w.layout[k] = Object.assign({ name }, pos);\n'
    '}\n'
    '\n'
    'function roomAt(w, f, row, col) {\n'
    '  return layoutRooms(w).find((r) => r.floor === String(f) && r.row === Number(row) && r.col === Number(col)) || null;\n'
    '}\n'
    '\n'
    'function moveRoom(w, name, target) {\n'
    '  const src = layoutRooms(w).find((r) => r.name.toLowerCase() === String(name).toLowerCase());\n'
    '  if (!src) return;\n'
    '  const to = { floor: String(target.floor), row: Number(target.row), col: Number(target.col) };\n'
    '  if (src.floor === to.floor && src.row === to.row && src.col === to.col) return;\n'
    '  const other = roomAt(w, to.floor, to.row, to.col);\n'
    '  if (other && other.name.toLowerCase() !== src.name.toLowerCase()) {\n'
    '    setRoomPos(w, other.name, { floor: src.floor, row: src.row, col: src.col });  // swap: never overwrite a room\n'
    '    toast(`${src.name} and ${other.name} swapped places.`);\n'
    '  } else {\n'
    '    toast(`${src.name} moved.`);\n'
    '  }\n'
    '  setRoomPos(w, src.name, to);\n'
    '  if (w.sel && String(w.sel.floor) === src.floor && Number(w.sel.row) === src.row && Number(w.sel.col) === src.col) w.sel = null;\n'
    '  render();\n'
    '}\n'
    '\n'
    'function knownRoomNames(w) {\n'
    '  return new Set([...layoutRooms(w).map((r) => r.name.toLowerCase()), ...(w.rooms || []).map((r) => r.room.toLowerCase()),\n'
    '    ...Object.values(w.layout || {}).map((p) => String(p.name || "").toLowerCase())]);\n'
    '}\n'
    '\n'
    'function renameRoom(w, oldName, raw) {\n'
    '  const name = String(raw || "").trim().slice(0, 40);\n'
    '  const ok = oldName.toLowerCase();\n'
    '  if (!name) { toast("Type a name for the room.", "error"); return false; }\n'
    '  if (name === oldName) return true;\n'
    '  if (name.toLowerCase() !== ok && knownRoomNames(w).has(name.toLowerCase())) {\n'
    '    toast(`There is already a room called ${name}.`, "error");\n'
    '    return false;\n'
    '  }\n'
    '  const nk = name.toLowerCase();\n'
    '  (w.rooms || []).forEach((r) => { if (r.room.toLowerCase() === ok) r.room = name; });\n'
    '  const lp = (w.layout || {})[ok];\n'
    '  if (lp) { delete w.layout[ok]; lp.name = name; w.layout[nk] = lp; }\n'
    '  Object.keys(w.placed || {}).forEach((k) => { if (String(w.placed[k] || "").trim().toLowerCase() === ok) w.placed[k] = name; });\n'
    '  if (w.roomName && w.roomName.trim().toLowerCase() === ok) w.roomName = name;\n'
    '  // remember the rename from the original name, so saving updates stored rooms and device placements\n'
    '  w.renames = w.renames || [];\n'
    '  const prev = w.renames.find((x) => x.to.toLowerCase() === ok);\n'
    '  if (prev) prev.to = name; else w.renames.push({ from: oldName, to: name });\n'
    '  w.renames = w.renames.filter((x) => x.from !== x.to);\n'
    '  fillRoomList(w);\n'
    '  return true;\n'
    '}\n'
    '\n'
    'const DROP_ON = ["ring-2", "ring-brand-600", "bg-brand-100"];\n'
    'let dragRoom = null, dragMoved = false;\n'
    'function cellOf(el) { return el && el.closest ? el.closest(\'[data-act="cell"]\') : null; }\n'
    'document.addEventListener("dragstart", (e) => {\n'
    '  const el = cellOf(e.target);\n'
    '  if (!el || !el.dataset.room || !S.w) { return; }\n'
    '  dragRoom = el.dataset.room; dragMoved = false;\n'
    '  e.dataTransfer.effectAllowed = "move";\n'
    '  try { e.dataTransfer.setData("text/plain", dragRoom); } catch (err) { /* older browsers */ }\n'
    '});\n'
    'document.addEventListener("dragover", (e) => {\n'
    '  const el = cellOf(e.target);\n'
    '  if (!dragRoom || !el) return;\n'
    '  e.preventDefault();\n'
    '  e.dataTransfer.dropEffect = "move";\n'
    '  el.classList.add(...DROP_ON);\n'
    '});\n'
    'document.addEventListener("dragleave", (e) => {\n'
    '  const el = cellOf(e.target);\n'
    '  if (el && !(e.relatedTarget && el.contains(e.relatedTarget))) el.classList.remove(...DROP_ON);\n'
    '});\n'
    'document.addEventListener("drop", (e) => {\n'
    '  const el = cellOf(e.target);\n'
    '  if (!dragRoom || !el || !S.w) return;\n'
    '  e.preventDefault();\n'
    '  el.classList.remove(...DROP_ON);\n'
    '  const name = dragRoom; dragRoom = null; dragMoved = true;\n'
    '  moveRoom(S.w, name, { floor: el.dataset.f, row: el.dataset.r, col: el.dataset.c });\n'
    '});\n'
    'document.addEventListener("dragend", () => {\n'
    '  dragRoom = null;\n'
    '  document.querySelectorAll("." + DROP_ON[0]).forEach((el) => el.classList.remove(...DROP_ON));\n'
    '  setTimeout(() => { dragMoved = false; }, 0);\n'
    '});\n'
    '\n'
    '// touch screens: press and hold a room briefly, then drag it to another square\n'
    'let touch = null;\n'
    'document.addEventListener("pointerdown", (e) => {\n'
    '  if (e.pointerType !== "touch") return;\n'
    '  const el = cellOf(e.target);\n'
    '  if (!el || !el.dataset.room || (e.target.closest && e.target.closest(\'[data-act="rename-room"]\'))) return;\n'
    '  touch = { name: el.dataset.room, x: e.clientX, y: e.clientY, active: false, timer: setTimeout(() => { if (touch) touch.active = true; }, 250) };\n'
    '});\n'
    'document.addEventListener("pointermove", (e) => {\n'
    '  if (!touch || e.pointerType !== "touch") return;\n'
    '  if (!touch.active && Math.hypot(e.clientX - touch.x, e.clientY - touch.y) > 12) { clearTimeout(touch.timer); touch = null; return; }\n'
    '  if (!touch.active) return;\n'
    '  e.preventDefault();\n'
    '  document.querySelectorAll(\'[data-act="cell"]\').forEach((c) => c.classList.remove(...DROP_ON));\n'
    '  const over = cellOf(document.elementFromPoint(e.clientX, e.clientY));\n'
    '  if (over) over.classList.add(...DROP_ON);\n'
    '}, { passive: false });\n'
    'document.addEventListener("pointerup", (e) => {\n'
    '  if (!touch || e.pointerType !== "touch") return;\n'
    '  clearTimeout(touch.timer);\n'
    '  const t = touch; touch = null;\n'
    '  if (!t.active) return;\n'
    '  document.querySelectorAll(\'[data-act="cell"]\').forEach((c) => c.classList.remove(...DROP_ON));\n'
    '  const over = cellOf(document.elementFromPoint(e.clientX, e.clientY));\n'
    '  dragMoved = true;\n'
    '  if (over && S.w) moveRoom(S.w, t.name, { floor: over.dataset.f, row: over.dataset.r, col: over.dataset.c });\n'
    '  setTimeout(() => { dragMoved = false; }, 0);\n'
    '});\n'
    'document.addEventListener("pointercancel", () => { if (touch) clearTimeout(touch.timer); touch = null; });\n'
    '\n'
    'function renameInput() { return document.querySelector("[data-rename-input]"); }\n'
    'function focusRename() { const i = renameInput(); if (i) { i.focus(); i.select(); } }\n'
    '\n'
    'function placePanel(w, devices) {\n'
    '  const rows = devices.map((d) => `<li class="grid gap-2 py-3 sm:grid-cols-[1fr_14rem] sm:items-center">\n'
    '      <div class="min-w-0"><p class="truncate font-medium"><span aria-hidden="true">${esc(d.icon)}</span> ${esc(d.label)}</p>\n'
    '        <p class="truncate text-xs text-slate-500">${esc([d.make_model !== d.label ? d.make_model : "", d.ip].filter(Boolean).join(" · "))}</p></div>\n'
    '      <input class="${INPUT}" list="roomlist" data-g="placed" data-k="${esc(d.key)}" value="${esc(w.placed[d.key] ?? "")}" placeholder="Room (optional)" aria-label="Room for ${esc(d.label)}"></li>`).join("");\n'
    '  return `<div class="${CARD}"><h2 class="text-lg font-semibold">Where are the devices? <span class="text-sm font-normal text-slate-500">(optional)</span></h2>\n'
    '    <p class="mt-1 text-sm text-slate-600">Type the room each device is in to put it on the report\'s home map. Suggestions come from earlier visits and device names. The router and riskiest devices are first.</p>\n'
    '    <ul class="mt-2 divide-y divide-slate-100">${rows}</ul></div>`;\n'
    '}\n'
    '\n'
    'STEP.walk = () => walkPanel(S.w);\n'
    'STEP.place = () => placePanel(S.w, S.review.devices);\n'
    '\n'
    'STEP.questions = () => {\n'
    '  const r = S.review;\n'
    '  const qs = r.questions.filter((q) => !(q.key === "wps_off" && r.wps_found));\n'
    '  const word = { true: "Yes", false: "No", null: "Not sure" };\n'
    '  const items = qs.map((q, n) => {\n'
    '    const v = S.w.answers[q.key];\n'
    '    const opt = (val, text) => {\n'
    '      const on = v === val;\n'
    '      return `<button type="button" data-act="ans" data-k="${q.key}" data-v="${String(val)}" aria-pressed="${on}"\n'
    '        class="flex-1 px-3 py-1.5 text-sm font-medium first:rounded-l-lg last:rounded-r-lg ring-1 ring-inset sm:flex-none sm:px-4 ${on ? "bg-brand-600 text-white ring-brand-600" : "bg-white text-slate-700 ring-slate-300 hover:bg-slate-50"}">${text}</button>`;\n'
    '    };\n'
    '    return `<li class="py-4"><p class="text-sm font-medium text-slate-900"><span class="text-slate-400">${n + 1}.</span> ${esc(q.text)}</p>\n'
    '      <div class="mt-2 flex flex-wrap items-center gap-3"><div class="flex w-full sm:w-auto" role="group" aria-label="Answer">${opt(true, "Yes")}${opt(false, "No")}${opt(null, "Not sure")}</div>\n'
    '      ${q.prev !== "unset" ? `<span class="text-xs text-slate-500">Last visit: ${word[String(q.prev)]}</span>` : ""}</div></li>`;\n'
    '  }).join("");\n'
    '  const wps = r.wps_found ? `<p class="mt-3 rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600 ring-1 ring-slate-200">The scan could see WPS for itself (${r.wps_on ? "it\'s on" : "it\'s off"}), so that question is skipped.</p>` : "";\n'
    '  return `<div class="${CARD}"><h2 class="text-lg font-semibold">Questions for the household</h2>\n'
    '    <p class="mt-1 text-sm text-slate-600">Things a scan can\'t see. "Not sure" is a fine answer.${r.visit > 1 ? " Last visit\'s answers are filled in; change any that are different now." : ""}</p>${wps}\n'
    '    <ul class="mt-2 divide-y divide-slate-100">${items}</ul></div>`;\n'
    '};\n'
    '\n'
    'STEP.finish = () => {\n'
    '  const r = S.review, w = S.w;\n'
    '  const labels = Object.values(w.labels).filter((v) => v && v.trim()).length;\n'
    '  const placed = Object.values(w.placed).filter((v) => v && String(v).trim()).length;\n'
    '  const asked = r.questions.filter((q) => !(q.key === "wps_off" && r.wps_found));\n'
    '  const missing = asked.filter((q) => !(q.key in w.answers)).length;\n'
    '  const g = w.guest;\n'
    '  const row = (k, v) => `<div class="flex justify-between gap-4 py-2.5"><dt class="text-slate-600">${k}</dt><dd class="text-right font-medium">${v}</dd></div>`;\n'
    '  return `<div class="${CARD}"><h2 class="text-lg font-semibold">Ready to write the report</h2>\n'
    '    <dl class="mt-3 divide-y divide-slate-100 text-sm">\n'
    '      ${row("Devices found", esc(r.devices_found))}\n'
    '      ${r.unknown.length ? row("Unknown devices named", `${labels} of ${r.unknown.length}`) : ""}\n'
    '      ${row("Router", esc(r.router_detected || w.brand || "Not known"))}\n'
    '      ${row("Guest Wi-Fi test", g ? (g.warning ? "Not a real test" : g.isolated ? "Isolated" : "Not isolated") : "Skipped")}\n'
    '      ${row("Rooms measured", w.rooms.length ? esc(w.rooms.map((x) => x.room).join(", ")) : "None")}\n'
    '      ${row("Devices placed in rooms", placed)}\n'
    '      ${row("Questions answered", `${asked.length - missing} of ${asked.length}`)}\n'
    '    </dl>\n'
    '    ${missing ? `<p class="mt-4 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900 ring-1 ring-amber-200">${plural(missing, "question")} not answered will count as "not sure".</p>` : ""}\n'
    '    <button type="button" class="${PRIMARY} mt-6 px-5 py-3 text-base" data-act="finish">Create the report</button></div>`;\n'
    '};\n'
    '\n'
    '// ---------------------------------------------------------------- household\n'
    'VIEWS.household = () => {\n'
    '  const h = S.hh;\n'
    '  const cur = h.current || {};\n'
    '  const active = h.items.filter((i) => i.status === "open" || i.status === "reopened");\n'
    '  const done = h.items.filter((i) => i.status === "done");\n'
    '  const closed = h.items.filter((i) => i.status === "fixed" || i.status === "accepted");\n'
    '  const banner = S.banner ? `<div class="mb-6 rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-900 ring-1 ring-emerald-200">${esc(S.banner)}</div>` : "";\n'
    '  const tiers = h.tiers.map((t) => {\n'
    '    const its = active.filter((i) => i.severity === t.key);\n'
    '    if (!its.length) return "";\n'
    '    return `<section class="mt-8"><h3 class="flex items-center gap-2 text-base font-semibold"><span class="size-2.5 rounded-full ${TIER[t.key].dot}" aria-hidden="true"></span>${esc(t.name)}\n'
    '        <span class="text-sm font-normal text-slate-500">${plural(its.length, "item")} · ${esc(t.blurb)}</span></h3>\n'
    '      <ul class="mt-3 space-y-3">${its.map(itemCard).join("")}</ul></section>`;\n'
    '  }).join("");\n'
    '  const visits = h.visits.filter((v) => v.score != null);\n'
    '  const trend = visits.length > 1 ? `<p class="mt-2 text-sm text-slate-600">Scores by visit: ${visits.map((v) => `<span class="tabular-nums">${esc(v.score)}</span>`).join(" → ")}${cur.score != null && cur.score !== visits[visits.length - 1].score ? ` <span class="text-slate-500">(each on the day of the scan) · now <span class="tabular-nums">${esc(cur.score)}</span> after later changes</span>` : ""}</p>` : "";\n'
    '  return `${banner}<button type="button" data-act="home" class="text-sm font-medium text-brand-700 hover:underline">← Households</button>\n'
    '  <section class="${CARD} mt-3">\n'
    '    <div class="flex flex-wrap items-center gap-5">\n'
    '      ${grade(cur.grade, "lg")}\n'
    '      <div class="min-w-0 flex-1">\n'
    '        <h1 class="text-2xl font-bold tracking-tight">${esc(h.household)}</h1>\n'
    '        <p class="text-sm text-slate-600">${cur.score != null ? `Score ${esc(cur.score)}/100 · ` : ""}${plural(active.length, "thing")} to do${done.length ? ` · ${done.length} done, waiting for the next scan to confirm` : ""}</p>\n'
    '        <p class="text-sm text-slate-600">Next check-up ${esc(fmtDate(h.next_due))} <span class="text-slate-500">(${esc(h.due_why)})</span></p>${trend}\n'
    '      </div>\n'
    '    </div>\n'
    '    <div class="mt-5 flex flex-wrap gap-2">\n'
    '      ${h.files.report ? `<a class="${PRIMARY}" href="${fileUrl(h.slug, "latest-report.html")}" target="_blank" rel="noopener">Open the full report</a>` : ""}\n'
    '      ${h.files.fridge ? `<a class="${SECOND}" href="${fileUrl(h.slug, "fridge-sheet.html")}" target="_blank" rel="noopener">Fridge sheet</a>` : ""}\n'
    '      ${h.files.guides ? `<a class="${SECOND}" href="${fileUrl(h.slug, "fix-guides.html")}" target="_blank" rel="noopener">Fix guides</a>` : ""}\n'
    '      ${h.files.share ? `<button type="button" class="${SECOND}" data-act="share" aria-expanded="${!!S.shareOpen}">Share…</button>` : ""}\n'
    '      ${h.files.ics ? `<a class="${SECOND}" href="${fileUrl(h.slug, "next-checkup.ics")}" download="next-checkup.ics">Calendar reminder</a>` : ""}\n'
    '      <button type="button" class="${SECOND}" data-act="rooms">Rooms &amp; map</button>\n'
    '      <button type="button" class="${SECOND}" data-act="again" data-slug="${esc(h.slug)}">Check again</button>\n'
    '    </div>\n'
    '  </section>\n'
    '  ${h.unknown && h.unknown.length ? `<details class="${CARD} mt-6" ${S.openUnknown ? "open" : ""} data-remember="openUnknown">\n'
    '    <summary class="font-semibold">Devices not identified yet (${h.unknown.length})</summary>\n'
    '    <p class="mt-2 text-sm text-slate-600">Use <b class="font-medium">Find it</b> to track one down by switching things off one at a time, then name it. Names are remembered and the report updates.</p>\n'
    '    <ul class="mt-2 divide-y divide-slate-100">${h.unknown.map((d) => `<li class="flex flex-wrap items-center gap-3 py-3">\n'
    '      <div class="min-w-0 flex-1"><p class="font-medium"><span aria-hidden="true">${esc(d.icon)}</span> ${esc(d.category)} <span class="font-mono text-sm font-normal text-slate-500">${esc(d.ip)}</span></p>\n'
    '        <p class="truncate text-sm text-slate-500">${esc(d.hint)}</p></div>\n'
    '      <button type="button" class="${QUIET}" data-act="find" data-ip="${esc(d.ip)}" data-slug="${esc(h.slug)}">Find it</button></li>`).join("")}</ul></details>` : ""}\n'
    '  ${S.shareOpen && h.files.share ? `<section class="${CARD} mt-4 border-l-4 border-brand-600">\n'
    '    <h2 class="font-semibold">Share with family</h2>\n'
    '    <p class="mt-1 text-sm text-slate-600">A copy of the report made for sending: device hardware (MAC) addresses, the home\'s internet address, its IPv6 addresses and neighbours\' Wi-Fi names are left out, and the fix guides are included. It\'s a single file that opens in any web browser.</p>\n'
    '    <div class="mt-4 flex flex-wrap gap-2">\n'
    '      <a class="${PRIMARY}" href="${fileUrl(h.slug, "share-report.html")}&download=1">Download a copy to send</a>\n'
    '      <a class="${SECOND}" href="${fileUrl(h.slug, "share-report.html")}#print" target="_blank" rel="noopener">Save as PDF</a>\n'
    '      <a class="${SECOND}" href="${fileUrl(h.slug, "share-report.html")}" target="_blank" rel="noopener">Preview</a></div>\n'
    '    <p class="mt-3 text-xs text-slate-500">Save as PDF opens the print window: choose <b>Save as PDF</b> (or Microsoft Print to PDF) as the printer. The copy also lives in the household folder as share-report.html.</p></section>` : ""}\n'
    '  <h2 class="mt-10 text-lg font-semibold">To-do list</h2>\n'
    '  <p class="text-sm text-slate-600">Mark things as they\'re done; the next scan confirms them. The report and fridge sheet update straight away.</p>\n'
    '  ${active.length ? tiers : `<p class="mt-4 rounded-xl bg-emerald-50 p-4 text-sm text-emerald-900 ring-1 ring-emerald-200">Nothing left open. Nice work.</p>`}\n'
    '  ${done.length ? `<section class="mt-10"><h3 class="text-base font-semibold">Done, waiting for the next scan</h3><ul class="mt-3 space-y-3">${done.map(itemCard).join("")}</ul></section>` : ""}\n'
    '  ${closed.length ? `<details class="mt-10"><summary class="text-base font-semibold">Fixed and left as is (${closed.length})</summary><ul class="mt-3 space-y-3">${closed.map(itemCard).join("")}</ul></details>` : ""}\n'
    '  ${h.files.report ? `<details class="mt-10"><summary class="text-base font-semibold">Report preview</summary>\n'
    '    <iframe title="Report" src="${fileUrl(h.slug, "latest-report.html")}" class="mt-3 h-[80vh] w-full rounded-xl bg-white ring-1 ring-slate-200"></iframe></details>` : ""}`;\n'
    '};\n'
    '\n'
    'function itemCard(i) {\n'
    '  const t = TIER[i.severity] || TIER.low;\n'
    '  const st = STATUS[i.status] || STATUS.open;\n'
    '  const isOpen = i.status === "open" || i.status === "reopened";\n'
    '  const editing = S.edit && S.edit.key === i.key ? S.edit : null;\n'
    '  const hist = (i.history || []).filter((h) => h.note || h.event !== "found").slice(-3)\n'
    '    .map((h) => `<li>${esc(fmtDate(h.date))}: ${esc(h.event)}${h.note ? ` · “${esc(h.note)}”` : ""}</li>`).join("");\n'
    '  let form = "";\n'
    '  if (editing) {\n'
    '    const p = { d: ["What was done? (optional)", "Mark done"], a: ["Why is it being left as is?", "Leave as is"], n: ["Note", "Add note"] }[editing.action];\n'
    '    form = `<form class="mt-4 rounded-xl bg-slate-50 p-3 ring-1 ring-slate-200" data-act-submit="track" novalidate>\n'
    '      <label for="note" class="${LABEL}">${p[0]}</label>\n'
    '      <textarea id="note" rows="2" class="${INPUT} mt-1.5" data-autofocus ${editing.action === "a" ? "required" : ""}></textarea>\n'
    '      <div class="mt-3 flex gap-2"><button type="submit" class="${PRIMARY} py-2">${p[1]}</button><button type="button" class="${SECOND} py-2" data-act="edit-cancel">Cancel</button></div></form>`;\n'
    '  }\n'
    '  const actions = isOpen\n'
    '    ? `<button type="button" class="${QUIET}" data-act="edit" data-action="d" data-key="${esc(i.key)}">Mark done</button>\n'
    '       <button type="button" class="${QUIET}" data-act="edit" data-action="a" data-key="${esc(i.key)}">Leave as is</button>`\n'
    '    : `<button type="button" class="${QUIET}" data-act="reopen" data-key="${esc(i.key)}">Reopen</button>`;\n'
    '  return `<li class="rounded-xl border-l-4 bg-white p-4 shadow-sm ring-1 ring-slate-200 ${t.bar}">\n'
    '    <div class="flex flex-wrap items-start justify-between gap-2"><h4 class="font-semibold">${esc(i.title)}</h4>${pill(st[0], st[1])}</div>\n'
    '    ${i.detail ? `<p class="mt-1 line-clamp-3 text-sm text-slate-600">${esc(i.detail)}</p>` : ""}\n'
    '    ${i.fix && i.fix.length ? `<details class="mt-2"><summary class="text-sm font-medium text-brand-700">How to fix it</summary>\n'
    '      <ol class="mt-2 list-decimal space-y-1 pl-5 text-sm text-slate-700">${i.fix.map((f) => `<li>${esc(f)}</li>`).join("")}</ol></details>` : ""}\n'
    '    ${i.guide && S.hh.files.guides ? `<a class="mt-2 inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline" href="${fileUrl(S.hh.slug, "fix-guides.html")}#${esc(i.guide)}" target="_blank" rel="noopener">📘 Step-by-step guide: ${esc((S.hh.guide_titles || {})[i.guide] || "")}</a>` : ""}\n'
    '    ${i.accepted_reason ? `<p class="mt-2 text-sm text-slate-600">Reason: ${esc(i.accepted_reason)}</p>` : ""}\n'
    '    ${hist ? `<ul class="mt-2 space-y-0.5 text-xs text-slate-500">${hist}</ul>` : ""}\n'
    '    ${editing ? form : `<div class="mt-3 flex flex-wrap gap-2">${actions}\n'
    '      <button type="button" class="${QUIET}" data-act="edit" data-action="n" data-key="${esc(i.key)}">Add note</button></div>`}\n'
    '  </li>`;\n'
    '}\n'
    '\n'
    'VIEWS.rooms = () => `<button type="button" data-act="open-hh" data-slug="${esc(S.hh.slug)}" class="text-sm font-medium text-brand-700 hover:underline">← ${esc(S.hh.household)}</button>\n'
    '  <h1 class="mt-3 text-xl font-semibold">Rooms &amp; map</h1>\n'
    '  <p class="mt-1 text-sm text-slate-600">Measure Wi-Fi in more rooms or change where devices are, without a new scan. The latest report is updated when you save.</p>\n'
    '  <div class="mt-5 space-y-6">${walkPanel(S.w)}${placePanel(S.w, S.hh.devices)}</div>\n'
    '  <div class="mt-6 flex gap-3"><button type="button" class="${PRIMARY}" data-act="save-rooms" ${S.busy ? "disabled" : ""}>${S.busy ? spinner() + " Saving…" : "Save and update the report"}</button>\n'
    '    <button type="button" class="${SECOND}" data-act="open-hh" data-slug="${esc(S.hh.slug)}">Cancel</button></div>`;\n'
    '\n'
    '// --------------------------------------------------------- find this device\n'
    'function findStatus() {\n'
    '  const f = S.find, v = f.view || { state: "checking", checks: [], events: [], running: true };\n'
    '  const secs = (n) => n < 60 ? `${n} s` : `${Math.floor(n / 60)} min ${n % 60} s`;\n'
    '  const clock = (n) => `${Math.floor(n / 60)}:${String(n % 60).padStart(2, "0")}`;\n'
    '  let badge, say;\n'
    '  if (!v.running && v.state !== "checking") {\n'
    '    badge = pill("Paused", "bg-slate-100 text-slate-600 ring-slate-200");\n'
    '    say = `Stopped watching. <button type="button" class="font-medium text-brand-700 underline" data-act="find-restart">Start again</button>`;\n'
    '  } else if (v.state === "online") {\n'
    '    badge = `<span class="inline-flex items-center gap-2 rounded-full bg-emerald-50 px-3 py-1 text-sm font-semibold text-emerald-800 ring-1 ring-emerald-200"><span class="size-2.5 rounded-full bg-emerald-600"></span>Answering</span>`;\n'
    '    say = v.events.length ? "It\'s answering again. If that happened when you switched something back on, that\'s the one." : "It\'s on and answering. Now switch things off one at a time.";\n'
    '  } else if (v.state === "offline") {\n'
    '    badge = `<span class="inline-flex items-center gap-2 rounded-full bg-red-50 px-3 py-1 text-sm font-semibold text-critical ring-1 ring-red-200"><span class="size-2.5 rounded-full bg-critical"></span>Not answering for ${secs(v.for)}</span>`;\n'
    '    say = v.events.length ? "It went quiet. If you just switched something off, that\'s probably it: switch it back on to make sure it starts answering again (give it up to a minute)."\n'
    '      : "It isn\'t answering. It may already be off, unplugged or asleep. Phones and some battery gadgets go quiet on their own.";\n'
    '  } else {\n'
    '    badge = `<span class="inline-flex items-center gap-2 rounded-full bg-slate-100 px-3 py-1 text-sm font-semibold text-slate-700 ring-1 ring-slate-200">${spinner()}Checking…</span>`;\n'
    '    say = "Checking whether it\'s answering…";\n'
    '  }\n'
    '  const bars = v.checks.map((ok) => `<span class="h-6 w-1.5 flex-none rounded-sm ${ok ? "bg-emerald-600" : "bg-critical"}"></span>`).join("");\n'
    '  const ev = v.events.slice().reverse().map((e) => `<li><span class="tabular-nums text-slate-500">${clock(e.at)}</span> ${e.state === "offline" ? "stopped answering" : "answering again"}</li>`).join("");\n'
    '  return `<div class="flex flex-wrap items-center gap-3">${badge}<span class="text-xs text-slate-500">watching for ${clock(v.elapsed || 0)}</span></div>\n'
    '    <p class="mt-3 text-sm text-slate-700">${say}</p>\n'
    '    <div class="mt-3"><div class="flex h-6 items-end justify-end gap-0.5 overflow-hidden rounded bg-slate-50 px-1" aria-hidden="true">${bars}</div>\n'
    '      <p class="mt-1 flex flex-wrap gap-x-4 text-xs text-slate-500"><span>One bar per check, newest on the right:</span>\n'
    '        <span class="inline-flex items-center gap-1"><span class="size-2 rounded-sm bg-emerald-600"></span>answered</span>\n'
    '        <span class="inline-flex items-center gap-1"><span class="size-2 rounded-sm bg-critical"></span>no answer</span></p></div>\n'
    '    ${ev ? `<ul class="mt-3 space-y-0.5 text-sm">${ev}</ul>` : ""}`;\n'
    '}\n'
    '\n'
    'function renderFind() {\n'
    '  const m = document.getElementById("modal");\n'
    '  const f = S.find;\n'
    '  if (!f) { m.innerHTML = ""; return; }\n'
    '  m.innerHTML = `<div class="fixed inset-0 z-40 flex items-end justify-center bg-slate-900/40 p-4 sm:items-center" data-act="find-close-bg">\n'
    '    <div class="max-h-[92vh] w-full max-w-lg overflow-y-auto rounded-2xl bg-white p-6 shadow-xl" role="dialog" aria-modal="true" aria-labelledby="findtitle">\n'
    '      <div class="flex items-start justify-between gap-4">\n'
    '        <div class="min-w-0"><h2 id="findtitle" class="text-lg font-semibold">Find this device</h2>\n'
    '          <p class="truncate text-sm text-slate-500">${esc(f.label)} · <span class="font-mono">${esc(f.ip)}</span>${f.hint ? " · " + esc(f.hint) : ""}</p></div>\n'
    '        <button type="button" class="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700" data-act="find-close" aria-label="Close">✕</button>\n'
    '      </div>\n'
    '      <div id="findstatus" class="mt-5" aria-live="polite">${findStatus()}</div>\n'
    '      <details class="mt-4 rounded-lg bg-slate-50 p-3 text-sm ring-1 ring-slate-200"><summary class="font-medium text-slate-700">How it works</summary>\n'
    '        <ol class="mt-2 list-decimal space-y-1 pl-5 text-slate-600">\n'
    '          <li>Leave this window open; this computer checks the device every couple of seconds.</li>\n'
    '          <li>Switch off or unplug smart gadgets one at a time, waiting about 20 seconds after each.</li>\n'
    "          <li>When it says <b>Not answering</b> straight after one, that's it. Switch it back on to be sure.</li>\n"
    "          <li>Give it a name below, and the room it's in.</li></ol></details>\n"
    '      <div class="mt-5 grid gap-3 sm:grid-cols-2">\n'
    '        <div><label for="fname" class="${LABEL}">What is it?</label><input id="fname" class="${INPUT} mt-1.5" data-fd="name" value="${esc(f.name || "")}" placeholder="e.g. Kasa plug, lamp"></div>\n'
    '        <div><label for="froom" class="${LABEL}">Which room?</label><input id="froom" class="${INPUT} mt-1.5" list="roomlist" data-fd="room" value="${esc(f.room || "")}" placeholder="Optional"></div>\n'
    '      </div>\n'
    '      <div class="mt-5 flex flex-wrap gap-2">\n'
    '        <button type="button" class="${PRIMARY}" data-act="find-save" ${f.saving ? "disabled" : ""}>${f.saving ? spinner() + " Saving…" : "Save"}</button>\n'
    '        <button type="button" class="${SECOND}" data-act="find-close">Close</button></div>\n'
    '    </div></div>`;\n'
    '}\n'
    '\n'
    'async function findPoll() {\n'
    '  const f = S.find;\n'
    '  if (!f) return;\n'
    '  try {\n'
    '    f.view = await api("/api/find");\n'
    '    const box = document.getElementById("findstatus");\n'
    '    if (box) box.innerHTML = findStatus();\n'
    '  } catch (e) { /* keep trying; the program may be busy */ }\n'
    '  if (S.find === f && f.view && f.view.running !== false) f.timer = setTimeout(findPoll, 1000);\n'
    '}\n'
    '\n'
    'async function findOpen(ip, slug) {\n'
    '  const list = slug ? (S.hh && S.hh.unknown) || [] : (S.review && S.review.unknown) || [];\n'
    '  const d = list.find((x) => x.ip === ip) || { ip };\n'
    '  if (S.find) await findClose(true);\n'
    '  const store = slug ? null : S.w;\n'
    '  if (!document.getElementById("roomlist").options.length) fillRoomList({ rooms: [], layout: (S.hh && S.hh.room_layout) || {}, placed: {} });\n'
    '  S.find = { ip, slug: slug || null, key: d.key, label: d.category || "Device", hint: d.hint === "no clues" ? "" : d.hint,\n'
    '    name: store ? store.labels[ip] || "" : "", room: store && d.key ? store.placed[d.key] || "" : "", view: null };\n'
    '  renderFind();\n'
    '  S.find.view = await api("/api/find/start", { ip, slug: slug || undefined });\n'
    '  renderFind();\n'
    '  S.find.timer = setTimeout(findPoll, 1000);\n'
    '  const n = document.getElementById("fname"); if (n) n.focus();\n'
    '}\n'
    '\n'
    'async function findClose(quiet) {\n'
    '  const f = S.find;\n'
    '  if (!f) return;\n'
    '  clearTimeout(f.timer);\n'
    '  S.find = null;\n'
    '  renderFind();\n'
    '  try { await api("/api/find/stop", {}); } catch (e) { /* closed already */ }\n'
    '  if (!quiet) { const b = app.querySelector(`[data-act="find"][data-ip="${CSS.escape(f.ip)}"]`); if (b) b.focus(); }\n'
    '}\n'
    '\n'
    'document.addEventListener("input", (e) => { if (S.find && e.target.dataset.fd) S.find[e.target.dataset.fd] = e.target.value; });\n'
    'document.addEventListener("input", (e) => {\n'
    '  if (e.target.matches && e.target.matches("[data-rename-input]") && S.w && S.w.renaming) S.w.renaming.value = e.target.value;\n'
    '});\n'
    'document.addEventListener("keydown", (e) => {\n'
    '  if (!(e.target.matches && e.target.matches("[data-rename-input]")) || !S.w || !S.w.renaming) return;\n'
    '  if (e.key === "Enter") { e.preventDefault(); ACT["rename-save"](); }\n'
    '  else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); ACT["rename-cancel"](); }\n'
    '});\n'
    'document.addEventListener("keydown", (e) => { if (e.key === "Escape" && S.find) findClose(); });\n'
    'document.addEventListener("toggle", (e) => { const k = e.target.dataset && e.target.dataset.remember; if (k) S[k] = e.target.open; }, true);\n'
    '\n'
    '// ------------------------------------------------------------------ actions\n'
    'function newForm(prefill) {\n'
    '  const d = (S.st && S.st.defaults) || {};\n'
    '  S.form = Object.assign({ household: "", auditor: d.auditor || "", floors: 1, basement: false, exposure: !d.offline, dns: !d.offline,\n'
    '    offline: !!d.offline, network: d.network || "", recheck_months: "", permission: false, advOpen: !!(d.network || d.offline) }, prefill || {});\n'
    '}\n'
    '\n'
    'function fillRoomList(w) {\n'
    '  const names = new Set([...w.rooms.map((r) => r.room), ...Object.values(w.layout || {}).map((p) => p.name),\n'
    '    ...Object.values(w.placed || {}).filter(Boolean), ...COMMON_ROOMS]);\n'
    '  document.getElementById("roomlist").innerHTML = [...names].map((n) => `<option value="${esc(n)}">`).join("");\n'
    '}\n'
    '\n'
    'function walkStore(house, layout, devices) {\n'
    '  const placed = {};\n'
    '  devices.forEach((d) => { if (d.guess) placed[d.key] = d.guess; });\n'
    '  const w = { house: house ? { floors: house.floors || 1, basement: !!house.basement } : { floors: 1, basement: false },\n'
    '    layout: layout || {}, rooms: [], placed, sel: null, roomName: "", measuring: false, renames: [], renaming: null };\n'
    '  fillRoomList(w);\n'
    '  return w;\n'
    '}\n'
    '\n'
    'async function refreshState() { S.st = await api("/api/state"); document.getElementById("ver").textContent = " · v" + S.st.version; }\n'
    '\n'
    'async function openHousehold(slug, banner) {\n'
    '  S.hh = await api("/api/household/" + encodeURIComponent(slug));\n'
    '  S.banner = banner || null;\n'
    '  go("household");\n'
    '}\n'
    '\n'
    'async function startWizard() {\n'
    '  S.review = await api("/api/review");\n'
    '  const r = S.review;\n'
    '  const answers = {};\n'
    '  r.questions.forEach((q) => { if (q.prev !== "unset") answers[q.key] = q.prev; });\n'
    '  S.w = Object.assign(walkStore(r.house, r.room_layout, r.devices), { step: wizSteps()[0][0], labels: {}, brand: r.router_hint || "", answers, guest: r.guest_test || null });\n'
    '  document.getElementById("brandlist").innerHTML = r.brands.map((b) => `<option value="${esc(b)}">`).join("");\n'
    '  go("wizard");\n'
    '}\n'
    '\n'
    'function pollJob(kind, onDone) {\n'
    '  S.jobKind = kind; S.job = { state: "running", log: [] };\n'
    '  const t0 = Date.now();\n'
    '  go("job");\n'
    '  const tick = async () => {\n'
    '    let j;\n'
    '    try { j = await api("/api/job"); } catch (e) { toast(e.message, "error"); setTimeout(tick, 3000); return; }\n'
    '    S.job = j;\n'
    '    if (j.state === "running") {\n'
    '      const pre = document.getElementById("joblog");\n'
    '      if (pre && S.view === "job") {\n'
    '        const near = pre.scrollTop + pre.clientHeight >= pre.scrollHeight - 30;\n'
    '        pre.textContent = j.log.join("\\n");\n'
    '        if (near) pre.scrollTop = pre.scrollHeight;\n'
    '        const line = app.querySelector("h1 + p");\n'
    '        if (line && j.log.length) line.textContent = j.log[j.log.length - 1];\n'
    '        const el = document.getElementById("elapsed");\n'
    '        if (el) { const s = Math.round((Date.now() - t0) / 1000); el.textContent = `Running for ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; }\n'
    '      }\n'
    '      setTimeout(tick, 1000);\n'
    '    } else if (j.state === "done") {\n'
    '      Promise.resolve().then(() => onDone(j.result)).catch((er) => toast(er.message, "error"));\n'
    '    } else {\n'
    '      render();\n'
    '    }\n'
    '  };\n'
    '  setTimeout(tick, 600);\n'
    '}\n'
    '\n'
    'function setPath(el) {\n'
    '  const v = el.type === "checkbox" ? el.checked : el.value;\n'
    '  if (el.dataset.f !== undefined) S.form[el.dataset.f] = v;\n'
    '  else if (el.dataset.w !== undefined) S.w[el.dataset.w] = v;\n'
    '  else if (el.dataset.g !== undefined) S.w[el.dataset.g][el.dataset.k] = v;\n'
    '}\n'
    '\n'
    'document.addEventListener("input", (e) => {\n'
    '  const el = e.target;\n'
    '  if (el.dataset.f !== undefined || el.dataset.w !== undefined || el.dataset.g !== undefined) setPath(el);\n'
    '  if (el.dataset.actInput === "roomname" && S.w) {  // a room measured before keeps its spot\n'
    '    const p = (S.w.layout || {})[el.value.trim().toLowerCase()];\n'
    '    if (p && floorsOf(S.w.house).includes(p.floor)) {\n'
    '      S.w.sel = { floor: p.floor, row: p.row, col: p.col };\n'
    '      const hint = el.closest(".space-y-4").querySelector("p");\n'
    '      if (hint) hint.innerHTML = `Spot: <b class="font-medium">${esc(spotText(S.w.sel, S.w.house))}</b> (from last time)`;\n'
    '    }\n'
    '  }\n'
    '});\n'
    'document.addEventListener("change", (e) => {\n'
    '  const el = e.target;\n'
    '  if (el.dataset.f === "offline") { S.form.exposure = S.form.dns = !el.checked; render(); }\n'
    '  if (el.dataset.actChange === "wbase") {\n'
    '    S.w.house.basement = el.checked;\n'
    '    if (!el.checked && S.w.sel && S.w.sel.floor === "B") S.w.sel = null;\n'
    '    render();\n'
    '  }\n'
    '});\n'
    'document.addEventListener("toggle", (e) => { if (e.target.tagName === "DETAILS" && S.form && S.view === "setup") S.form.advOpen = e.target.open; }, true);\n'
    '\n'
    'document.addEventListener("submit", async (e) => {\n'
    '  const form = e.target.closest("[data-act-submit]");\n'
    '  if (!form) return;\n'
    '  e.preventDefault();\n'
    '  const act = form.dataset.actSubmit;\n'
    '  if (act === "start") {\n'
    '    const f = S.form;\n'
    '    if (!f.household.trim()) { toast("Give the home a name, e.g. \'The Smiths\'.", "error"); return; }\n'
    '    if (!f.permission) { toast("Tick the box to confirm this is your network or that its owner has agreed.", "error"); return; }\n'
    '    try {\n'
    '      await api("/api/scan", { household: f.household, auditor: f.auditor, house: { floors: f.floors, basement: f.basement },\n'
    '        exposure: f.exposure && !f.offline, dns: f.dns && !f.offline, offline: f.offline, network: f.network,\n'
    '        recheck_months: f.recheck_months ? Number(f.recheck_months) : null, permission: true });\n'
    '      pollJob("scan", () => startWizard().catch((er) => toast(er.message, "error")));\n'
    '    } catch (er) { toast(er.message, "error"); }\n'
    '  } else if (act === "track") {\n'
    '    const note = form.querySelector("textarea").value.trim();\n'
    '    if (S.edit.action === "a" && !note) { toast("Say why it\'s being left as is.", "error"); return; }\n'
    '    if (S.edit.action === "n" && !note) { S.edit = null; render(); return; }\n'
    '    await track(S.edit.key, S.edit.action, note);\n'
    '  }\n'
    '});\n'
    '\n'
    'async function track(key, action, note) {\n'
    '  try {\n'
    '    S.hh = await api(`/api/household/${encodeURIComponent(S.hh.slug)}/track`, { key, action, note });\n'
    '    S.edit = null; S.banner = null;\n'
    '    render();\n'
    '    toast({ d: "Marked done. The report is updated.", a: "Saved as left as is.", r: "Reopened.", n: "Note added." }[action]);\n'
    '  } catch (er) { toast(er.message, "error"); }\n'
    '}\n'
    '\n'
    'const ACT = {\n'
    '  async home() { if (S.view === "wizard" && !confirm("Leave this check-up? You can come back to it until the program is closed.")) return; S.banner = null; await refreshState(); go("home"); },\n'
    '  async quit() {\n'
    '    if (!confirm("Close the check-up program? Everything is saved.")) return;\n'
    '    try { await api("/api/quit", {}); } catch (e) { /* already closed */ }\n'
    '    go("closed");\n'
    '  },\n'
    '  setup() { newForm(); go("setup"); },\n'
    '  "setup-again"() { go("setup"); },\n'
    '  async again(el) {\n'
    '    const h = (S.st.households || []).find((x) => x.slug === el.dataset.slug) || (S.hh && { household: S.hh.household });\n'
    '    let house = null;\n'
    '    try { house = (S.hh && S.hh.slug === el.dataset.slug ? S.hh : await api("/api/household/" + encodeURIComponent(el.dataset.slug))).house; } catch (e) { /* new layout */ }\n'
    '    newForm({ household: h ? h.household : "", floors: (house && house.floors) || 1, basement: !!(house && house.basement) });\n'
    '    go("setup");\n'
    '  },\n'
    '  floors(el) { S.form.floors = Number(el.dataset.n); render(); },\n'
    '  async "open-hh"(el) { try { await openHousehold(el.dataset.slug); } catch (e) { toast(e.message, "error"); } },\n'
    '  step(el) { S.w.step = el.dataset.step; go("wizard"); },\n'
    '  next() { const s = wizSteps(); const i = s.findIndex((x) => x[0] === S.w.step); S.w.step = s[Math.min(s.length - 1, i + 1)][0]; go("wizard"); },\n'
    '  prev() { const s = wizSteps(); const i = s.findIndex((x) => x[0] === S.w.step); S.w.step = s[Math.max(0, i - 1)][0]; go("wizard"); },\n'
    '  wizard() { go(S.review ? "wizard" : "home"); },\n'
    '  async "cancel-scan"() {\n'
    '    if (!confirm("Cancel this check-up? Nothing from this scan will be saved.")) return;\n'
    '    await api("/api/cancel", {}); S.review = null; await refreshState(); go("home");\n'
    '  },\n'
    '  ans(el) { const v = el.dataset.v; S.w.answers[el.dataset.k] = v === "true" ? true : v === "false" ? false : null; render(); },\n'
    '  wfloors(el) {\n'
    '    S.w.house.floors = Number(el.dataset.n);\n'
    '    if (S.w.sel && S.w.sel.floor !== "B" && Number(S.w.sel.floor) > S.w.house.floors) S.w.sel = null;\n'
    '    render();\n'
    '  },\n'
    '  cell(el) {\n'
    "    if (dragMoved) return;  // the click that ends a drag isn't a selection\n"
    '    if (S.w.renaming) S.w.renaming = null;\n'
    '    const s = { floor: el.dataset.f, row: Number(el.dataset.r), col: Number(el.dataset.c) };\n'
    '    const same = S.w.sel && S.w.sel.floor === s.floor && S.w.sel.row === s.row && S.w.sel.col === s.col;\n'
    '    S.w.sel = same ? null : s;\n'
    '    render();\n'
    '  },\n'
    '  async measure() {\n'
    '    const w = S.w;\n'
    '    const name = (w.roomName || "").trim();\n'
    '    if (!name) { toast("Type the room\'s name first.", "error"); document.getElementById("roomname").focus(); return; }\n'
    '    w.measuring = true; render();\n'
    '    try {\n'
    '      const r = await api("/api/measure", Object.assign({ room: name }, w.sel || {}));\n'
    '      w.rooms = w.rooms.filter((x) => x.room.toLowerCase() !== r.room.toLowerCase()).concat([r]);\n'
    '      if (w.sel) w.layout[r.room.toLowerCase()] = { name: r.room, floor: w.sel.floor, row: w.sel.row, col: w.sel.col };\n'
    '      w.roomName = ""; w.sel = null;\n'
    '      fillRoomList(w);\n'
    '      toast(`${r.room}: ${r.dbm != null ? r.dbm + " dBm, " + r.word : "signal unreadable"}`);\n'
    '    } catch (e) { toast(e.message, "error"); }\n'
    '    w.measuring = false; render();\n'
    '    const inp = document.getElementById("roomname"); if (inp) inp.focus();\n'
    '  },\n'
    '  "rename-room"(el) {\n'
    '    S.w.renaming = { key: el.dataset.room.toLowerCase(), name: el.dataset.room, value: el.dataset.room };\n'
    '    render();\n'
    '    focusRename();\n'
    '  },\n'
    '  "rename-save"() {\n'
    '    const w = S.w, r = w && w.renaming;\n'
    '    if (!r) return;\n'
    '    const inp = renameInput();\n'
    '    if (renameRoom(w, r.name, inp ? inp.value : r.value)) { w.renaming = null; render(); }\n'
    '    else focusRename();\n'
    '  },\n'
    '  "rename-cancel"() { if (S.w) { S.w.renaming = null; render(); } },\n'
    '  "rm-room"(el) { S.w.rooms.splice(Number(el.dataset.n), 1); render(); },\n'
    '  async guest() {\n'
    '    try { await api("/api/guest", {}); } catch (e) { toast(e.message, "error"); return; }\n'
    '    pollJob("guest", (res) => { S.w.guest = res; go("wizard"); });\n'
    '  },\n'
    '  async finish() {\n'
    '    const w = S.w;\n'
    '    try {\n'
    '      await api("/api/finish", { labels: w.labels, router_brand: w.brand, house: w.house, rooms: w.rooms, device_rooms: w.placed, answers: w.answers,\n'
    '        layout: layoutPayload(w), renames: w.renames || [] });\n'
    '    } catch (e) { toast(e.message, "error"); return; }\n'
    '    pollJob("finish", async (res) => {\n'
    '      S.review = null;\n'
    '      await refreshState();\n'
    '      const c = res.current || {};\n'
    '      await openHousehold(res.slug, `Check-up saved. Grade ${c.grade || "?"} (${c.score ?? "?"}/100). The report, fridge sheet and calendar reminder are ready below.`);\n'
    '    });\n'
    '  },\n'
    '  edit(el) { S.edit = { key: el.dataset.key, action: el.dataset.action }; render(); },\n'
    '  share() { S.shareOpen = !S.shareOpen; render(); },\n'
    '  find(el) { return findOpen(el.dataset.ip, el.dataset.slug); },\n'
    '  "find-close"() { return findClose(); },\n'
    '  "find-close-bg"(el, e) { if (e.target === el) return findClose(); },\n'
    '  async "find-restart"() { const f = S.find; f.view = await api("/api/find/start", { ip: f.ip, slug: f.slug || undefined }); renderFind(); f.timer = setTimeout(findPoll, 1000); },\n'
    '  async "find-save"() {\n'
    '    const f = S.find, name = (f.name || "").trim(), room = (f.room || "").trim();\n'
    '    if (!name && !room) { toast("Type what it is, or which room it\'s in.", "error"); return; }\n'
    '    if (!f.slug) {  // during a check-up: goes in with the rest of the answers\n'
    '      if (name) S.w.labels[f.ip] = name;\n'
    '      if (room && f.key) S.w.placed[f.key] = room;\n'
    '      await findClose(true); render(); toast("Saved. It goes into the report when you finish.");\n'
    '      return;\n'
    '    }\n'
    '    f.saving = true; renderFind();\n'
    '    try {\n'
    '      S.hh = await api(`/api/household/${encodeURIComponent(f.slug)}/device`, { ip: f.ip, label: name, room });\n'
    '      await findClose(true); render(); toast("Saved. The report is updated.");\n'
    '    } catch (e) { f.saving = false; renderFind(); toast(e.message, "error"); }\n'
    '  },\n'
    '  "edit-cancel"() { S.edit = null; render(); },\n'
    '  reopen(el) { track(el.dataset.key, "r", ""); },\n'
    '  rooms() {\n'
    '    const h = S.hh;\n'
    '    S.w = walkStore(h.house, h.room_layout, h.devices);\n'
    '    go("rooms");\n'
    '  },\n'
    '  async "save-rooms"() {\n'
    '    S.busy = true; render();\n'
    '    try {\n'
    '      S.hh = await api(`/api/household/${encodeURIComponent(S.hh.slug)}/rooms`, { rooms: S.w.rooms, device_rooms: S.w.placed, house: S.w.house, layout: layoutPayload(S.w), renames: S.w.renames || [] });\n'
    '      S.busy = false; S.banner = "Rooms saved. The report\'s home map is updated."; go("household");\n'
    '    } catch (e) { S.busy = false; render(); toast(e.message, "error"); }\n'
    '  },\n'
    '};\n'
    '\n'
    'document.addEventListener("click", (e) => {\n'
    '  const el = e.target.closest("[data-act]");\n'
    '  if (!el || el.disabled) return;\n'
    '  if (el.dataset.act === "find-close-bg" && e.target !== el) return;  // a click inside the pop-up, not on the backdrop\n'
    '  const fn = ACT[el.dataset.act];\n'
    '  if (!fn) return;\n'
    '  if (dragMoved && el.dataset.act === "cell") { dragMoved = false; return; }\n'
    '  e.preventDefault();\n'
    '  Promise.resolve(fn(el, e)).catch((er) => toast(er.message, "error"));\n'
    '});\n'
    '\n'
    '(async function boot() {\n'
    '  try {\n'
    '    await refreshState();\n'
    '    if (S.st.job && S.st.job.state === "running") {\n'
    '      pollJob(S.st.job.kind, S.st.job.kind === "scan" ? () => startWizard() : () => refreshState().then(() => go("home")));\n'
    '    } else if (S.st.scan_ready) {\n'
    '      await startWizard();\n'
    '    } else {\n'
    '      go("home");\n'
    '    }\n'
    '  } catch (e) {\n'
    '    app.innerHTML = `<div class="${CARD} mx-auto max-w-lg"><h1 class="text-lg font-semibold text-critical">Can\'t reach the check-up program</h1><p class="mt-2 text-sm text-slate-600">${esc(e.message)}</p></div>`;\n'
    '  }\n'
    '})();\n'
    '</script>\n'
    '</body>\n'
    '</html>\n'
])
