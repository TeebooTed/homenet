#!/usr/bin/env python3
"""
homenet.py - Homenet, a friendly home network check-up with a focus on smart devices.
A project of nDessk.

Run this from a laptop connected to the household's Wi-Fi, WITH THE OWNER'S
PERMISSION. It maps the devices on the local network, works out what each one
is (camera, smart plug, TV, speaker, printer ...), grades how risky each smart
device is, checks the router and Wi-Fi settings it can see, asks a few
questions about things software can't detect, and writes a plain-English HTML
report with a tiered to-do list.

It is deliberately non-intrusive. It reads the computer's own settings,
listens to the discovery messages devices already broadcast (mDNS/Bonjour,
UPnP, ONVIF), checks a short list of ports, and reads landing pages. A few
checks ask a device whether it needs a password: a camera video stream (RTSP),
MQTT and a Shelly status page. It never guesses passwords, never changes
settings, never exploits anything, and never touches anything outside the
local subnet.

Standard library only. Python 3.8+.

    homenet --household "The Smiths"
    homenet --household "Mom & Dad" --no-interview
    homenet --rerender network-data-the-smiths-20261219-1900.json
"""
import argparse
import collections
import concurrent.futures as cf
import csv
import datetime as dt
import html
import ipaddress
import json
import os
import pathlib
import platform
import random
import re
import socket
import ssl
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

# nDessk square logo (blue tile, white expand arrows), embedded so every report is one self-contained file.
LOGO_SVG_B64 = "PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAxMDAgMTAwIj48cmVjdCB3aWR0aD0iMTAwIiBoZWlnaHQ9IjEwMCIgcng9IjIyIiBmaWxsPSIjMmY2ZmVkIi8+PHBhdGggZmlsbD0iI2ZmZiIgZD0iTTg0IDE2VjY0TDM2IDE2WiBNMTYgODRWMzZMNjQgODRaIi8+PGxpbmUgeDE9IjM1LjIiIHkxPSI2NC44IiB4Mj0iNjQuOCIgeTI9IjM1LjIiIHN0cm9rZT0iI2ZmZiIgc3Ryb2tlLXdpZHRoPSIyMCIvPjwvc3ZnPg=="
LOGO_PNG_B64 = "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAHw0lEQVR42uWbbYhcVxnH/89zz713Zl8y241i+0FpoYqGmuxSUkwUksYmwQYEu8w2ak1bk6KozQsV/CLurhWRYkl2U8SXRtLYYrqjIJRS8tpIUyotks2GVoitLYhUxV12sjs7M/fecx4/3Lnr7Lg7uzt7Z2d2e+B+GWZnz/93zvN6zyHMNfqEMQABSAChTY8VtsH4eyD6cxC5XcR0EJFCEw0RCYh4AqC3wdZlsP3i1ScTf4w0oA+EATKVf0eVH6TTYmUypAFg05HsAwAfJJjNrJIQ45ceA0DQXINAzCC2QWzDBHkI+A3ADF09mnq2UtucANLDYmV6SXcd/PvHYaV+zk7bDtFFGD8HATQJCAQCiNCUQwQCEYIQYLHdBrIcGG/qInT2myNDH/1rpPH/AER07vj2P3eqRPtpZqczKGYDAhhEjNU4RIwARrkpZXRxXHtT91976ubz5TuBSktvIdOrN37n/R3stL8EiGOCYtBsdr4c/8DKVQB7xrvxhdGnbrkYaabI4X36cPY2i/jPIOowQVETkYU1NEREs3ItiExomb7z2rGPvIs+EPch9GdsgpNsJztKK7+mxAMAEVkmKAZsJzvIqJPo66f0W5nQmW08NHG/nUid9vNja2bbVzMHO7le+YXxvaOD65+ndFqs67eMvc5OW7fxcwZArKvPDYgXEsaD+YZmu5WNN3XlE++vv4u6Hh3fBmVdEuNLnOGNKJxErigrDoEJcG2qug+IbUJQ3K6E5D5WSRjPNxTT6jMBeU/w4I4k7r3TQa4gsFbAq4gBiIHr/9D48e9ycG2acycIYFglLaO9+5RAtsL4KCU5caUjcBTh968VsO0OG1s+aa/oDmhxCcaEMX4uSyABwfgQ0FYG4TYxPuKTH/5TZiBfBB4avIEzVzwAgBcAxtTvCUq/P12UBbNmMT4AupUhSIW5fbzpbbgLQls8cmIS50Y8OAowEsKp60MLeygJt0iKw7BXn8LGCKAYUBbh0NMhBGUBgW6KgAgC7Lrn+JUQzjYVBGBFipxyCIebDMKKVXmzdsKvJnH2SnNAWNEyN4Jgq9AczkQQzAcEQDkER4XmcOaKB8Xh5x8IABEEqwThyIlJ/OFPRTA1BsKiAXDMjTABoCwg7wHjU9LcJkCl3F6beCBEvzGREzz+lVZ8/Z5EmCBRkwIQAR76fBIJm+AHy5toJP7GtKD/y614YHsC2jRG/KIAMIW5dc8WF0f3t8HXgqDGCVeK/1pJvNXAlisv1v7/c8Pgs5+ycfyRdgQ1QGhG8UtygsoKvfSubgeDS4QQic9OC/r2huKDJhC/5DDIFJa0OzctHsKsld/bin13h+JVk7xpWPI0FIfp685NDgYPVIdQLv4HyxRvTH3yhJrWIcrhd3bND6FS/IPLES//q/PjhlDzRqwGIU7xUYg8cT6PF14PM0ZtmgDAfBCiCWdjEm8xcOrlAn40PI3vnZrCuREPFsdXRS7bFZVDOHagHb4WjE+FDm854qMo8czLBfSfzqGzjWDXobMUiy+OStpdXQ5+sq8N3+9twb67wzhfq3hVEv/D0zmkWmimgIq7vRZbMIpK2i/e5WL/PcmZCS9X/LoWmknH69FjjDUaR17a1JgqVxM/Z2fp6Umcu7o8CLGnI0xhyKpV/Kkq4udrr81AME0AoJZRLr5/AfHVIETvHVYVgMhR/uZSAQMlh7eQ+PkgnB3xwLQ0c+BGi7dK4vt/u7iVrwbh4C8n8epffHxoHS96J6jVLL4SgrEIR05MoWerG74glSbdAVGIfDYG8eW/aSug4AtOXsgvunWnGiGeCfj1+QIeH87hprbwHb7EUORIlCw5tGgTaJgPuKmNkLBDU4izHRglTE3rBKNk6UufcXHsQDs8X5q7KVovCIEBdneHBZQXNA5Cw0wg6izt7g5LaS+ovdu8KgGUl9K7ShD8BkBoeCY4C8Ij7ct677AqAcyC0OVg6EBt7x1qBiCAH28giq+9Vl8IBAF8hiBLzAvmYVGdX89n5r1Dl4Oj+9tR9AVeUI/rGSLEDAiyDMK7xDYg1Y+KtbgEZkCp+h5xc0q56e5uBycPrkPSxcyhx/j0Q4htAHhPQfAq2N4slBea87vhxEb+FmC6KDPHUeteLGmgNUHo2ZLAMxfzSDgU22k+IQjYBlC4TF2P/nsblLvgYemiLyt+gsMI0OrSzMHreE1AQRtvO6WHxbp+eewNdtq6qh2XJ2qMq6wD9FnH5TnTS1pAT5DlkMj8nKMiY6Wf+N2fCFkOCdETmQxpTqeHrdGhzud1fvwVlUgpEQmwRoeIBCqRUkF+/JXRwc5hpIctzmxICwAEoh7Wfj7LylUiRq898UazcpX281kt6mEAwIa0MAbIIJ3hN493vGN0sQdgj1XCWks7Ibw2l7AA8oye7nnzeMc7SGcYA2TCgJbp1em0WNeGPnxBe5N7AB5TbskcRMxqXnYRCZSbUgCN6cLUvdeGbr6QTouFTG/ZxcnSiG5UbvjWv2533OQvVv/V2dbS1dncRa848Y23fvaxtyvvD1e/PH148qsgHCLIZlIJwPgQE0BExx2YY0jtCUQWiBXANiS6PC168Oqxjucqtc0LAEDF9fk+3vjYd7eTkT0QswVibgWkE4DbZMtfBGgcxO+B+DVhenH0yZ9eAgZMtevz/wXn2A6xtvAS1wAAAABJRU5ErkJggg=="
FAVICON = "<link rel='icon' type='image/svg+xml' href='data:image/svg+xml;base64," + LOGO_SVG_B64 + "'>"
BRAND_CSS = (".brand{display:flex;align-items:center;gap:.8rem;margin-bottom:.4rem}.brand img{width:52px;height:52px;flex:none}"             ".brand h1{margin:0}.brand .by{font-size:13px;color:#667085;margin-top:.1rem}"             "@media print{.brand img{-webkit-print-color-adjust:exact;print-color-adjust:exact}}")


def brand_header(title, tagline="Home network check-up"):
    """Homenet title with the nDessk square logo, used at the top of every page."""
    return (f"<div class='brand'><img src='data:image/png;base64,{LOGO_PNG_B64}' alt='nDessk logo' width='52' height='52'>"
            f"<div><h1>{html.escape(title)}</h1><div class='by'>{html.escape(tagline)} · a project of nDessk</div></div></div>")


VERSION = "3.3.1"
SYSTEM = platform.system()  # 'Linux', 'Darwin', 'Windows'

# Ports worth knowing about on a home network, and why.
PORTS = {
    21: ("FTP", "high", "Unencrypted file transfer; passwords travel in plain text."),
    22: ("SSH", "info", "Remote shell. Fine on a computer you manage; odd on a gadget."),
    23: ("Telnet", "critical", "Unencrypted remote login. Common malware entry point on IoT devices."),
    25: ("SMTP", "medium", "Mail server. Unusual on a home device."),
    53: ("DNS", "info", "DNS service (normal on the router)."),
    80: ("HTTP", "info", "Web interface without encryption."),
    139: ("NetBIOS", "medium", "Old Windows file-sharing protocol."),
    443: ("HTTPS", "info", "Encrypted web interface."),
    445: ("SMB", "medium", "Windows/NAS file sharing. Make sure shares need a password."),
    515: ("LPD", "low", "Printer service."),
    548: ("AFP", "low", "Apple file sharing (legacy)."),
    554: ("RTSP", "high", "Camera video stream. Often viewable without a password."),
    631: ("IPP", "low", "Printer service."),
    1883: ("MQTT", "high", "Smart-home messaging, often with no authentication."),
    1900: ("UPnP", "low", "Device discovery service."),
    2323: ("Telnet-alt", "critical", "Alternate Telnet port used by many IoT devices."),
    3306: ("MySQL", "high", "Database exposed on the network."),
    3389: ("RDP", "high", "Windows Remote Desktop. Frequent ransomware target."),
    5000: ("UPnP/NAS web", "low", "Often a NAS or UPnP control page."),
    5432: ("PostgreSQL", "high", "Database exposed on the network."),
    5900: ("VNC", "high", "Remote screen control; often weakly protected."),
    7547: ("TR-069", "high", "ISP remote management. Historically exploited at scale."),
    8080: ("HTTP-alt", "info", "Alternate web interface."),
    8443: ("HTTPS-alt", "info", "Alternate encrypted web interface."),
    8554: ("RTSP-alt", "high", "Camera video stream (alt port)."),
    9100: ("JetDirect", "low", "Raw printing port."),
    32400: ("Plex", "info", "Plex media server."),
    49152: ("UPnP-ctl", "low", "UPnP control port."),
    # --- smart-home / IoT specific ---
    1080: ("SOCKS proxy", "high", "An open proxy. Unexpected on a home gadget; some malware turns devices "
           "into proxies that rent out your internet connection."),
    1400: ("Sonos", "info", "Sonos speaker control."),
    3074: ("Xbox", "info", "Game console networking."),
    4070: ("Spotify Connect", "info", "Speaker/casting service."),
    5357: ("WSD", "info", "Windows/printer discovery service."),
    5555: ("Android ADB", "critical", "Android debugging port. Gives full control of the device with no "
           "password; worms scan home networks for it."),
    6466: ("Android TV remote", "info", "Android/Google TV remote-control service."),
    6668: ("Tuya", "low", "Tuya smart-home local control protocol."),
    7000: ("AirPlay", "info", "AirPlay receiver."),
    8000: ("Camera SDK/HTTP", "low", "Often a camera/NVR control port (e.g. Hikvision) or a web server."),
    8008: ("Google Cast", "info", "Chromecast / Google Cast."),
    8009: ("Google Cast", "info", "Chromecast / Google Cast."),
    8060: ("Roku ECP", "low", "Roku's remote-control API; anyone on the Wi-Fi can control the TV."),
    8123: ("Home Assistant", "info", "Home Assistant smart-home hub."),
    8883: ("MQTT-TLS", "info", "Encrypted smart-home messaging."),
    8899: ("ONVIF", "low", "Camera control (ONVIF)."),
    9295: ("PlayStation", "info", "PlayStation Remote Play."),
    9999: ("Kasa", "medium", "TP-Link Kasa legacy control port: anyone on the Wi-Fi can switch the device "
           "without a password."),
    34567: ("XMeye DVR", "high", "Control port of Xiongmai 'XMeye' cameras/DVRs, a family heavily abused "
            "by the Mirai botnet."),
    37777: ("Dahua DVR", "high", "Dahua camera/recorder protocol; older firmware has known "
            "authentication-bypass flaws."),
    55443: ("Yeelight", "low", "Yeelight bulb LAN control (no password)."),
    62078: ("Apple sync", "info", "iPhone/iPad sync service."),
}

def port_info(p):
    return PORTS.get(int(p), (f"port {p}", "info", "An uncommon service."))


TIERS = [
    ("critical", "Do this now", "Real, current risk. Fix today."),
    ("high", "Do this week", "Meaningful risk; worth an evening this week."),
    ("medium", "Do this month", "Worth doing; lowers risk noticeably."),
    ("low", "Good hygiene", "Nice to have when you get a chance."),
]
TIER_ORDER = {t[0]: i for i, t in enumerate(TIERS)}


# --------------------------------------------------------------- helpers
if SYSTEM != "Windows":  # some distributions keep ip/iw in sbin, which isn't on a normal user's PATH
    _path = os.environ.get("PATH", "").split(os.pathsep)
    os.environ["PATH"] = os.pathsep.join(_path + [d for d in ("/usr/sbin", "/sbin") if d not in _path])


def run(cmd, timeout=10):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                             errors="replace")
        return out.stdout + out.stderr
    except Exception:
        return ""


LOG_LISTENERS = []  # the GUI listens here to show progress


def log(msg):
    print(f"  {msg}", file=sys.stderr, flush=True)
    for fn in LOG_LISTENERS:
        try:
            fn(msg)
        except Exception:
            pass


# --------------------------------------------------------- network basics
def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))  # TEST-NET; no packet is actually sent
        return s.getsockname()[0]
    finally:
        s.close()


def gateway_and_prefix(ip):
    gw, prefix = None, None
    if SYSTEM == "Linux":
        m = re.search(r"default via (\S+)", run(["ip", "route"]))
        gw = m.group(1) if m else None
        m = re.search(re.escape(ip) + r"/(\d+)", run(["ip", "-4", "addr"]))
        prefix = int(m.group(1)) if m else None
    elif SYSTEM == "Darwin":
        m = re.search(r"gateway: (\S+)", run(["route", "-n", "get", "default"]))
        gw = m.group(1) if m else None
        m = re.search(re.escape(ip) + r" netmask (0x[0-9a-f]+)", run(["ifconfig"]))
        if m:
            prefix = bin(int(m.group(1), 16)).count("1")
    elif SYSTEM == "Windows":
        out = run(["ipconfig"])
        block = out.split(ip, 1)[1] if ip in out else ""
        m = re.search(r"Subnet Mask[ .]*: (\S+)", block)
        if m:
            prefix = ipaddress.IPv4Network(f"0.0.0.0/{m.group(1)}").prefixlen
        m = re.search(r"Default Gateway[ .]*:[^\d]*(\d+\.\d+\.\d+\.\d+)", block)
        gw = m.group(1) if m else None
    return gw, prefix or 24


def dns_servers():
    servers = []
    if SYSTEM == "Windows":
        out = run(["ipconfig", "/all"])
        for m in re.finditer(r"DNS Servers[ .]*: (\S+)((?:\s+\d+\.\d+\.\d+\.\d+)*)", out):
            servers.append(m.group(1))
            servers += m.group(2).split()
    elif SYSTEM == "Darwin":
        servers = re.findall(r"nameserver\[\d+\] : (\S+)", run(["scutil", "--dns"]))
    else:
        out = run(["resolvectl", "dns"]) if run(["which", "resolvectl"]) else ""
        servers = re.findall(r"(\d+\.\d+\.\d+\.\d+)", out)
        if not servers and os.path.exists("/etc/resolv.conf"):
            with open("/etc/resolv.conf") as f:
                servers = re.findall(r"^nameserver\s+(\S+)", f.read(), re.M)
    return list(dict.fromkeys(s for s in servers if ":" not in s))


KNOWN_DNS = {
    "1.1.1.1": "Cloudflare", "1.0.0.1": "Cloudflare",
    "1.1.1.2": "Cloudflare (malware blocking)", "1.1.1.3": "Cloudflare for Families",
    "8.8.8.8": "Google", "8.8.4.4": "Google",
    "9.9.9.9": "Quad9 (malware blocking)", "149.112.112.112": "Quad9 (malware blocking)",
    "208.67.222.222": "Cisco OpenDNS", "208.67.220.220": "Cisco OpenDNS",
    "208.67.222.123": "OpenDNS FamilyShield", "94.140.14.14": "AdGuard",
}
FILTERING_DNS = {"1.1.1.2", "1.1.1.3", "9.9.9.9", "149.112.112.112",
                 "208.67.222.123", "94.140.14.14"}


# ---------------------------------------------------------------- Wi-Fi
def wifi_info():
    info = {"ssid": None, "security": None, "band": None, "channel": None, "raw": ""}
    if SYSTEM == "Windows":
        out = run(["netsh", "wlan", "show", "interfaces"])
        info["raw"] = out
        g = lambda k: (re.search(rf"^\s*{k}\s*:\s*(.+)$", out, re.M) or [None, None])[1]
        info["ssid"], info["security"] = g("SSID"), g("Authentication")
        info["band"], info["channel"] = g("Band") or g("Radio type"), g("Channel")
    elif SYSTEM == "Darwin":
        out = run(["system_profiler", "SPAirPortDataType"], timeout=30)
        info["raw"] = out
        cur = out.split("Current Network Information:", 1)
        if len(cur) == 2:
            body = cur[1]
            m = re.search(r"^\s+(.+?):\s*$", body, re.M)
            info["ssid"] = m.group(1).strip() if m else None
            for key, field in (("Security", "security"), ("Channel", "channel")):
                m = re.search(rf"{key}:\s*(.+)", body)
                info[field] = m.group(1).strip() if m else None
            if info["channel"]:
                m = re.search(r"\((\d+(?:\.\d+)?GHz)", info["channel"])
                info["band"] = m.group(1) if m else None
    else:
        out = run(["nmcli", "-t", "-f", "ACTIVE,SSID,SECURITY,CHAN,FREQ", "dev", "wifi"])
        info["raw"] = out
        for line in out.splitlines():
            parts = line.split(":")
            if parts and parts[0] == "yes" and len(parts) >= 5:
                info.update(ssid=parts[1], security=parts[2] or "Open",
                            channel=parts[3], band=parts[4])
    return info


def classify_wifi_security(sec):
    if not sec:
        return "unknown"
    s = sec.upper()
    if "WPA3" in s or "SAE" in s:
        return "wpa3-mixed" if ("WPA2" in s or "PSK" in s.replace("SAE", "")) else "wpa3"
    if "WPA2" in s or "RSN" in s:
        return "wpa2"
    if "WPA" in s:
        return "wpa"
    if "WEP" in s:
        return "wep"
    if "OPEN" in s or "NONE" in s or s.strip() in ("--", ""):
        return "open"
    return "unknown"


# ------------------------------------------------------------- discovery
def ping(ip):
    if SYSTEM == "Windows":
        cmd = ["ping", "-n", "1", "-w", "700", ip]
    elif SYSTEM == "Darwin":
        cmd = ["ping", "-c", "1", "-W", "700", ip]
    else:
        cmd = ["ping", "-c", "1", "-W", "1", ip]
    try:
        return subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=3).returncode == 0
    except Exception:
        return False


def tcp_alive(ip):
    """Fallback for devices that ignore ping: any TCP answer, even 'refused', means it exists."""
    for port in (80, 443, 445, 22, 62078, 8080):
        try:
            with socket.create_connection((ip, port), timeout=0.5):
                return True
        except ConnectionRefusedError:
            return True
        except OSError:
            pass
    return False


def is_alive(ip):
    return ping(ip) or tcp_alive(ip)


def answers_now(ip, ports=(), timeout=1.0):
    """Is the device there right now? One ping and a few TCP knocks at the same time, so a check takes about a
    second. Any answer counts, even a refused connection; a device that is off or unplugged gives none."""
    def knock(port):
        try:
            with socket.create_connection((ip, port), timeout=timeout):
                return True
        except ConnectionRefusedError:
            return True
        except OSError:
            return False
    knocks = list(dict.fromkeys([int(p) for p in list(ports)[:4]] + [80, 443, 62078, 8080]))
    with cf.ThreadPoolExecutor(len(knocks) + 1) as ex:
        return any(ex.map(lambda f: f(), [lambda: ping(ip)] + [lambda p=p: knock(p) for p in knocks]))


def arp_table():
    out = run(["arp", "-a"]) or run(["ip", "neigh"])
    table = {}
    for m in re.finditer(r"(\d+\.\d+\.\d+\.\d+)\D+?(([0-9a-fA-F]{1,2}[:-]){5}[0-9a-fA-F]{1,2})", out):
        mac = ":".join(p.zfill(2) for p in re.split("[:-]", m.group(2))).lower()
        if mac not in ("ff:ff:ff:ff:ff:ff", "00:00:00:00:00:00"):
            table[m.group(1)] = mac
    return table


def mac_is_randomized(mac):
    return bool(mac) and int(mac.split(":")[0], 16) & 0x02 != 0


def reverse_name(ip):
    try:
        return socket.gethostbyaddr(ip)[0]
    except Exception:
        return None


def discover(network, me):
    hosts = [str(h) for h in network.hosts()]
    if len(hosts) > 1024:
        log(f"Subnet {network} is large; scanning only the first 1024 addresses.")
        hosts = hosts[:1024]
    log(f"Sweeping {len(hosts)} addresses on {network} ...")
    alive = set()
    with cf.ThreadPoolExecutor(128) as ex:
        for ip, ok in zip(hosts, ex.map(is_alive, hosts)):
            if ok:
                alive.add(ip)
    arp = arp_table()  # catches devices that ignore ping
    alive |= {ip for ip in arp if ipaddress.ip_address(ip) in network}
    if ipaddress.ip_address(me) in network:
        alive.add(me)
    return sorted(alive, key=ipaddress.ip_address), arp




def tcp_open(ip, port, timeout=0.8):
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return True
    except OSError:
        return False


def scan_ports(ip):
    with cf.ThreadPoolExecutor(32) as ex:
        res = dict(zip(PORTS, ex.map(lambda p: tcp_open(ip, p), PORTS)))
    return sorted(p for p, ok in res.items() if ok)




# Local requests must never go through a system proxy, and home devices use
# self-signed certificates, so all local HTTP uses this opener.
_INSECURE = ssl.create_default_context()
_INSECURE.check_hostname, _INSECURE.verify_mode = False, ssl.CERT_NONE
class _SameDeviceRedirect(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only if it stays on the same device (e.g. / -> /login.htm, or http -> https on the same
    address): many routers and cameras only name themselves on their login page. A redirect to another host,
    the internet or a non-web scheme is not followed."""
    max_redirections = 3

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            new, old = urllib.parse.urlparse(newurl), urllib.parse.urlparse(req.full_url)
        except ValueError:
            return None
        if new.scheme not in ("http", "https") or not new.hostname or new.hostname != old.hostname:
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                    urllib.request.HTTPSHandler(context=_INSECURE), _SameDeviceRedirect)
UA = {"User-Agent": "homenet"}


def http_get(url, timeout=3, limit=200000):
    """Returns (status, headers, body) or None. 4xx/5xx still return headers."""
    try:
        with LOCAL.open(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
            return r.status, r.headers, r.read(limit).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.headers, ""
    except Exception:
        return None


def http_peek(ip, port, tls):
    """Landing page title, Server header and login realm. No login attempts."""
    res = http_get(f"{'https' if tls else 'http'}://{ip}:{port}/", limit=30000)
    if not res:
        return None
    status, headers, body = res
    title = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
    realm = re.search(r'realm="([^"]*)"', headers.get("WWW-Authenticate") or "", re.I)
    return {"status": status, "server": headers.get("Server"),
            "title": html.unescape(title.group(1).strip())[:80] if title else None,
            "realm": realm.group(1)[:80] if realm else None,
            "auth_required": status in (401, 403)}


# ------------------------------------------------- device-specific probes
def shelly_info(ip):
    """Shelly devices publish a status blob at /shelly, including whether login is on."""
    res = http_get(f"http://{ip}/shelly", timeout=2, limit=4000)
    if not res or res[0] != 200:
        return None
    try:
        j = json.loads(res[2])
    except ValueError:
        return None
    if not isinstance(j, dict) or not ({"type", "model", "gen"} & set(j)):
        return None
    auth = j.get("auth", j.get("auth_en"))
    return {"model": j.get("model") or j.get("type"), "fw": j.get("fw") or j.get("fw_id") or j.get("ver"),
            "auth": auth, "name": j.get("name"), "gen2": (j.get("gen") or 1) >= 2}


def roku_info(ip):
    res = http_get(f"http://{ip}:8060/query/device-info", timeout=2, limit=20000)
    if not res or res[0] != 200:
        return None
    g = lambda t: (re.search(rf"<{t}>([^<]*)</{t}>", res[2]) or [None, None])[1]
    return {"model": g("model-name"), "vendor": g("vendor-name"), "name": g("user-device-name")
            or g("friendly-device-name"), "software": g("software-version"),
            "developer_mode": g("developer-enabled") == "true"}


def rtsp_check(ip, port):
    """Ask for the stream description WITHOUT credentials. 401 = protected; 200 = open."""
    req = (f"DESCRIBE rtsp://{ip}:{port}/ RTSP/1.0\r\nCSeq: 2\r\nUser-Agent: homenet\r\n"
           "Accept: application/sdp\r\n\r\n").encode()
    try:
        with socket.create_connection((ip, port), timeout=2) as s:
            s.settimeout(3)
            s.sendall(req)
            data = s.recv(4096).decode("utf-8", "replace")
    except OSError:
        return None
    m = re.match(r"RTSP/1\.\d (\d{3})", data)
    srv = re.search(r"^Server:\s*(.+)$", data, re.I | re.M)
    code = int(m.group(1)) if m else None
    return {"code": code, "open": code == 200,
            "protected": code == 401, "server": srv.group(1).strip() if srv else None}


def mqtt_check(ip, port=1883):
    """Connect with no username/password and read the broker's answer, then disconnect."""
    cid = b"homenet"
    var = b"\x00\x04MQTT\x04\x02\x00\x3c"
    payload = struct.pack(">H", len(cid)) + cid
    pkt = b"\x10" + bytes([len(var) + len(payload)]) + var + payload
    try:
        with socket.create_connection((ip, port), timeout=2) as s:
            s.settimeout(3)
            s.sendall(pkt)
            r = s.recv(4)
            try:
                s.sendall(b"\xe0\x00")
            except OSError:
                pass
    except OSError:
        return None
    if len(r) >= 4 and r[0] == 0x20:
        return {"anonymous_allowed": r[3] == 0, "code": r[3]}
    return None


# ------------------------------------------------------- multicast discovery
def _mcast_socket(my_ip, ttl):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, ttl)
    try:
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(my_ip))
    except OSError:
        pass
    s.bind(("", 0))
    return s


def _collect(sock, seconds, handle):
    deadline = time.time() + seconds
    while True:
        left = deadline - time.time()
        if left <= 0:
            return
        sock.settimeout(left)
        try:
            data, (ip, _) = sock.recvfrom(65535)
        except (socket.timeout, OSError):
            return
        try:
            extra = handle(ip, data)
            if extra:
                deadline = max(deadline, time.time() + extra)
        except Exception:
            pass


# --- mDNS / Bonjour (devices announce what they are) ---
MDNS_TYPES = [
    "_googlecast._tcp", "_airplay._tcp", "_raop._tcp", "_hap._tcp", "_homekit._tcp", "_matter._tcp",
    "_matterc._udp", "_hue._tcp", "_sonos._tcp", "_spotify-connect._tcp", "_amzn-wplay._tcp",
    "_amzn-alexa._tcp", "_ipp._tcp", "_ipps._tcp", "_printer._tcp", "_pdl-datastream._tcp", "_uscan._tcp",
    "_scanner._tcp", "_smb._tcp", "_afpovertcp._tcp", "_device-info._tcp", "_companion-link._tcp",
    "_apple-mobdev2._tcp", "_rdlink._tcp", "_sleep-proxy._udp", "_esphomelib._tcp", "_shelly._tcp",
    "_ewelink._tcp", "_miio._udp", "_nanoleafapi._tcp", "_lutron._tcp", "_elg._tcp", "_wled._tcp",
    "_axis-video._tcp", "_androidtvremote2._tcp", "_viziocast._tcp", "_googlezone._tcp", "_meshcop._udp",
    "_home-assistant._tcp", "_workstation._tcp", "_http._tcp", "_ssh._tcp", "_mqtt._tcp", "_rtsp._tcp",
]
TXT_KEYS = {"md", "fn", "model", "ty", "product", "am", "manufacturer", "usb_mfg", "usb_mdl", "ci", "mf",
            "vendor", "rpmd", "devicetype", "project_name"}


def _dns_name(name):
    out = b""
    for part in name.rstrip(".").split("."):
        b = part.encode()
        out += bytes([len(b)]) + b
    return out + b"\0"


def dns_query(names):
    hdr = struct.pack(">HHHHHH", 0, 0, len(names), 0, 0, 0)
    return hdr + b"".join(_dns_name(n) + struct.pack(">HH", 12, 0x8001) for n in names)


def _read_name(buf, off):
    labels, end, jumped = [], None, False
    for _ in range(128):
        ln = buf[off]
        if ln == 0:
            off += 1
            break
        if ln & 0xC0 == 0xC0:
            if not jumped:
                end = off + 2
            jumped = True
            off = ((ln & 0x3F) << 8) | buf[off + 1]
            continue
        labels.append(buf[off + 1:off + 1 + ln].decode("utf-8", "replace"))
        off += 1 + ln
    return ".".join(labels), (end if jumped else off)


def parse_dns(buf):
    """Minimal DNS parser: returns [(name, type, value)] for PTR, SRV, TXT and A records."""
    qd, an, ns, ar = struct.unpack(">4H", buf[4:12])
    off = 12
    for _ in range(qd):
        _, off = _read_name(buf, off)
        off += 4
    recs = []
    for _ in range(an + ns + ar):
        name, off = _read_name(buf, off)
        rtype, _cls, _ttl, rdlen = struct.unpack(">HHIH", buf[off:off + 10])
        off += 10
        start, rd = off, buf[off:off + rdlen]
        off += rdlen
        if rtype == 12:
            recs.append((name, 12, _read_name(buf, start)[0]))
        elif rtype == 33 and rdlen >= 7:
            recs.append((name, 33, (struct.unpack(">H", rd[4:6])[0], _read_name(buf, start + 6)[0])))
        elif rtype == 16:
            items, i = [], 0
            while i < len(rd):
                ln = rd[i]
                items.append(rd[i + 1:i + 1 + ln].decode("utf-8", "replace"))
                i += 1 + ln
            recs.append((name, 16, items))
        elif rtype == 1 and rdlen == 4:
            recs.append((name, 1, socket.inet_ntoa(rd)))
    return recs


def mdns_absorb(found, src, recs, asked):
    """Attribute one response packet's records to devices. Returns service types to ask about next."""
    a_map = {n.lower(): v for n, t, v in recs if t == 1}
    srv = {n.lower(): v[1].lower() for n, t, v in recs if t == 33}
    txt = {n.lower(): v for n, t, v in recs if t == 16}
    new = []

    def dev(ip):
        return found.setdefault(ip, {"services": set(), "instances": set(), "txt": {}, "hostnames": set()})

    def owner(inst):
        tgt = srv.get(inst.lower())
        return a_map.get(tgt, src) if tgt else src

    for name, rtype, val in recs:
        lname = name.lower()
        if rtype == 12 and lname == "_services._dns-sd._udp.local":
            t = val.lower()
            dev(src)["services"].add(t[:-6] if t.endswith(".local") else t)
            if t not in asked:
                asked.add(t)
                new.append(t)
        elif rtype == 12:
            d = dev(owner(val))
            d["services"].add(lname[:-6] if lname.endswith(".local") else lname)
            inst = val[:-(len(name) + 1)] if val.lower().endswith("." + lname) else val
            d["instances"].add(inst.replace("\\032", " ")[:80])
            for item in txt.get(val.lower(), []):
                k, _, v = item.partition("=")
                if k.lower() in TXT_KEYS and v:
                    d["txt"][k.lower()] = v[:80]
            if srv.get(val.lower()):
                d["hostnames"].add(srv[val.lower()])
    for host, ip in a_map.items():
        dev(ip)["hostnames"].add(host)
    return new


def mdns_discover(my_ip, seconds=4.0):
    s = _mcast_socket(my_ip, 255)
    found = {}
    asked = {"_services._dns-sd._udp.local"} | {t + ".local" for t in MDNS_TYPES}

    def send(names):
        names = sorted(names)
        for i in range(0, len(names), 8):
            try:
                s.sendto(dns_query(names[i:i + 8]), ("224.0.0.251", 5353))
            except OSError:
                pass

    def handle(ip, data):
        new = mdns_absorb(found, ip, parse_dns(data), asked)
        if new:
            send(new)
            return 1.5
        return 0

    send(asked)
    time.sleep(0.3)
    send(asked)  # UDP is lossy; ask twice
    _collect(s, seconds, handle)
    s.close()
    return found


# --- SSDP / UPnP ---
def upnp_discover(my_ip, seconds=3.0):
    s = _mcast_socket(my_ip, 2)
    found = {}
    sts = ["ssdp:all", "upnp:rootdevice", "roku:ecp", "urn:dial-multiscreen-org:service:dial:1"]

    def handle(ip, data):
        text = data.decode("utf-8", "replace")
        d = found.setdefault(ip, {"locations": set(), "types": set(), "server": None})
        for hdr, key in (("LOCATION", "locations"), ("ST", "types"), ("NT", "types")):
            m = re.search(rf"^{hdr}:\s*(\S+)", text, re.I | re.M)
            if m:
                d[key].add(m.group(1))
        m = re.search(r"^SERVER:\s*(.+)$", text, re.I | re.M)
        if m:
            d["server"] = m.group(1).strip()[:120]

    for _ in range(2):
        for st in sts:
            msg = (f"M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\n"
                   f"MX: 2\r\nST: {st}\r\n\r\n").encode()
            try:
                s.sendto(msg, ("239.255.255.250", 1900))
            except OSError:
                pass
        time.sleep(0.2)
    _collect(s, seconds, handle)
    s.close()
    return found


def upnp_describe(ip, locations):
    """Read a device's UPnP description: friendly name, maker, model."""
    for loc in sorted(locations):
        m = re.match(r"https?://([^/:]+)", loc)
        if not m or m.group(1) != ip or not loc.lower().startswith(("http://", "https://")):  # only from the device that answered
            continue
        res = http_get(loc)
        if not res or res[0] != 200:
            continue
        x = res[2]
        out = {}
        for tag in ("friendlyName", "manufacturer", "modelName", "modelNumber", "modelDescription",
                    "softwareVersion", "displayVersion", "firmwareVersion"):
            mm = re.search(rf"<(?:\w+:)?{tag}>\s*([^<]+?)\s*</", x)
            if mm:
                out[tag] = html.unescape(mm.group(1))[:100]
        out["deviceTypes"] = sorted(set(re.findall(r"<(?:\w+:)?deviceType>\s*([^<]+?)\s*<", x)))[:10]
        out["location"] = loc
        return out
    return None


def _same_device_url(url, location):
    """True if url is http(s) and on the same host and port as the device description at location."""
    try:
        a, b = urllib.parse.urlparse(url), urllib.parse.urlparse(location)
    except ValueError:
        return False
    if a.scheme not in ("http", "https") or not a.hostname or a.hostname != b.hostname:
        return False
    port = lambda u: u.port or (443 if u.scheme == "https" else 80)
    try:
        return port(a) == port(b)
    except ValueError:
        return False


def upnp_port_mappings(location):
    """Read (not change) the router's UPnP port-forward list."""
    host = urllib.parse.urlparse(location).hostname
    if not host or not location.lower().startswith(("http://", "https://")):
        return None
    res = http_get(location)
    if not res or res[0] != 200 or res[0] in (301, 302, 303, 307, 308):
        return None
    x = res[2]
    base = re.match(r"(https?://[^/]+)", location).group(1)
    for svc in re.findall(r"<(?:\w+:)?service>(.*?)</(?:\w+:)?service>", x, re.S):
        stype = (re.search(r"<(?:\w+:)?serviceType>\s*([^<]+?)\s*<", svc) or [None, ""])[1]
        ctrl = (re.search(r"<(?:\w+:)?controlURL>\s*([^<]+?)\s*<", svc) or [None, ""])[1]
        if not ("WANIPConnection" in stype or "WANPPPConnection" in stype) or not ctrl:
            continue
        url = ctrl if ctrl.startswith("http") else base + ("" if ctrl.startswith("/") else "/") + ctrl
        if not _same_device_url(url, location):  # a device can't send the check-up's request to another host
            continue
        maps = []
        for i in range(64):
            body = (f'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
                    f's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
                    f'<u:GetGenericPortMappingEntry xmlns:u="{stype}"><NewPortMappingIndex>{i}'
                    f'</NewPortMappingIndex></u:GetGenericPortMappingEntry></s:Body></s:Envelope>')
            req = urllib.request.Request(url, data=body.encode(), headers={
                "Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": f'"{stype}#GetGenericPortMappingEntry"'})
            try:
                with LOCAL.open(req, timeout=3) as r:
                    x2 = r.read().decode("utf-8", "replace")
            except Exception:
                break
            g = lambda t: (re.search(rf"<{t}>(.*?)</{t}>", x2) or [None, ""])[1]
            maps.append({"external": g("NewExternalPort"), "protocol": g("NewProtocol"),
                         "internal_host": g("NewInternalClient"), "internal_port": g("NewInternalPort"),
                         "description": g("NewPortMappingDescription"), "enabled": g("NewEnabled")})
        return maps
    return None


# --- WS-Discovery (ONVIF cameras, printers, Windows PCs) ---
def wsd_discover(my_ip, seconds=3.0):
    s = _mcast_socket(my_ip, 2)
    found = {}
    tpl = ('<?xml version="1.0" encoding="utf-8"?><soap:Envelope xmlns:soap="http://www.w3.org/2003/05/soap-envelope" '
           'xmlns:wsa="http://schemas.xmlsoap.org/ws/2004/08/addressing" '
           'xmlns:wsd="http://schemas.xmlsoap.org/ws/2005/04/discovery" '
           'xmlns:dn="http://www.onvif.org/ver10/network/wsdl"><soap:Header>'
           '<wsa:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</wsa:To>'
           '<wsa:Action>http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</wsa:Action>'
           '<wsa:MessageID>urn:uuid:{id}</wsa:MessageID></soap:Header><soap:Body><wsd:Probe>{types}'
           '</wsd:Probe></soap:Body></soap:Envelope>')

    def handle(ip, data):
        found.setdefault(ip, {"types": set(), "scopes": set()})
        wsd_absorb(found[ip], data.decode("utf-8", "replace"))

    for types in ("", "<wsd:Types>dn:NetworkVideoTransmitter</wsd:Types>"):
        try:
            s.sendto(tpl.format(id=uuid.uuid4(), types=types).encode(), ("239.255.255.250", 3702))
        except OSError:
            pass
    _collect(s, seconds, handle)
    s.close()
    return found


def wsd_absorb(d, text):
    for m in re.finditer(r"<[\w]*:?Types>([^<]*)</", text):
        d["types"].update(t.split(":")[-1] for t in m.group(1).split())
    for m in re.finditer(r"<[\w]*:?Scopes[^>]*>([^<]*)</", text):
        for sc in m.group(1).split():
            sc = urllib.parse.unquote(sc)
            mm = re.search(r"onvif://www\.onvif\.org/(name|hardware|type|mac)/(.+)", sc, re.I)
            if mm and mm.group(1).lower() != "mac":
                d["scopes"].add(f"{mm.group(1).lower()}: {mm.group(2)[:60]}")


# ------------------------------------------------- MAC vendor (OUI) lookup
OUI_DIR = os.path.join(os.path.expanduser("~"), ".homenet")
_OLD_CACHE = os.path.join(os.path.expanduser("~"), ".homenet_audit")
if not os.path.exists(OUI_DIR) and os.path.isdir(_OLD_CACHE):
    OUI_DIR = _OLD_CACHE  # keep lists downloaded by versions before the Homenet rename
OUI_URLS = ["https://standards-oui.ieee.org/oui/oui.csv",
            "https://www.wireshark.org/download/automated/data/manuf"]


def parse_oui(text):
    db = {}
    if text.startswith("Registry,") or "MA-L," in text[:500]:
        for row in csv.reader(text.splitlines()):
            if len(row) >= 3 and row[0] == "MA-L" and len(row[1]) == 6:
                db[row[1].upper()] = row[2].strip()
    else:
        for line in text.splitlines():
            parts = line.split("\t")
            if len(parts) >= 2 and re.fullmatch(r"[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){2}", parts[0]):
                db[parts[0].replace(":", "").upper()] = (parts[2] if len(parts) > 2 else parts[1]).strip()
    return db


def load_oui(path=None, offline=False):
    """The IEEE vendor list (~5 MB) is downloaded once and cached in ~/.homenet (older versions used ~/.homenet_audit; it is reused if present)."""
    candidates = [path] if path else [os.path.join(OUI_DIR, "oui.csv"), os.path.join(OUI_DIR, "manuf")]
    for c in candidates:
        if c and os.path.exists(c):
            with open(c, encoding="utf-8", errors="replace") as fh:
                db = parse_oui(fh.read())
            if db:
                return db, c
    if path or offline:
        return {}, None
    os.makedirs(OUI_DIR, exist_ok=True)
    for url in OUI_URLS:
        try:
            log(f"Downloading MAC vendor list from {urllib.parse.urlparse(url).netloc} (one time) ...")
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Homenet)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                text = r.read().decode("utf-8", "replace")
            db = parse_oui(text)
            if len(db) > 1000:
                dest = os.path.join(OUI_DIR, "oui.csv" if url.endswith(".csv") else "manuf")
                with open(dest, "w", encoding="utf-8") as fh:
                    fh.write(text)
                return db, dest
        except Exception as e:
            log(f"  couldn't download ({e.__class__.__name__}); trying next source")
    log("No MAC vendor list available; device identification will rely on other clues.")
    return {}, None


def oui_vendor(db, mac):
    if not mac or mac_is_randomized(mac):
        return None
    return db.get(mac.replace(":", "")[:6].upper())


# ======================================================= device fingerprints
# Categories: label, icon, base risk, what it can sense, why it matters, standard advice.
CATS = {
    "camera": ("Camera / video doorbell", "🎥", 40, "camera, often microphone",
               "Cameras see into and around the home and are the most-attacked kind of smart device.",
               ["Update its firmware and turn on automatic updates in the maker's app.",
                "Give the camera's app account a strong unique password and two-factor login; review who it's shared with.",
                "Turn off remote-viewing extras you don't use (P2P, UPnP, 'remote access').",
                "Move it to a guest/IoT network."]),
    "dvr": ("Camera recorder (DVR/NVR)", "📼", 45, "all connected cameras",
            "Recorders hold every camera's footage, and older models are a classic botnet target.",
            ["Update its firmware, or replace it if the maker has stopped releasing updates.",
             "Change the admin password; disable any default/guest accounts.",
             "Never port-forward it to the internet; use the maker's app or a VPN.",
             "Move it to a guest/IoT network."]),
    "speaker": ("Smart speaker / voice assistant", "🔊", 20, "microphone",
                "Always-listening microphones linked to an online account.",
                ["Review and auto-delete voice recordings in the Alexa/Google/Apple Home app.",
                 "Protect the linked account with two-factor login.",
                 "Use the mute button when privacy matters.",
                 "Move it to a guest/IoT network if practical."]),
    "tv": ("Smart TV / streaming device", "📺", 20, "sometimes microphone (voice remote)",
           "TVs collect viewing data and often stop getting updates after a few years.",
           ["Turn off viewing-data tracking (ACR): Samsung 'Viewing Information Services', LG 'Live Plus', "
            "Vizio 'Viewing Data', Roku 'Use info from TV inputs'.",
            "Keep automatic software updates on.",
            "Move it to a guest/IoT network."]),
    "tvbox": ("Off-brand Android TV box", "📦", 60, "whatever it's connected to",
              "Cheap no-name Android TV boxes have been sold with malware pre-installed; the FBI warned "
              "in 2025 that millions were part of the BadBox 2.0 botnet.",
              ["Unplug it and replace it with a major brand (Roku, Google, Amazon, Apple).",
               "After removing it, change the Wi-Fi password."]),
    "plug": ("Smart plug / switch / light", "💡", 25, "none, but controls power",
             "Cheap plugs and bulbs rarely get updates, and they control power to whatever is plugged in.",
             ["Update it through the maker's app; turn on auto-update if offered.",
              "Move smart plugs and bulbs to a guest/IoT network.",
              "Replace no-name brands that no longer get updates, especially if they control heaters or appliances."]),
    "hub": ("Smart-home hub / bridge", "🧩", 25, "controls other devices",
            "A hub controls many other devices, so whoever controls the hub controls the home.",
            ["Keep its firmware updated.", "Protect its account with two-factor login.",
             "Treat it like a computer: strong password, no port forwarding."]),
    "thermostat": ("Thermostat / climate", "🌡️", 20, "occupancy / temperature",
                   "Reveals when people are home; controls heating and cooling.",
                   ["Keep firmware updated; protect the account with two-factor login."]),
    "lock": ("Smart lock / garage / alarm", "🔐", 35, "physical access",
             "Controls physical entry to the home.",
             ["Keep firmware updated and the app account protected with two-factor login.",
              "Review who has access codes or app access and remove old ones.",
              "Make sure there's a non-smart backup (a key)."]),
    "appliance": ("Smart appliance / robot / energy", "🤖", 25, "varies (some robot vacuums have cameras)",
                  "Appliances often get few updates and stay in service for 10+ years.",
                  ["Update through the maker's app.", "Move it to a guest/IoT network.",
                   "If it has a camera or maps the home (robot vacuums), review its privacy settings."]),
    "printer": ("Printer / scanner", "🖨️", 20, "documents you print and scan",
                "Printers run old embedded software and keep copies of documents.",
                ["Update printer firmware (most have an 'update' option in settings).",
                 "Set an admin password on its web page.",
                 "Turn off features you don't use (Wi-Fi Direct, FTP, Telnet, cloud print)."]),
    "nas": ("Network storage (NAS)", "🗄️", 35, "your files and backups",
            "Network drives hold the family's files and are a favourite ransomware target.",
            ["Make sure it is NOT reachable from the internet (no port forwards; vendor cloud-access off unless needed).",
             "Turn on automatic updates and two-factor login for its admin account.",
             "Keep a second backup somewhere else."]),
    "network": ("Mesh node / extender / access point", "📡", 30, "all traffic through it",
                "Extra network gear sees all traffic and is rarely updated.",
                ["Update its firmware.", "Change its admin password from the default.",
                 "Replace it if the maker no longer supports it."]),
    "console": ("Game console", "🎮", 10, "microphone/camera accessories",
                "Consoles are well maintained; the main risk is the linked account.",
                ["Keep system updates on; protect the account with two-factor login and parental controls."]),
    "diy": ("DIY / hobbyist device", "🛠️", 30, "varies",
            "Home-made or reflashed gadgets (Raspberry Pi, ESPHome, Tasmota) are only as secure as whoever set them up.",
            ["Ask who set it up; make sure it's updated, has a password, and its default login was changed."]),
    "generic_iot": ("Smart-home gadget", "🔌", 30, "unknown",
                    "A connected gadget we couldn't pin down. Cheap no-name gadgets rarely get security updates.",
                    ["Work out what it is (unplug things one at a time and re-scan, or check the router's device list).",
                     "If it's a cheap no-name gadget, check its app for updates or replace it with a reputable brand.",
                     "Move it to a guest/IoT network."]),
    "unknown": ("Unidentified device", "❓", 20, "unknown",
                "We couldn't tell what this is. Anything unrecognised could be a forgotten gadget or an uninvited guest.",
                ["Identify it with the household (check the router's device list, or unplug devices one at a time).",
                 "If nobody recognises it, block it in the router and change the Wi-Fi password."]),
    "personal": ("Phone / tablet / computer", "💻", 0, "", "", []),
}
IOT_CATS = {c for c in CATS if c not in ("personal",)}
CAT_NOUN = {"camera": "camera", "dvr": "video recorder", "speaker": "smart speaker", "tv": "TV / streamer",
            "tvbox": "Android TV box", "plug": "smart plug / light", "hub": "smart-home hub", "thermostat": "thermostat",
            "lock": "lock / alarm", "appliance": "appliance", "printer": "printer", "nas": "network drive",
            "network": "network device", "console": "game console", "diy": "DIY device", "generic_iot": "smart gadget",
            "unknown": "device", "personal": "device"}

# How much each kind of clue counts.
SRC_W = {"label": 6, "mdns": 3, "upnp": 3, "wsd": 3, "roku": 4, "shelly": 4, "http": 2, "hostname": 2, "rtsp": 1.5}

# (pattern, category, vendor, weight). Matched against every clue except the MAC vendor.
TEXT_RULES = [
    # personal devices
    (r"\biphone\b|\bipad\b|apple-mobdev|_companion-link|_rdlink|macbook|\bimac\b|mac ?mini|\bmac\d+,\d", "personal", "Apple", 1),
    (r"\bgalaxy\b|\bpixel\b|\bsm-[a-z]\d{3}|\boneplus\b|\bmoto\b", "personal", None, 1),
    (r"desktop-[a-z0-9]{6,}|laptop-[a-z0-9]{6,}|\bwindows\b|_workstation|\bthinkpad\b|\bpc\b", "personal", None, 1),
    (r"\bkindle\b", "personal", "Amazon", 1),
    # cameras & recorders
    (r"hikvision|app-webs|dnvrs-webs|\bds-2cd|\bds-7\d{3}|\bds-9\d{3}", "camera", "Hikvision", 1.5),
    (r"\bdahua\b|\bipc-h[dfh]w|\bdh-", "camera", "Dahua", 1.5),
    (r"uc-httpd|xmeye|netsurveillance|xiongmai", "dvr", "Xiongmai (XMeye)", 2),
    (r"\b[dnx]vr\b|network video recorder|\bnvr\d", "dvr", None, 1),
    (r"networkvideotransmitter|\bonvif\b|_axis-video|video_encoder|\bptz\b", "camera", None, 1),
    (r"\bring[- ]?(doorbell|cam|chime|stick|spotlight|floodlight|base|video)|^ring-", "camera", "Ring", 1.5),
    (r"\bwyze", "camera", "Wyze", 1.5), (r"\barlo\b|\bvm[cb]\d{4}", "camera", "Arlo", 1.5),
    (r"\bblink\b", "camera", "Blink (Amazon)", 1), (r"reolink", "camera", "Reolink", 1.5),
    (r"amcrest", "camera", "Amcrest", 1.5), (r"lorex", "camera", "Lorex", 1.5), (r"swann", "camera", "Swann", 1.5),
    (r"ezviz", "camera", "EZVIZ", 1.5), (r"\beufy", "camera", "eufy (Anker)", 1), (r"\bnanit\b", "camera", "Nanit", 1.5),
    (r"\bowlet\b", "camera", "Owlet", 1.5), (r"\bimou\b", "camera", "Imou", 1.5), (r"\btapo[ _-]?c\d", "camera", "TP-Link Tapo", 1.5),
    (r"nest[ -]?(cam|doorbell|hello)|dropcam", "camera", "Google Nest", 1.5), (r"\byi[ -]?(home|cam)", "camera", "YI", 1.5),
    (r"\bip ?cam|ipcamera|netcam|webcam|baby ?monitor|doorbell|\bcamera\b", "camera", None, 1),
    # speakers
    (r"google home|nest (mini|audio|hub)|google nest|home mini|_googlezone", "speaker", "Google", 1.5),
    (r"\becho\b|\balexa\b|_amzn-alexa|amazon-[0-9a-f]{6,}", "speaker", "Amazon", 1),
    (r"audioaccessory|homepod", "speaker", "Apple", 1.5), (r"\bsonos\b|_sonos", "speaker", "Sonos", 1.5),
    (r"\bbose\b", "speaker", "Bose", 1), (r"denon|\bheos\b|marantz", "speaker", "Denon/Marantz", 1),
    (r"yamaha", "speaker", "Yamaha", 1), (r"harman|\bjbl\b", "speaker", "Harman/JBL", 1),
    (r"_spotify-connect|_raop", "speaker", None, 0.3),
    # TVs & streamers
    (r"appletv|apple tv", "tv", "Apple", 1.5), (r"chromecast|google tv", "tv", "Google", 1.5),
    (r"_googlecast", "tv", "Google", 0.6), (r"\broku\b|roku:ecp", "tv", "Roku", 1.5),
    (r"fire ?tv|\baft[a-z]{1,4}\b|_amzn-wplay", "tv", "Amazon", 1.2), (r"\bvizio\b|_viziocast", "tv", "Vizio", 1.5),
    (r"\bwebos\b|\blg ?tv\b|\[lg\]", "tv", "LG", 1.5), (r"samsung ?tv|\btizen\b|\[tv\] samsung|\bqled\b", "tv", "Samsung", 1.5),
    (r"\bbravia\b", "tv", "Sony", 1.5), (r"\bhisense\b|vidaa", "tv", "Hisense", 1.5), (r"\btcl\b", "tv", "TCL", 1),
    (r"_androidtvremote|android ?tv", "tv", None, 1), (r"nvidia shield|\bshield android", "tv", "NVIDIA", 1.5),
    (r"dial-multiscreen|mediarenderer", "tv", None, 0.4),
    # plugs, lights, switches
    (r"tasmota", "diy", "Tasmota", 2), (r"esphome|_esphomelib", "diy", "ESPHome", 2), (r"\bwled\b|_wled", "diy", "WLED", 2),
    (r"openbeken", "diy", "OpenBeken", 2), (r"raspberry ?pi|raspberrypi|\boctopi\b", "diy", "Raspberry Pi", 1.5),
    (r"shelly", "plug", "Shelly", 1.5),
    (r"\bkasa\b|\bhs1\d\d\b|\bhs2\d\d\b|\bkp\d{3}\b|\bep\d{2}\b|\bkl\d{3}\b", "plug", "TP-Link Kasa", 1.5),
    (r"\btapo[ _-]?[pl]\d", "plug", "TP-Link Tapo", 1.5), (r"_ewelink|sonoff|ewelink", "plug", "Sonoff (eWeLink)", 1.5),
    (r"\bwemo\b", "plug", "Belkin Wemo", 1.5), (r"\bmeross\b", "plug", "Meross", 1.5), (r"\bgovee\b|ihoment", "plug", "Govee", 1.5),
    (r"\blifx\b", "plug", "LIFX", 1.5), (r"nanoleaf", "plug", "Nanoleaf", 1.5), (r"\bwiz[_ -]", "plug", "WiZ", 1),
    (r"yeelight", "plug", "Yeelight", 1.5), (r"\bsengled\b", "plug", "Sengled", 1.5), (r"\bcync\b|c by ge", "plug", "GE Cync", 1.5),
    (r"_elg\._tcp|elgato", "plug", "Elgato", 1), (r"\btuya\b|smartlife|smart life", "plug", "Tuya", 1.5),
    (r"\besp[_-]?[0-9a-f]{6}\b|\besp32|\besp8266|espressif", "generic_iot", "Espressif-based", 1),
    (r"\bwlan0\b", "generic_iot", None, 0.5),
    # hubs
    (r"philips hue|hue bridge|_hue\._tcp", "hub", "Philips Hue", 1.5), (r"lutron|caseta", "hub", "Lutron", 1.5),
    (r"smartthings", "hub", "Samsung SmartThings", 1.5), (r"hubitat", "hub", "Hubitat", 1.5),
    (r"home ?assistant|_home-assistant", "hub", "Home Assistant", 1.5), (r"\bhomey\b", "hub", "Homey", 1.5),
    (r"aqara", "hub", "Aqara", 1.5), (r"_meshcop|thread border", "hub", None, 0.4),
    # thermostats, locks, alarms
    (r"ecobee", "thermostat", "ecobee", 1.5), (r"nest[ -]?(thermostat|learning)", "thermostat", "Google Nest", 1.5),
    (r"honeywell|resideo|total connect comfort|\blyric\b", "thermostat", "Honeywell / Resideo", 1.2),
    (r"\bsensi\b", "thermostat", "Emerson Sensi", 1.2),
    (r"\bmyq\b|chamberlain|liftmaster", "lock", "Chamberlain myQ", 1.5), (r"\baugust\b|\byale\b|schlage|kwikset|level lock", "lock", None, 1.2),
    (r"simplisafe", "lock", "SimpliSafe", 1.5), (r"vivint", "lock", "Vivint", 1.5), (r"alarm\.com|\badt\b", "lock", None, 1),
    # appliances
    (r"roomba|irobot|braava", "appliance", "iRobot", 1.5), (r"roborock|ecovacs|deebot|sharkninja", "appliance", None, 1.5),
    (r"\bmiio\b|_miio|mijia", "appliance", "Xiaomi", 1.2), (r"\btesla\b|wall ?connector|powerwall", "appliance", "Tesla", 1.2),
    (r"enphase|envoy|solaredge|emporia", "appliance", None, 1.2), (r"rachio|rain ?bird", "appliance", None, 1.2),
    (r"whirlpool|thinq|electrolux|frigidaire|home connect|miele|smarthq|\bhaier\b", "appliance", None, 1.2),
    (r"peloton", "appliance", "Peloton", 1.5), (r"octoprint|bambu|prusa", "appliance", None, 1.2),
    # printers
    (r"_ipps?\._tcp|_printer\._tcp|_pdl-datastream|_uscan|printdevicetype|\bprinter\b|laserjet|officejet|deskjet|"
     r"pagewide|\bepson\b|\bbrother\b|\bpixma\b|imageclass|lexmark|xerox|kyocera", "printer", None, 1.2),
    # NAS
    (r"synology|diskstation|qnap|\bqts\b|wd ?my ?cloud|truenas|freenas|unraid|asustor|terramaster|readynas",
     "nas", None, 1.5),
    # network gear
    (r"\beero\b|\borbi\b|\bdeco\b|unifi|ubiquiti|\bubnt\b|linksys|velop|nighthawk|asuswrt|openwrt|\bluci\b|"
     r"google ?wifi|nest ?wifi|plume|superpod|range ?extender|repeater|access ?point|wfadevice|"
     r"internetgatewaydevice|mikrotik|routeros", "network", None, 1),
    # consoles
    (r"playstation|\bps[345]\b", "console", "Sony PlayStation", 1.5), (r"\bxbox\b", "console", "Microsoft Xbox", 1.5),
    (r"nintendo", "console", "Nintendo", 1.5),
]
TEXT_RULES = [(re.compile(p, re.I), c, v, w) for p, c, v, w in TEXT_RULES]

# MAC-vendor rules: (pattern on the registered company name, category, display vendor, weight).
OUI_RULES = [
    (r"espressif", "generic_iot", "Espressif-based", 1.5), (r"tuya", "plug", "Tuya", 2),
    (r"hikvision", "camera", "Hikvision", 3), (r"dahua", "camera", "Dahua", 3), (r"xiongmai", "dvr", "Xiongmai (XMeye)", 3),
    (r"\bring\b", "camera", "Ring", 3), (r"wyze", "camera", "Wyze", 3), (r"arlo", "camera", "Arlo", 3),
    (r"reolink", "camera", "Reolink", 3), (r"amcrest", "camera", "Amcrest", 3), (r"lorex", "camera", "Lorex", 3),
    (r"ezviz", "camera", "EZVIZ", 3), (r"nanit|udisense", "camera", "Nanit", 3), (r"owlet", "camera", "Owlet", 3),
    (r"blink|immedia", "camera", "Blink (Amazon)", 3), (r"canary connect", "camera", "Canary", 3),
    (r"nest labs", "thermostat", "Google Nest", 1), (r"amazon", None, "Amazon", 0), (r"google", None, "Google", 0),
    (r"sonos", "speaker", "Sonos", 3), (r"bose", "speaker", "Bose", 2), (r"roku", "tv", "Roku", 3),
    (r"vizio", "tv", "Vizio", 3), (r"hisense", "tv", "Hisense", 2), (r"\btcl\b", "tv", "TCL", 2),
    (r"lg electronics|lg innotek", None, "LG", 0), (r"samsung", None, "Samsung", 0),
    (r"sony interactive", "console", "Sony PlayStation", 3), (r"nintendo", "console", "Nintendo", 3),
    (r"signify|philips lighting", "hub", "Philips Hue", 3), (r"lutron", "hub", "Lutron", 3),
    (r"ecobee", "thermostat", "ecobee", 3), (r"honeywell|resideo", "thermostat", "Honeywell / Resideo", 2),
    (r"irobot", "appliance", "iRobot", 3), (r"roborock", "appliance", "Roborock", 3), (r"ecovacs", "appliance", "Ecovacs", 3),
    (r"xiaomi", None, "Xiaomi", 0), (r"chamberlain", "lock", "Chamberlain myQ", 3),
    (r"august home|assa abloy|allegion|schlage|kwikset|spectrum brands", "lock", None, 2),
    (r"simplisafe", "lock", "SimpliSafe", 3), (r"vivint", "lock", "Vivint", 3),
    (r"tesla", "appliance", "Tesla", 2), (r"enphase|solaredge", "appliance", None, 3), (r"rachio", "appliance", "Rachio", 3),
    (r"whirlpool|electrolux|bsh haus|miele|haier|ge appliances", "appliance", None, 3), (r"peloton", "appliance", "Peloton", 3),
    (r"brother|seiko epson|canon|lexmark|xerox|kyocera|hp inc", "printer", None, 2), (r"hewlett", None, "HP", 0),
    (r"synology", "nas", "Synology", 3), (r"qnap", "nas", "QNAP", 3), (r"western digital", "nas", "Western Digital", 1),
    (r"ubiquiti", "network", "Ubiquiti", 2), (r"eero", "network", "eero", 3), (r"plume design", "network", "Plume", 3),
    (r"netgear|tp-link|asustek|linksys|belkin|d-link|zyxel|arris|sagemcom|technicolor|commscope|askey|actiontec|"
     r"calix|sercomm|mitrastar|mikrotik", "network", None, 0.8),
    (r"raspberry pi", "diy", "Raspberry Pi", 3),
    (r"apple", "personal", "Apple", 1.5),
    (r"intel corporate|dell|lenovo|microsoft|quanta|compal|wistron|pegatron|liteon|motorola|oneplus|huawei", "personal", None, 1),
    (r"shenzhen|guangzhou|beken|bouffalo|winner micro|hui zhou|chongqing", "generic_iot", None, 0.6),
    (r"texas instruments|silicon lab|nordic semi|microchip", "generic_iot", None, 0.6),
]
OUI_RULES = [(re.compile(p, re.I), c, v, w) for p, c, v, w in OUI_RULES]
NO_NAME_OUI = re.compile(r"shenzhen|guangzhou|beken|bouffalo|winner micro|realtek|azurewave|universal global|"
                         r"hui zhou|chongqing|espressif|tuya|texas instruments|silicon lab", re.I)

PORT_HINTS = {
    554: ("camera", 1.5, None), 8554: ("camera", 1.5, None), 8899: ("camera", 1.5, None),
    34567: ("dvr", 4, "Xiongmai (XMeye)"), 37777: ("camera", 4, "Dahua"),
    9999: ("plug", 4, "TP-Link Kasa"), 6668: ("plug", 4, "Tuya"), 55443: ("plug", 3, "Yeelight"),
    8060: ("tv", 3, "Roku"), 8008: ("tv", 0.5, None), 8009: ("tv", 0.5, None), 6466: ("tv", 2, None),
    5555: ("tv", 1, None), 1400: ("speaker", 3, "Sonos"), 4070: ("speaker", 1, None),
    62078: ("personal", 4, "Apple"), 3389: ("personal", 2, None), 445: ("personal", 0.5, None),
    9100: ("printer", 2, None), 631: ("printer", 1, None), 515: ("printer", 1.5, None),
    8123: ("hub", 3, "Home Assistant"), 1883: ("hub", 1.5, None), 9295: ("console", 2, "Sony PlayStation"), 3074: ("console", 2, "Microsoft Xbox"),
}

# HomeKit accessory category ids (from the 'ci' TXT record).
HAP_CI = {2: "hub", 3: "appliance", 4: "lock", 5: "plug", 6: "lock", 7: "plug", 8: "plug", 9: "thermostat",
          10: "generic_iot", 11: "lock", 12: "lock", 13: "generic_iot", 14: "generic_iot", 15: "plug",
          16: "network", 17: "camera", 18: "camera", 19: "appliance", 20: "thermostat", 21: "thermostat",
          22: "appliance", 23: "appliance", 28: "appliance", 29: "appliance", 30: "appliance", 31: "tv", 32: "tv",
          33: "network"}

WELL_SUPPORTED = {"Apple", "Google", "Google Nest", "Amazon", "Sonos", "Roku", "Ring", "ecobee", "Philips Hue",
                  "Lutron", "Microsoft Xbox", "Sony PlayStation", "Nintendo", "eero", "Arlo", "Samsung SmartThings"}
MAJOR_TV = {"Apple", "Google", "Amazon", "Roku", "NVIDIA", "Sony", "Samsung", "LG", "Vizio", "TCL", "Hisense",
            "Xiaomi", "Philips", "Panasonic"}
VENDOR_HISTORY = {
    "Hikvision": "Hikvision has had critical flaws that let attackers take over cameras with no password "
                 "(e.g. CVE-2021-36260), and the US FCC barred new authorisations of its equipment in 2022.",
    "Dahua": "Dahua has had authentication-bypass flaws (e.g. CVE-2021-33044) and was included in the US FCC's "
             "2022 equipment ban.",
    "Xiongmai (XMeye)": "Xiongmai cameras/DVRs made up much of the 2016 Mirai botnet; many models never got fixes.",
}
LEGACY_SERVER = re.compile(r"\bboa/|goahead|uc-httpd|thttpd|mini_httpd|micro_httpd|rompager|\bwebs\b", re.I)
OPEN_CONTROL_PAGE = re.compile(r"tasmota|esphome|\bwled\b|openbeken|octoprint", re.I)


# Brand names to pull out of any clue when no rule named the maker.
BRANDS = [(r"\bhp\b|hewlett", "HP"), (r"\bbrother\b", "Brother"), (r"\bepson\b", "Epson"), (r"\bcanon\b", "Canon"),
          (r"lexmark", "Lexmark"), (r"xerox", "Xerox"), (r"kyocera", "Kyocera"), (r"samsung", "Samsung"),
          (r"\blg\b", "LG"), (r"\bsony\b", "Sony"), (r"philips", "Philips"), (r"panasonic", "Panasonic"),
          (r"\bsharp\b", "Sharp"), (r"netgear", "Netgear"), (r"tp-?link", "TP-Link"), (r"\basus", "ASUS"),
          (r"linksys", "Linksys"), (r"ubiquiti|unifi", "Ubiquiti"), (r"d-link", "D-Link"), (r"synology", "Synology"),
          (r"qnap", "QNAP"), (r"\bdell\b", "Dell"), (r"lenovo|thinkpad", "Lenovo"), (r"microsoft|surface", "Microsoft"),
          (r"\bacer\b", "Acer"), (r"\bmsi\b", "MSI"), (r"\bapple\b", "Apple"), (r"google", "Google"),
          (r"amazon", "Amazon"), (r"motorola|\bmoto\b", "Motorola"), (r"oneplus", "OnePlus"), (r"xiaomi|redmi", "Xiaomi"),
          (r"huawei", "Huawei"), (r"galaxy|\bsm-[a-z]\d", "Samsung"), (r"\bpixel\b", "Google"), (r"\bzte\b", "ZTE"), (r"arris|surfboard", "Arris"), (r"eero", "eero"),
          (r"\bbose\b", "Bose"), (r"denon", "Denon"), (r"yamaha", "Yamaha"), (r"onkyo", "Onkyo"), (r"vizio", "Vizio"),
          (r"hisense", "Hisense"), (r"\btcl\b", "TCL"), (r"\bnvidia\b", "NVIDIA"), (r"\bgarmin\b", "Garmin"),
          (r"\bfitbit\b", "Fitbit"), (r"\bbambu", "Bambu Lab"), (r"\bprusa", "Prusa")]
BRANDS = [(re.compile(p, re.I), b) for p, b in BRANDS]
# Companies that make network chips for other brands: their name says little about the product.
CHIP_MAKER = re.compile(r"intel corporate|espressif|realtek|azurewave|liteon|lite-on|murata|universal global|"
                        r"hon hai|foxconn|quanta|compal|wistron|pegatron|mediatek|qualcomm|broadcom|cypress|"
                        r"texas instruments|silicon lab|beken|bouffalo|winner micro|amlogic|rockchip|allwinner", re.I)
CHIP_VENDORS = {"Espressif-based"}


def device_signals(dev):
    """Every human-readable clue we have about a device, tagged by where it came from."""
    sig = []
    add = lambda src, txt: txt and sig.append((src, str(txt)))
    add("label", dev.get("user_label"))
    add("hostname", dev.get("hostname"))
    add("hostname", (dev.get("netbios") or {}).get("name"))
    m = dev.get("mdns") or {}
    for h in m.get("hostnames", []):
        add("hostname", h)
    for s in m.get("services", []):
        add("mdns", s)
    for i in m.get("instances", []):
        add("mdns", i)
    for k, v in (m.get("txt") or {}).items():
        if k != "ci":
            add("mdns", v)
    u = dev.get("upnp") or {}
    add("upnp", u.get("server"))
    for t in u.get("types", []):
        add("upnp", t)
    for k, v in (u.get("description") or {}).items():
        if k not in ("location", "softwareVersion", "displayVersion", "firmwareVersion"):
            add("upnp", " ".join(v) if isinstance(v, list) else v)
    w = dev.get("wsd") or {}
    for t in w.get("types", []):
        add("wsd", t)
    for sc in w.get("scopes", []):
        add("wsd", sc)
    for info in (dev.get("web") or {}).values():
        if info:
            for k in ("title", "server", "realm"):
                add("http", info.get(k))
    for r in (dev.get("rtsp") or {}).values():
        if r:
            add("rtsp", r.get("server"))
    if dev.get("roku"):
        add("roku", "roku " + str(dev["roku"].get("model") or ""))
    if dev.get("shelly"):
        add("shelly", "shelly " + str(dev["shelly"].get("model") or ""))
    ipp = dev.get("ipp") or {}
    add("mdns", ipp.get("printer-make-and-model"))
    if ipp:
        add("mdns", "printer")
    return sig


def classify(dev):
    """Best guess at what a device is: category, vendor, model, friendly name, confidence, evidence."""
    scores, vendors, evidence = collections.Counter(), collections.Counter(), []
    sig = device_signals(dev)
    for src, text in sig:
        for rx, cat, vendor, w in TEXT_RULES:
            if rx.search(text):
                pts = SRC_W.get(src, 1) * w
                scores[cat] += pts
                if vendor:
                    vendors[vendor] += pts
                evidence.append(f"{src}: {text[:70]}")
    ov = dev.get("oui_vendor")
    if ov:
        evidence.append(f"MAC maker: {ov}")
        for rx, cat, vendor, w in OUI_RULES:
            if rx.search(ov):
                if cat:
                    scores[cat] += w
                if vendor:
                    vendors[vendor] += max(w, 0.5)
                break
    if mac_is_randomized(dev.get("mac")):
        scores["personal"] += 1.5
        evidence.append("private (randomised) Wi-Fi address: typical of phones, tablets and laptops")
    for p in dev.get("ports", []):
        if p in PORT_HINTS:
            cat, w, vendor = PORT_HINTS[p]
            scores[cat] += w
            if vendor:
                vendors[vendor] += w
            evidence.append(f"port {p} ({port_info(p)[0]})")
    ci = (dev.get("mdns") or {}).get("txt", {}).get("ci")
    if ci and ci.isdigit() and int(ci) in HAP_CI:
        scores[HAP_CI[int(ci)]] += 5
        evidence.append(f"Apple HomeKit accessory type {ci}")

    if scores:
        cat, top = scores.most_common(1)[0]
    else:
        cat, top = "unknown", 0
    ranked = [v for v, _ in vendors.most_common()]
    vendor = next((v for v in ranked if v not in CHIP_VENDORS), ranked[0] if ranked else None)
    desc = (dev.get("upnp") or {}).get("description") or {}
    if (not vendor or vendor in CHIP_VENDORS) and desc.get("manufacturer"):
        vendor = desc["manufacturer"]
    if not vendor or vendor in CHIP_VENDORS:
        for _, text in sig:
            b = next((b for rx, b in BRANDS if rx.search(text)), None)
            if b:
                vendor = b
                break
    vendor_from_oui_only = not vendor and bool(ov)
    if not vendor and ov:
        short = re.sub(r"[,.]?\s*(inc|ltd|llc|co|corp|corporate|corporation|limited|gmbh|technologies|technology|"
                       r"electronics?|digital)\b.*$", "", ov, flags=re.I).strip() or ov
        vendor = f"{short} (network chip; brand unknown)" if CHIP_MAKER.search(ov) else short
    if cat == "tv" and (5555 in dev.get("ports", []) or any("android" in t.lower() for _, t in sig)) \
            and vendor not in MAJOR_TV:
        cat = "tvbox"

    txt = (dev.get("mdns") or {}).get("txt", {})
    model = best_model(dev)
    instances = sorted((dev.get("mdns") or {}).get("instances", []), key=len)
    name = dev.get("user_label") or desc.get("friendlyName") or (dev.get("roku") or {}).get("name") \
        or txt.get("fn") or (dev.get("shelly") or {}).get("name") or (instances[0] if instances else None) \
        or dev.get("hostname")
    conf = "high" if top >= 4 else "medium" if top >= 2 else "low"
    return {"category": cat, "vendor": vendor, "vendor_from_oui_only": vendor_from_oui_only,
            "model": (model or None) and str(model)[:60], "name": name and str(name)[:60],
            "confidence": conf, "evidence": list(dict.fromkeys(evidence))[:12]}


def assess(dev, cls, data, forwards):
    """Risk score 0-100 for one device, with reasons, specific actions and good points."""
    cat = cls["category"]
    label, icon, base, sensors, why, std_actions = CATS[cat]
    reasons, actions, good = [], [], []
    score = base
    if why:
        reasons.append(why)
    ports = set(dev.get("ports", []))

    specific = []

    def hit(points, reason, action=None):
        nonlocal score
        score += points
        if action:
            specific.append(reason)
        reasons.append(reason)
        if action:
            actions.append(action)

    tel = sorted(ports & {23, 2323})
    if tel:
        hit(45, f"Telnet is open (port {', '.join(map(str, tel))}): the classic way botnets like Mirai take over gadgets.",
            "Turn off Telnet in its settings and update its firmware; if Telnet can't be turned off, replace the device.")
    if 5555 in ports:
        hit(45, "Android debugging (ADB) is open with no password: anyone on the network can take full control.",
            "Turn off 'USB/ADB debugging' in Developer options; if it's an off-brand box, replace it.")
    fw = forwards.get(dev["ip"], [])
    if fw:
        lst = ", ".join(f"{m['external']}/{m['protocol']}" for m in fw[:5])
        hit(40, f"It has opened port(s) {lst} on the router to the INTERNET via UPnP, so anyone online can reach it.",
            "Remove that port forward (turn off UPnP on the router if nothing needs it) and update the device.")
    for port, r in (dev.get("rtsp") or {}).items():
        if r and r.get("open"):
            hit(35, f"Its video stream (RTSP, port {port}) plays WITHOUT a password: anyone on the Wi-Fi can watch.",
                "Turn on a password for the video stream (RTSP/ONVIF) in the camera's settings, or turn RTSP off.")
        elif r and r.get("protected"):
            good.append(f"Its video stream (port {port}) requires a password.")
    mq = dev.get("mqtt")
    if mq and mq.get("anonymous_allowed"):
        hit(30, "Its MQTT smart-home messaging accepts anyone without a password: they can read sensors and send commands.",
            "Require a username and password on the MQTT broker.")
    elif mq:
        good.append("Its MQTT messaging requires a password.")
    sh = dev.get("shelly")
    if sh and sh.get("auth") is False:
        hit(20, "Its control page has no password ('restrict login' is off), so anyone on the Wi-Fi can switch it or change its settings.",
            "In the Shelly app or web page, turn on 'Restrict login' with a password.")
    elif sh and sh.get("auth"):
        good.append("Its control page requires a password.")
    for port, info in (dev.get("web") or {}).items():
        if info and info.get("status") == 200 and OPEN_CONTROL_PAGE.search(info.get("title") or ""):
            hit(20, f"Its control page (port {port}, '{info['title']}') opens without a password.",
                "Set a web/admin password in its settings.")
            break
    if 9999 in ports:
        hit(15, "It runs the old Kasa protocol: anyone on the Wi-Fi can switch it on/off without a password.",
            "Update it in the Kasa/Tapo app; newer firmware closes this.")
    if 1080 in ports:
        hit(30, "It runs an open proxy, which is unusual and sometimes a sign of malware.",
            "Factory-reset it, update it, and if the proxy is still there, replace it.")
    if 21 in ports:
        hit(10, "Unencrypted file transfer (FTP) is on.", "Turn off FTP in its settings.")
    if 3389 in ports or 5900 in ports:
        hit(15, "Remote-control service (RDP/VNC) is reachable.", "Turn off remote desktop/screen sharing if unused.")
    if cls["vendor"] in VENDOR_HISTORY:
        hit(15, VENDOR_HISTORY[cls["vendor"]],
            "Check its firmware is the latest; if this model no longer gets updates, plan to replace it.")
    servers = [i.get("server") for i in (dev.get("web") or {}).values() if i and i.get("server")]
    legacy = [s for s in servers if LEGACY_SERVER.search(s)]
    if legacy:
        hit(15, f"It runs an old embedded web server ({legacy[0]}) that is commonly unpatched.")
    if cat in ("camera", "dvr", "nas", "network", "printer") and (ports & {80, 8080}) and not (ports & {443, 8443}):
        hit(5, "Its settings page has no encryption, so its password crosses the network in plain text.")
    if cat in ("unknown", "generic_iot") or cls["confidence"] == "low":
        hit(10, "We couldn't confirm exactly what it is, so we can't tell if it's being kept updated.")
    no_name = cls["vendor"] is None or (cls["vendor_from_oui_only"] and NO_NAME_OUI.search(dev.get("oui_vendor") or ""))
    if cat in ("camera", "dvr", "plug", "generic_iot", "tvbox") and no_name:
        hit(10, "It appears to be a no-name/white-label product; these often get few or no security updates.")
    if cat in IOT_CATS and cat != "network":
        hit(10, "It shares the network with the household's computers and phones, so if it's hacked it can reach them.")
    if cls["vendor"] in WELL_SUPPORTED:
        score -= 8
        good.append(f"Made by {cls['vendor']}, which ships regular automatic security updates.")
    svc = " ".join((dev.get("mdns") or {}).get("services", []))
    if "_matter" in svc:
        score -= 5
        good.append("Supports Matter, a modern smart-home standard with built-in security requirements.")
    if "_hap." in svc:
        score -= 3
        good.append("Works with Apple Home (HomeKit), which requires encrypted, authenticated control.")
    fw = dev.get("firmware") or {}
    if fw.get("update_available"):
        hit(15, f"The device reports an update waiting ({fw.get('version') or 'current'} → {fw.get('new_version') or 'newer'}).",
            "Install the waiting update from its app or web page, and turn on automatic updates if offered.")
    bd = build_date(fw.get("version"))
    if bd and (dt.date.today() - bd).days > 730 and not fw.get("update_available"):
        hit(10, f"Its firmware was built {bd.isoformat()}, over {(dt.date.today() - bd).days // 365} years ago.",
            "Check the maker's app or support page for newer firmware; if there is none, the model may be abandoned.")
    elif fw.get("version") and not fw.get("update_available") and bd:
        good.append(f"Firmware is recent ({fw['version']}).")
    kev = dev.get("kev") or []
    strong = [m for m in kev if m["strength"] == "model"]
    if strong:
        ids = ", ".join(m["cve"] for m in strong[:3])
        hit(25, f"This model appears in CISA's list of flaws attackers are actively exploiting ({ids}"
                f"{' …' if len(strong) > 3 else ''}){' — some used in ransomware' if any(m['ransomware'] for m in strong) else ''}.",
            "Update the firmware now; if the maker no longer supports this model, replace it.")
    elif kev:
        hit(8, f"{len(kev)} actively exploited flaw(s) are listed for {cls['vendor']} products of this kind "
               f"(latest added {kev[0]['date']}); this exact model wasn't named.",
            "Make sure the firmware is current.")
    roku = dev.get("roku") or {}
    if roku.get("developer_mode"):
        hit(10, "Roku developer mode is switched on.", "Turn off developer mode unless someone is building Roku apps.")

    score = max(0, min(100, score))
    tier = "critical" if score >= 70 else "high" if score >= 50 else "medium" if score >= 30 else "low"
    for a in std_actions:
        if a not in actions:
            actions.append(a)
    return {"score": score, "tier": tier, "reasons": reasons, "actions": actions[:6], "good": good,
            "sensors": sensors, "specific_problems": len(specific)}


def make_model(cls):
    """'Make Model' without repeating the make, and without chip-maker guesses."""
    v, m = cls.get("vendor"), cls.get("model")
    if v and cls.get("vendor_from_oui_only") and "network chip" in v:
        v = None
    if v and m and m.lower().startswith(v.lower()):
        return m
    return " ".join(x for x in (v, m) if x)


def advisory_link(cls):
    q = " ".join(x for x in (cls.get("vendor"), cls.get("model")) if x)
    if not q or cls.get("vendor_from_oui_only"):
        return None
    return "https://duckduckgo.com/?q=" + urllib.parse.quote(q + " firmware update security advisory")


# --- NetBIOS names (Windows PCs, NAS boxes, some printers) ---
def netbios_name(ip):
    """Ask a device for its Windows network name (NBSTAT node status). Read-only."""
    q = struct.pack(">HHHHHH", 0x1337, 0, 1, 0, 0, 0) + b"\x20" + b"CK" + b"A" * 30 + b"\x00" + \
        struct.pack(">HH", 0x21, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(1.0)
    try:
        s.sendto(q, (ip, 137))
        data, _ = s.recvfrom(2048)
    except OSError:
        return None
    finally:
        s.close()
    try:
        off = 12 + 34 + 4 + 4 + 2  # header, name, type/class, ttl, rdlength
        n = data[off]
        names, group = [], None
        for i in range(n):
            e = data[off + 1 + i * 18: off + 1 + (i + 1) * 18]
            nm, suffix, flags = e[:15].decode("ascii", "replace").strip(), e[15], struct.unpack(">H", e[16:18])[0]
            if flags & 0x8000:
                group = group or nm
            elif suffix == 0x00:
                names.append(nm)
        return {"name": names[0] if names else None, "workgroup": group}
    except (IndexError, struct.error):
        return None


# ------------------------------------------------ firmware / software versions
def shelly_firmware(ip, gen2=False):
    """Shelly devices say which firmware they run and whether an update is waiting."""
    if not gen2:
        res = http_get(f"http://{ip}/ota", timeout=2, limit=4000)
        if res and res[0] == 200:
            try:
                j = json.loads(res[2])
                return {"version": j.get("old_version"), "update_available": bool(j.get("has_update")),
                        "new_version": j.get("new_version") if j.get("has_update") else None, "source": "Shelly /ota"}
            except ValueError:
                pass
    res = http_get(f"http://{ip}/rpc/Sys.GetStatus", timeout=2, limit=8000)
    if res and res[0] == 200:
        try:
            j = json.loads(res[2])
            stable = (j.get("available_updates") or {}).get("stable") or {}
            return {"version": None, "update_available": bool(stable.get("version")),
                    "new_version": stable.get("version"), "source": "Shelly Sys.GetStatus"}
        except ValueError:
            pass
    return None


def cast_firmware(ip):
    """Google Cast devices report their build on port 8008 (older firmware) - harmless if it fails."""
    res = http_get(f"http://{ip}:8008/setup/eureka_info?params=version,name,build_info", timeout=2, limit=8000)
    if not res or res[0] != 200:
        return None
    try:
        j = json.loads(res[2])
    except ValueError:
        return None
    b = j.get("build_info") or {}
    ver = b.get("cast_build_revision") or j.get("cast_build_revision") or j.get("build_version")
    return {"version": str(ver), "source": "Google Cast"} if ver else None


def ipp_attributes(ip, port=631):
    """Ask a printer (IPP Get-Printer-Attributes) for its make/model and firmware version. Read-only."""
    def attr(tag, name, value):
        n, v = name.encode(), value.encode()
        return bytes([tag]) + struct.pack(">H", len(n)) + n + struct.pack(">H", len(v)) + v
    wanted = ["printer-make-and-model", "printer-firmware-string-version", "printer-firmware-version",
              "printer-info", "printer-device-id"]
    for path in ("/ipp/print", "/ipp", "/"):
        body = struct.pack(">HHI", 0x0200, 0x000B, 1) + b"\x01"
        body += attr(0x47, "attributes-charset", "utf-8") + attr(0x48, "attributes-natural-language", "en")
        body += attr(0x45, "printer-uri", f"ipp://{ip}:{port}{path}")
        body += attr(0x44, "requested-attributes", wanted[0])
        for w in wanted[1:]:
            body += attr(0x44, "", w)
        body += b"\x03"
        req = urllib.request.Request(f"http://{ip}:{port}{path}", data=body,
                                     headers={"Content-Type": "application/ipp", **UA})
        try:
            with LOCAL.open(req, timeout=3) as r:
                data = r.read(65536)
        except Exception:
            continue
        out = parse_ipp(data)
        if out:
            return out
    return None


def parse_ipp(data):
    out, i, last = {}, 8, None
    try:
        while i < len(data):
            tag = data[i]
            i += 1
            if tag == 0x03:
                break
            if tag < 0x10:  # delimiter tag (operation/printer attributes group)
                continue
            nlen = struct.unpack(">H", data[i:i + 2])[0]
            name = data[i + 2:i + 2 + nlen].decode("utf-8", "replace")
            i += 2 + nlen
            vlen = struct.unpack(">H", data[i:i + 2])[0]
            val = data[i + 2:i + 2 + vlen]
            i += 2 + vlen
            name = name or last
            last = name
            if 0x41 <= tag <= 0x49 and name and name not in out:  # text / name / keyword values
                out[name] = val.decode("utf-8", "replace")[:120]
    except (struct.error, IndexError):
        pass
    return out or None


def build_date(version):
    """Many firmware strings embed a build date, e.g. Shelly '20230913-112003/v1.14.0'."""
    m = re.search(r"(20[12]\d)(0[1-9]|1[0-2])([0-3]\d)", str(version or ""))
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def collect_firmware(dev):
    """Best firmware/software version we can read for a device, plus whether the device says an update waits."""
    fw = None
    sh = dev.get("shelly")
    if sh:
        fw = shelly_firmware(dev["ip"], gen2=bool(sh.get("gen2"))) or {}
        fw["version"] = fw.get("version") or sh.get("fw")
        fw.setdefault("source", "Shelly")
    elif dev.get("roku") and dev["roku"].get("software"):
        fw = {"version": dev["roku"]["software"], "source": "Roku"}
    elif dev.get("ipp") and (dev["ipp"].get("printer-firmware-string-version") or dev["ipp"].get("printer-firmware-version")):
        fw = {"version": dev["ipp"].get("printer-firmware-string-version") or dev["ipp"].get("printer-firmware-version"),
              "source": "printer (IPP)"}
    elif dev.get("cast_fw"):
        fw = dev["cast_fw"]
    else:
        desc = (dev.get("upnp") or {}).get("description") or {}
        if desc.get("softwareVersion"):
            fw = {"version": desc["softwareVersion"], "source": "UPnP description"}
    if fw and fw.get("version"):
        d = build_date(fw["version"])
        fw["build_date"] = d.isoformat() if d else None
    return fw if fw and (fw.get("version") or fw.get("update_available")) else None


# ------------------------------------------------ internet-side exposure
def fetch_json(url, timeout=10):
    """Outside-world lookups (public IP, InternetDB, CISA). Uses the system's normal proxy settings."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Homenet)", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def public_ip():
    for url in ("https://api.ipify.org?format=json", "https://api64.ipify.org?format=json"):
        try:
            ip = fetch_json(url, 8).get("ip")
            if ip and ipaddress.ip_address(ip).version == 4:
                return ip
        except Exception:
            continue
    return None


def internetdb(ip):
    """Shodan InternetDB: what Shodan's scanners have seen on this IP (free, no key, no scan is sent)."""
    try:
        return fetch_json(f"https://internetdb.shodan.io/{ip}", 10)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"ports": [], "vulns": [], "cpes": [], "hostnames": [], "tags": [], "not_found": True}
        return {"error": f"HTTP {e.code}"}
    except Exception as e:
        return {"error": e.__class__.__name__}


def upnp_wan_ip(location):
    """The router's own internet-side address (to spot carrier-grade NAT)."""
    if not location.lower().startswith(("http://", "https://")):
        return None
    res = http_get(location)
    if not res or res[0] != 200:
        return None
    base = re.match(r"(https?://[^/]+)", location).group(1)
    for svc in re.findall(r"<(?:\w+:)?service>(.*?)</(?:\w+:)?service>", res[2], re.S):
        stype = (re.search(r"<(?:\w+:)?serviceType>\s*([^<]+?)\s*<", svc) or [None, ""])[1]
        ctrl = (re.search(r"<(?:\w+:)?controlURL>\s*([^<]+?)\s*<", svc) or [None, ""])[1]
        if not ("WANIPConnection" in stype or "WANPPPConnection" in stype) or not ctrl:
            continue
        url = ctrl if ctrl.startswith("http") else base + ("" if ctrl.startswith("/") else "/") + ctrl
        if not _same_device_url(url, location):
            continue
        body = (f'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
                f's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
                f'<u:GetExternalIPAddress xmlns:u="{stype}"/></s:Body></s:Envelope>')
        req = urllib.request.Request(url, data=body.encode(), headers={
            "Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": f'"{stype}#GetExternalIPAddress"'})
        try:
            with LOCAL.open(req, timeout=3) as r:
                m = re.search(r"<NewExternalIPAddress>([^<]*)<", r.read().decode("utf-8", "replace"))
                return m.group(1) if m else None
        except Exception:
            return None
    return None


def exposure_check(gw_locations):
    out = {"public_ip": public_ip(), "wan_ip": None, "cgnat": False}
    for loc in sorted(gw_locations or []):
        out["wan_ip"] = upnp_wan_ip(loc)
        if out["wan_ip"]:
            break
    if out["wan_ip"]:
        try:
            w = ipaddress.ip_address(out["wan_ip"])
            out["cgnat"] = w.is_private or w in ipaddress.ip_network("100.64.0.0/10")
        except ValueError:
            pass
    if out["public_ip"]:
        out["internetdb"] = internetdb(out["public_ip"])
    return out


# ------------------------------------------------ CISA Known Exploited Vulnerabilities
KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"


def load_kev(offline=False, max_age_days=7):
    """CISA's list of vulnerabilities attackers are actively exploiting. Cached for a week."""
    path = os.path.join(OUI_DIR, "kev.json")
    fresh = os.path.exists(path) and time.time() - os.path.getmtime(path) < max_age_days * 86400
    if not fresh and not offline:
        try:
            log("Downloading CISA's list of actively exploited vulnerabilities ...")
            j = fetch_json(KEV_URL, 30)
            if j.get("vulnerabilities"):
                os.makedirs(OUI_DIR, exist_ok=True)
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(j, fh)
        except Exception as e:
            log(f"  couldn't download ({e.__class__.__name__}); using cached copy if any")
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except ValueError:
            pass
    return None


# ------------------------------------------------ guest / IoT network isolation test
def guest_isolation_test(main):
    """Run while this laptop is on the GUEST/IoT network: can it reach devices on the main network?
    Uses only connections to ports the main scan already found open, plus ping."""
    me = local_ip()
    gw, prefix = gateway_and_prefix(me)
    wifi = wifi_info()
    main_net = ipaddress.ip_network(main["network"])
    res = {"guest_ip": me, "guest_gateway": gw, "guest_ssid": wifi.get("ssid"),
           "same_subnet": ipaddress.ip_address(me) in main_net, "reachable": [], "router_admin_reachable": [],
           "guest_peers": [], "mdns_seen_from_main": []}
    if wifi.get("ssid") and wifi.get("ssid") == (main.get("wifi") or {}).get("ssid"):
        res["warning"] = "The laptop still seems to be on the main Wi-Fi network; the test result is not meaningful."
    targets = [d for d in main["devices"] if d["ip"] not in (main["gateway"], main["my_ip"])]

    def try_dev(d):
        hits = [p for p in d.get("ports", [])[:6] if tcp_open(d["ip"], int(p), timeout=1.0)]
        return d, hits, (ping(d["ip"]) if not hits else True)
    with cf.ThreadPoolExecutor(32) as ex:
        for d, hits, pinged in ex.map(try_dev, targets):
            if hits or pinged:
                res["reachable"].append({"ip": d["ip"], "ports": hits, "ping": bool(pinged),
                                         "name": d.get("hostname") or d.get("mac") or d["ip"]})
    if main["gateway"]:
        for p in (80, 443, 8080, 8443):
            if tcp_open(main["gateway"], p, timeout=1.5):
                res["router_admin_reachable"].append(p)
    if gw and prefix and prefix >= 22:
        gnet = ipaddress.ip_network(f"{me}/{prefix}", strict=False)
        if gnet != main_net:
            others = [str(h) for h in list(gnet.hosts())[:1024] if str(h) not in (me, gw)]
            with cf.ThreadPoolExecutor(128) as ex:
                res["guest_peers"] = [ip for ip, ok in zip(others, ex.map(ping, others)) if ok][:50]
    try:
        seen = mdns_discover(me, 3.0)
        res["mdns_seen_from_main"] = sorted(ip for ip in seen if ipaddress.ip_address(ip) in main_net)
    except OSError:
        pass
    res["isolated"] = not res["reachable"] and not res.get("warning")
    return res


# Apple model identifiers -> plain names (the rest of the identifier is kept, e.g. "MacBook Pro (MacBookPro18,1)")
APPLE_MODELS = [("AppleTV", "Apple TV"), ("AudioAccessory", "HomePod"), ("MacBookPro", "MacBook Pro"),
                ("MacBookAir", "MacBook Air"), ("Macmini", "Mac mini"), ("iMac", "iMac"), ("MacPro", "Mac Pro"),
                ("Mac", "Mac"), ("iPhone", "iPhone"), ("iPad", "iPad"), ("Watch", "Apple Watch")]


def pretty_model(m):
    if not m:
        return m
    for pre, nice in APPLE_MODELS:
        if re.fullmatch(pre + r"\d+,\d+", m):
            return f"{nice} ({m})"
    return m


def best_model(dev):
    """Most specific model string from any source."""
    desc = (dev.get("upnp") or {}).get("description") or {}
    txt = (dev.get("mdns") or {}).get("txt", {})
    cands = [(dev.get("roku") or {}).get("model"), (dev.get("shelly") or {}).get("model"),
             (dev.get("ipp") or {}).get("printer-make-and-model")]
    mn, num = desc.get("modelName"), desc.get("modelNumber")
    if mn:
        cands.append(mn if not num or num in mn else f"{mn} {num}")
    cands += [txt.get(k) for k in ("md", "model", "ty", "am", "usb_mdl", "rpmd", "product")]
    for sc in (dev.get("wsd") or {}).get("scopes", []):
        if sc.startswith("hardware: "):
            cands.append(sc[10:])
    for c in cands:
        if c and str(c).strip() and str(c).lower() not in ("unknown", "none", "n/a"):
            return pretty_model(str(c).strip())[:60]
    return None


# ================================================================ interview
# ------------------------------------------------ Wi-Fi survey: neighbours, lookalikes, channels, WPS, signal
def _nmcli_split(line):
    """nmcli -t escapes ':' inside values as '\\:'."""
    out, cur, esc = [], "", False
    for ch in line:
        if esc:
            cur, esc = cur + ch, False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            out.append(cur)
            cur = ""
        else:
            cur += ch
    return out + [cur]


def _band(ch, freq=None):
    try:
        f = float(re.sub(r"[^\d.]", "", str(freq or "")) or 0)
    except ValueError:
        f = 0
    if f:
        return "2.4" if f < 3000 else "6" if f >= 5925 else "5"
    return "2.4" if ch and ch <= 14 else "5" if ch else None


def _int(x):
    m = re.search(r"-?\d+", str(x or ""))
    return int(m.group()) if m else None


def pct_to_dbm(p):
    return round(p / 2 - 100) if p is not None else None


def wifi_survey(mac_raw=None):
    """Networks this laptop can hear. Uses the operating system's own Wi-Fi list (no special access, nothing sent)."""
    nets = []
    if SYSTEM == "Linux":
        out = run(["nmcli", "-t", "-f", "IN-USE,BSSID,SSID,CHAN,FREQ,SIGNAL,SECURITY", "dev", "wifi", "list"], timeout=20)
        for line in out.splitlines():
            p = _nmcli_split(line)
            if len(p) < 7:
                continue
            ch = _int(p[3])
            nets.append({"ssid": p[2] or None, "bssid": p[1].lower() or None, "channel": ch, "band": _band(ch, p[4]),
                         "dbm": pct_to_dbm(_int(p[5])), "security": p[6] or "Open", "connected": p[0].strip() == "*"})
    elif SYSTEM == "Windows":
        out = run(["netsh", "wlan", "show", "networks", "mode=bssid"], timeout=20)
        ssid = auth = None
        cur = None
        for line in out.splitlines():
            m = re.match(r"^SSID \d+\s*:\s*(.*)$", line)
            if m:
                ssid, auth = m.group(1).strip() or None, None
                continue
            m = re.match(r"^\s+Authentication\s*:\s*(.+)$", line)
            if m:
                auth = m.group(1).strip()
                continue
            m = re.match(r"^\s+BSSID \d+\s*:\s*(\S+)", line)
            if m:
                cur = {"ssid": ssid, "bssid": m.group(1).lower(), "channel": None, "band": None, "dbm": None,
                       "security": auth, "connected": False}
                nets.append(cur)
                continue
            if cur is None:
                continue
            m = re.match(r"^\s+Signal\s*:\s*(\d+)%", line)
            if m:
                cur["dbm"] = pct_to_dbm(int(m.group(1)))
            m = re.match(r"^\s+Channel\s*:\s*(\d+)", line)
            if m:
                cur["channel"] = int(m.group(1))
                cur["band"] = cur["band"] or _band(cur["channel"])
            m = re.match(r"^\s+Band\s*:\s*([\d.]+)\s*GHz", line)
            if m:
                cur["band"] = m.group(1)
    elif SYSTEM == "Darwin":
        out = mac_raw or run(["system_profiler", "SPAirPortDataType"], timeout=30)
        section = None
        cur = None
        for line in out.splitlines():
            if "Current Network Information:" in line:
                section = "cur"
                continue
            if "Other Local Wi-Fi Networks:" in line:
                section = "other"
                continue
            if section is None:
                continue
            ind = len(line) - len(line.lstrip())
            m = re.match(r"^\s+(.+?):\s*$", line)
            if m and ind <= 12 and ind >= 10:
                name = m.group(1).strip()
                cur = {"ssid": None if "redacted" in name.lower() else name, "bssid": None, "channel": None, "band": None,
                       "dbm": None, "security": None, "connected": section == "cur"}
                nets.append(cur)
                continue
            if cur is None:
                continue
            if ind < 10 and line.strip():
                section, cur = None, None  # left the Wi-Fi block (e.g. next interface)
                continue
            m = re.search(r"Channel:\s*(\d+)(?:\s*\((\d+(?:\.\d+)?)GHz)?", line)
            if m:
                cur["channel"] = int(m.group(1))
                cur["band"] = {"2": "2.4"}.get(m.group(2), m.group(2)) or _band(cur["channel"])
            m = re.search(r"Security:\s*(.+)", line)
            if m:
                cur["security"] = m.group(1).strip()
            m = re.search(r"Signal / Noise:\s*(-?\d+) dBm", line)
            if m:
                cur["dbm"] = int(m.group(1))
    return [n for n in nets if n.get("channel") or n.get("ssid")]


def _wifi_iface():
    if SYSTEM != "Linux":
        return None
    m = re.search(r"Interface (\S+)", run(["iw", "dev"]))
    return m.group(1) if m else None


def wifi_signal():
    """Signal of the network this laptop is connected to, in dBm (approximate where the OS only gives a percentage)."""
    if SYSTEM == "Linux":
        iface = _wifi_iface()
        if iface:
            m = re.search(r"signal:\s*(-?\d+)\s*dBm", run(["iw", "dev", iface, "link"]))
            if m:
                return int(m.group(1))
        try:
            with open("/proc/net/wireless") as fh:
                for line in fh.read().splitlines()[2:]:
                    parts = line.split()
                    if len(parts) > 3:
                        v = float(parts[3].rstrip("."))
                        if v < 0:
                            return round(v)
        except OSError:
            pass
        for line in run(["nmcli", "-t", "-f", "IN-USE,SIGNAL", "dev", "wifi"]).splitlines():
            p = _nmcli_split(line)
            if len(p) >= 2 and p[0].strip() == "*":
                return pct_to_dbm(_int(p[1]))
    elif SYSTEM == "Windows":
        out = run(["netsh", "wlan", "show", "interfaces"])
        m = re.search(r"^\s*Rssi\s*:\s*(-?\d+)", out, re.M)
        if m:
            return int(m.group(1))
        m = re.search(r"^\s*Signal\s*:\s*(\d+)%", out, re.M)
        if m:
            return pct_to_dbm(int(m.group(1)))
    elif SYSTEM == "Darwin":
        out = run(["system_profiler", "SPAirPortDataType"], timeout=30)
        cur = out.split("Current Network Information:", 1)
        if len(cur) == 2:
            m = re.search(r"Signal / Noise:\s*(-?\d+) dBm", cur[1])
            if m:
                return int(m.group(1))
    return None


def ping_stats(ip, n=5):
    """Round-trip times to the router: shows whether a weak spot actually drops packets."""
    if SYSTEM == "Windows":
        cmd = ["ping", "-n", str(n), "-w", "1000", ip]
    elif SYSTEM == "Darwin":
        cmd = ["ping", "-c", str(n), "-i", "0.2", "-W", "1000", ip]
    else:
        cmd = ["ping", "-c", str(n), "-i", "0.2", "-W", "1", ip]
    out = run(cmd, timeout=n * 2 + 5)
    times = [float(t.replace("<", "")) for t in re.findall(r"time[=<]\s*([\d.]+)\s*ms", out)]
    return {"sent": n, "received": len(times), "avg_ms": round(sum(times) / len(times), 1) if times else None,
            "max_ms": round(max(times), 1) if times else None}


def signal_word(dbm):
    if dbm is None:
        return "unknown", "#667085"
    if dbm >= -60:
        return "strong", "#1f8a4c"
    if dbm >= -67:
        return "good", "#4c9a2a"
    if dbm >= -75:
        return "fair", "#c9a400"
    return "weak", "#c0262d"


def wps_state(my_ssid, router_upnp_types=()):
    """Is WPS on? Only some systems expose it; returns None when we can't tell (the household question covers it)."""
    if my_ssid and SYSTEM == "Linux":
        iface = _wifi_iface()
        out = run(["iw", "dev", iface, "scan", "dump"], timeout=15) if iface else ""
        blocks = re.split(r"\nBSS ", "\n" + out)
        ours = [b for b in blocks if re.search(r"^\s*SSID: " + re.escape(my_ssid) + r"\s*$", b, re.M)]
        if ours:
            wps = [b for b in ours if re.search(r"^\s*WPS:", b, re.M)]
            if wps:
                locked = any(re.search(r"AP setup locked:\s*0x0*1", b) for b in wps)
                return {"on": True, "locked": locked, "how": f"the router's Wi-Fi beacon advertises WPS ({len(wps)} of {len(ours)} access point(s))"}
            return {"on": False, "how": "none of the router's access points advertise WPS"}
    if any("wifialliance" in (t or "").lower() for t in router_upnp_types or ()):
        return {"on": True, "locked": False, "how": "the router announces a Wi-Fi Protected Setup service over UPnP"}
    return None


HOMOGLYPH = str.maketrans({"0": "o", "1": "l", "i": "l", "|": "l", "5": "s", "3": "e", "@": "a", "$": "s", "7": "t"})
OWN_SUFFIX = re.compile(r"^[\s_.-]*(2g|2\.4g?|2\.4ghz|5g|5ghz|6g|6ghz|ext|extender|guest|iot|plus|mesh|repeater|_?nomap|"
                        r"\(?\d\)?|-?\d|5g-?\d|2g-?\d)[\s_.-]*$", re.I)


def _norm_ssid(s):
    s = s.lower().replace("rn", "m").translate(HOMOGLYPH)
    return re.sub(r"[\s_.\-'’]", "", s)


def _edits(a, b):
    if abs(len(a) - len(b)) > 2:
        return 3
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def lookalikes(my_ssid, my_security, nets):
    """Networks pretending to be this home's: same name with weaker security, or a near-identical name."""
    if not my_ssid:
        return [], []
    mine_kind = classify_wifi_security(my_security)
    twins, alikes, own_variants = [], [], set()
    for n in nets:
        s = n.get("ssid")
        if not s:
            continue
        kind = classify_wifi_security(n.get("security"))
        if s == my_ssid:
            if kind in ("open", "wep") and mine_kind not in ("open", "wep", "unknown"):
                twins.append({**n, "kind": kind})
            continue
        if s.lower().startswith(my_ssid.lower()) and OWN_SUFFIX.match(s[len(my_ssid):]):
            own_variants.add(s)
            continue
        a, b = _norm_ssid(s), _norm_ssid(my_ssid)
        if len(b) >= 4 and (a == b or _edits(a, b) <= (1 if len(b) < 10 else 2)):
            alikes.append({**n, "kind": kind})
    return twins, alikes


def channel_load(my_ssid, my_channel, nets):
    """How crowded is this home's Wi-Fi channel? Counts other networks loud enough to interfere."""
    ch = _int(my_channel)
    if not ch:
        return None
    band = "2.4" if ch <= 14 else "5"
    others = [n for n in nets if n.get("ssid") != my_ssid and n.get("channel") and n.get("dbm") is not None and n["dbm"] >= -82]

    def overlap(c):
        if c <= 14 and ch <= 14:
            return abs(c - ch) <= 4
        if c > 14 and ch > 14:
            blk = lambda x: next((i for i, lo in enumerate((36, 52, 100, 116, 132, 149, 165)) if lo <= x < lo + 16), x)
            return blk(c) == blk(ch)
        return False
    same = [n for n in others if overlap(n["channel"])]
    loud = [n for n in same if n["dbm"] >= -70]
    best = None
    if band == "2.4":
        def load(c):
            return sum(2 if n["dbm"] >= -70 else 1 for n in others if n["channel"] <= 14 and abs(n["channel"] - c) <= 4)
        best = min((1, 6, 11), key=load)
        if load(best) >= load(ch) - 1:
            best = None  # not clearly better
    counts24 = {c: sum(1 for n in nets if n.get("channel") == c) for c in range(1, 14)}
    return {"channel": ch, "band": band, "overlapping": len(same), "loud": len(loud), "best": best,
            "non_standard": band == "2.4" and ch not in (1, 6, 11),
            "counts24": counts24, "heard": len({(n.get("ssid"), n.get("bssid")) for n in nets})}


# ------------------------------------------------------------------- IPv6
def _ipv6_global_source():
    """The address this laptop would use to reach the IPv6 internet (UDP connect sends no packet)."""
    try:
        s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
        try:
            s.connect(("2001:4860:4860::8888", 53))
            a = ipaddress.ip_address(s.getsockname()[0].split("%")[0])
            return str(a) if a.is_global else None
        finally:
            s.close()
    except (OSError, ValueError):
        return None


def ipv6_neighbours():
    """Ask every IPv6 device on the local link to answer (ping to the all-nodes address), then read the neighbour table."""
    out = ""
    if SYSTEM == "Linux":
        m = re.search(r"dev (\S+)", run(["ip", "-6", "route", "show", "default"])) or re.search(r"dev (\S+)", run(["ip", "route"]))
        if m:
            run(["ping", "-6", "-c", "2", "-w", "3", f"ff02::1%{m.group(1)}"], timeout=6)
        out = run(["ip", "-6", "neigh"])
        pairs = re.findall(r"^(\S+) dev \S+ lladdr ([0-9a-f:]{17})", out, re.M)
    elif SYSTEM == "Darwin":
        m = re.search(r"interface: (\S+)", run(["route", "-n", "get", "default"]))
        if m:
            run(["ping6", "-c", "2", "-I", m.group(1), "ff02::1"], timeout=6)
        out = run(["ndp", "-an"])
        pairs = [(a.split("%")[0], mac) for a, mac in re.findall(r"^(\S+)\s+([0-9a-f]{1,2}(?::[0-9a-f]{1,2}){5})\s", out, re.M)]
        pairs = [(a, ":".join(x.zfill(2) for x in mac.split(":"))) for a, mac in pairs]
    elif SYSTEM == "Windows":
        out = run(["netsh", "interface", "ipv6", "show", "neighbors"])
        pairs = [(a, mac.replace("-", ":").lower()) for a, mac in re.findall(r"^\s*([0-9a-fA-F:]+:[0-9a-fA-F:]*)\s+([0-9a-fA-F]{2}(?:-[0-9a-fA-F]{2}){5})\s", out, re.M)]
    else:
        pairs = []
    res = []
    for a, mac in pairs:
        try:
            ip = ipaddress.ip_address(a.split("%")[0])
        except ValueError:
            continue
        if mac in ("00:00:00:00:00:00", "33:33:00:00:00:01") or ip.is_multicast:
            continue
        res.append({"ip": str(ip), "mac": mac.lower(), "global": ip.is_global})
    return res


def upnp_soap(location, service_rx, action, want):
    """Call one read-only action on a router UPnP service and return the named reply fields (or None)."""
    if not location.lower().startswith(("http://", "https://")):
        return None
    res = http_get(location)
    if not res or res[0] != 200:
        return None
    base = re.match(r"(https?://[^/]+)", location).group(1)
    for svc in re.findall(r"<(?:\w+:)?service>(.*?)</(?:\w+:)?service>", res[2], re.S):
        stype = (re.search(r"<(?:\w+:)?serviceType>\s*([^<]+?)\s*<", svc) or [None, ""])[1]
        ctrl = (re.search(r"<(?:\w+:)?controlURL>\s*([^<]+?)\s*<", svc) or [None, ""])[1]
        if not re.search(service_rx, stype) or not ctrl:
            continue
        url = ctrl if ctrl.startswith("http") else base + ("" if ctrl.startswith("/") else "/") + ctrl
        if not _same_device_url(url, location):
            continue
        body = (f'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
                f's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
                f'<u:{action} xmlns:u="{stype}"/></s:Body></s:Envelope>')
        req = urllib.request.Request(url, data=body.encode(), headers={
            "Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": f'"{stype}#{action}"'})
        try:
            with LOCAL.open(req, timeout=3) as r:
                x = r.read().decode("utf-8", "replace")
        except Exception:
            return None
        return {k: (re.search(rf"<{k}>\s*([^<]*?)\s*<", x) or [None, None])[1] for k in want}
    return None


def ipv6_check(gw_locations, devices):
    out = {"laptop_global": _ipv6_global_source(), "firewall": None, "neighbours": []}
    for loc in sorted(gw_locations or []):
        st = upnp_soap(loc, r"WANIPv6FirewallControl", "GetFirewallStatus", ("FirewallEnabled", "InboundPinholeAllowed"))
        if st and st.get("FirewallEnabled") is not None:
            out["firewall"] = {"enabled": st["FirewallEnabled"] in ("1", "true"),
                               "pinholes": st.get("InboundPinholeAllowed") in ("1", "true")}
            break
    nb = ipv6_neighbours()
    by_mac = {d.get("mac"): d for d in devices if d.get("mac")}
    seen = {}
    for n in nb:
        d = by_mac.get(n["mac"])
        e_ = seen.setdefault(n["mac"], {"mac": n["mac"], "ip4": d["ip"] if d else None, "global": []})
        if n["global"]:
            e_["global"].append(n["ip"])
    out["neighbours"] = list(seen.values())
    pfx = None
    if out["laptop_global"]:
        pfx = str(ipaddress.ip_network(out["laptop_global"] + "/64", strict=False))
    out["prefix"] = pfx
    out["in_use"] = bool(out["laptop_global"] or any(n["global"] for n in out["neighbours"]))
    return out


# ------------------------------------------------------------- DNS hijack check
DNS_CANARIES = {  # names whose correct answers never change
    "one.one.one.one": {"1.1.1.1", "1.0.0.1"},
    "dns.google": {"8.8.8.8", "8.8.4.4"},
    "dns.quad9.net": {"9.9.9.9", "149.112.112.112"},
}
DNS_POPULAR = ["www.google.com", "accounts.google.com", "login.microsoftonline.com", "www.paypal.com",
               "www.amazon.com", "www.apple.com", "www.facebook.com"]


def dns_ask(server, name, timeout=2.0):
    """One plain DNS A-record question to a specific server. Returns (rcode, [ips]) or None on no answer."""
    qid = random.randint(0, 0xFFFF)
    pkt = struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0) + _dns_name(name) + struct.pack(">HH", 1, 1)
    s = socket.socket(socket.AF_INET6 if ":" in server else socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        s.sendto(pkt, (server, 53))
        for _ in range(3):
            buf, _src = s.recvfrom(4096)
            if len(buf) >= 12 and struct.unpack(">H", buf[:2])[0] == qid:
                break
        else:
            return None
    except OSError:
        return None
    finally:
        s.close()
    try:
        _, flags, qd, an, _ns, _ar = struct.unpack(">HHHHHH", buf[:12])
        off = 12
        for _ in range(qd):
            _, off = _read_name(buf, off)
            off += 4
        ips = []
        for _ in range(an):
            _, off = _read_name(buf, off)
            typ, _cls, _ttl, ln = struct.unpack(">HHIH", buf[off:off + 10])
            off += 10
            if typ == 1 and ln == 4:
                ips.append(socket.inet_ntoa(buf[off:off + 4]))
            off += ln
        return flags & 0xF, ips
    except (struct.error, IndexError, OSError):
        return None


def doh_lookup(name):
    """The same question asked over encrypted DNS (DNS-over-HTTPS), which the home's router can't tamper with."""
    for url in (f"https://cloudflare-dns.com/dns-query?name={name}&type=A", f"https://dns.google/resolve?name={name}&type=A"):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/dns-json", "User-Agent": "homenet"})
            with urllib.request.urlopen(req, timeout=6) as r:
                j = json.loads(r.read().decode())
            return {a["data"] for a in j.get("Answer", []) if a.get("type") == 1}
        except Exception:
            continue
    return None


def tls_proves(ip, name, timeout=4):
    """Does the server at this address hold a valid HTTPS certificate for this name? (A normal HTTPS handshake.)"""
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((ip, 443), timeout=timeout) as raw:
            with ctx.wrap_socket(raw, server_hostname=name):
                return True
    except ssl.SSLError:
        return False
    except OSError:
        return None


def dns_check(servers, gateway, online=True):
    """Do this home's DNS servers tell the truth? Compares their answers with known-fixed ones and with encrypted DNS."""
    targets = list(dict.fromkeys([s for s in servers if ":" not in s] + ([gateway] if gateway else [])))
    res = {"servers": {}, "online": online}
    trusted = {}
    if online:
        with cf.ThreadPoolExecutor(4) as ex:
            trusted = dict(zip(DNS_POPULAR, ex.map(doh_lookup, DNS_POPULAR)))
        res["trusted_ok"] = any(v for v in trusted.values())
    for srv in targets:
        r = {"answered": False, "canary_bad": [], "nx_redirect": None, "suspicious": [], "blocked": [], "unverified": [], "ok": 0}
        res["servers"][srv] = r
        for name, good in DNS_CANARIES.items():
            a = dns_ask(srv, name)
            if a is None:
                if not r["answered"]:
                    break  # server doesn't answer DNS: skip it
                continue
            r["answered"] = True
            if a[1] and not set(a[1]) <= good:
                r["canary_bad"].append({"name": name, "got": a[1], "expected": sorted(good)})
            elif a[1]:
                r["ok"] += 1
        if not r["answered"]:
            continue
        junk = "".join(random.choice("bcdfghjkmnpqrstvwxz") for _ in range(18)) + ".com"
        a = dns_ask(srv, junk)
        if a and a[0] == 0 and a[1]:
            r["nx_redirect"] = a[1]
        if not online:
            continue
        for name in DNS_POPULAR:
            a = dns_ask(srv, name)
            if not a or not a[1]:
                continue
            tset = trusted.get(name) or set()
            for ip in a[1]:
                ipo = ipaddress.ip_address(ip)
                if ip == "0.0.0.0" or ipo.is_unspecified:
                    r["blocked"].append(name)
                elif ip in tset:
                    r["ok"] += 1
                elif ipo.is_private or ipo.is_loopback:
                    r["suspicious"].append({"name": name, "got": ip, "why": "points to an address inside a home network"})
                else:
                    v = tls_proves(ip, name)
                    if v is True:
                        r["ok"] += 1  # a different server of the same service (normal for big sites)
                    elif v is False:
                        r["suspicious"].append({"name": name, "got": ip, "why": "the server there can't prove it is " + name})
                    else:
                        r["unverified"].append(name)
                break  # one address per name is enough
    return res


# ------------------------------------------------------------ router setting guides
# Typical menu paths. They vary by model and firmware version, so the report always says so.
SETTING_NAME = {
    "admin": "Getting into the router's settings", "admin_password": "Change the router's admin password",
    "firmware": "Update the firmware / turn on automatic updates", "upnp": "Turn off UPnP",
    "wps": "Turn off WPS", "remote_admin": "Turn off remote management", "guest": "Guest / IoT network",
    "ipv6_firewall": "IPv6 firewall", "dns": "Change the DNS servers", "wifi_security": "Wi-Fi security mode",
    "channel": "Wi-Fi channel", "port_forwarding": "Port forwarding list",
}
GENERIC_GUIDE = {
    "admin": "Open http://{gw} in a browser (the login is often printed on the router's sticker), or use the maker's app.",
    "admin_password": "Look under 'Administration', 'System' or 'Management' for the admin/login password.",
    "firmware": "Look for 'Firmware', 'Router Update' or 'Administration → Update'; turn on automatic updates if offered.",
    "upnp": "Look for 'UPnP' (often under Advanced, NAT Forwarding or WAN) and turn it off.",
    "wps": "Look for 'WPS' under Wireless / Wi-Fi settings and turn it off.",
    "remote_admin": "Look for 'Remote Management', 'Remote Access' or 'Web Access from WAN' and turn it off.",
    "guest": "Look for 'Guest Network'. Turn it on and make sure 'access local network' / 'intranet access' is OFF.",
    "ipv6_firewall": "Look under 'IPv6' or 'Firewall' for an 'IPv6 firewall', 'inbound filtering' or security level, and make "
                     "sure unsolicited incoming IPv6 traffic is blocked.",
    "dns": "Look for 'DNS' under the Internet/WAN settings, or the LAN/DHCP server settings.",
    "wifi_security": "Under Wireless / Wi-Fi security, choose 'WPA2-Personal (AES)', 'WPA2/WPA3' or 'WPA3-Personal'.",
    "channel": "Under Wireless settings, set the 2.4 GHz channel (1, 6 or 11) instead of Auto, or try Auto if it's fixed.",
    "port_forwarding": "Look for 'Port Forwarding', 'Virtual Servers' or 'NAT' and delete entries nobody recognises.",
}
ROUTER_GUIDES = [
    (r"orbi", "Netgear Orbi", {
        "admin": "orbilogin.com in a browser, or the Orbi app",
        "upnp": "ADVANCED → Advanced Setup → UPnP → untick 'Turn UPnP On' → Apply",
        "wps": "ADVANCED → Advanced Setup → Wireless Settings → WPS Settings: tick 'Disable Router's PIN'",
        "firmware": "ADVANCED → Administration → Firmware Update (or the Orbi app: Settings → Firmware)",
        "guest": "BASIC → Guest Network (some models: Orbi app → Wi-Fi Settings → IoT network)",
        "ipv6_firewall": "ADVANCED → Advanced Setup → IPv6 → IPv6 Filtering: Secured",
        "dns": "BASIC → Internet → Domain Name Server (DNS) Address → Use These DNS Servers",
        "admin_password": "ADVANCED → Administration → Set Password",
        "remote_admin": "ADVANCED → Advanced Setup → Remote Management → untick 'Turn Remote Management On'",
        "port_forwarding": "ADVANCED → Advanced Setup → Port Forwarding / Port Triggering"}),
    (r"netgear|nighthawk", "Netgear", {
        "admin": "routerlogin.net in a browser, or the Nighthawk app",
        "upnp": "ADVANCED → Advanced Setup → UPnP → untick 'Turn UPnP On' → Apply",
        "wps": "ADVANCED → Advanced Setup → Wireless Settings → WPS Settings: tick 'Disable Router's PIN'",
        "firmware": "ADVANCED → Administration → Firmware Update (or Router Update) → Check",
        "guest": "BASIC → Guest Network → untick 'Allow guests to see each other and access my local network'",
        "ipv6_firewall": "ADVANCED → Advanced Setup → IPv6 → IPv6 Filtering: Secured",
        "dns": "BASIC → Internet → Domain Name Server (DNS) Address → Use These DNS Servers",
        "admin_password": "ADVANCED → Administration → Set Password",
        "remote_admin": "ADVANCED → Advanced Setup → Remote Management → untick 'Turn Remote Management On'",
        "wifi_security": "BASIC → Wireless → Security Options: WPA2-PSK [AES] (or WPA3 if listed)",
        "channel": "BASIC → Wireless → Channel",
        "port_forwarding": "ADVANCED → Advanced Setup → Port Forwarding / Port Triggering"}),
    (r"\bdeco\b", "TP-Link Deco", {
        "admin": "the Deco app (Deco has no full web settings page)",
        "upnp": "Deco app: More → Advanced → UPnP → off",
        "wps": "Deco doesn't offer WPS. Nothing to do.",
        "firmware": "Deco app: More → Update Deco (turn on automatic updates)",
        "guest": "Deco app: More → Wi-Fi → Guest Network (newer models also offer More → Wi-Fi → IoT Network)",
        "ipv6_firewall": "Deco app: More → Advanced → IPv6",
        "port_forwarding": "Deco app: More → Advanced → NAT Forwarding → Port Forwarding"}),
    (r"tp-?link|archer", "TP-Link", {
        "admin": "tplinkwifi.net in a browser, or the TP-Link Tether app",
        "upnp": "Advanced → NAT Forwarding → UPnP → off",
        "wps": "Advanced → Wireless → WPS → off",
        "firmware": "Advanced → System → Firmware Update → Online Update",
        "guest": "Advanced → Guest Network → untick 'Allow guests to see each other and access my local network'",
        "dns": "Advanced → Network → DHCP Server → Primary / Secondary DNS",
        "admin_password": "Advanced → System → Administration → Account Management",
        "remote_admin": "Advanced → System → Administration → Remote Management → off",
        "wifi_security": "Advanced → Wireless → Wireless Settings → Security: WPA2/WPA3-Personal",
        "channel": "Advanced → Wireless → Wireless Settings → Channel",
        "port_forwarding": "Advanced → NAT Forwarding → Virtual Servers"}),
    (r"asus|rt-[a-z]{1,2}\d|zenwifi", "ASUS", {
        "admin": "router.asus.com in a browser, or the ASUS Router app",
        "upnp": "WAN → Internet Connection → Enable UPnP: No → Apply",
        "wps": "Wireless → WPS → Enable WPS: Off",
        "firmware": "Administration → Firmware Upgrade (turn on auto-upgrade where offered)",
        "guest": "Guest Network → Enable → Access Intranet: Disable (newer models: Guest Network Pro → IoT Network)",
        "ipv6_firewall": "Firewall → General → Enable IPv6 Firewall: Yes",
        "dns": "WAN → Internet Connection → DNS (or LAN → DHCP Server → DNS Server)",
        "admin_password": "Administration → System → Router Login Password",
        "remote_admin": "Administration → System → Enable Web Access from WAN: No",
        "wifi_security": "Wireless → General → Authentication Method: WPA2/WPA3-Personal",
        "channel": "Wireless → General → Control Channel",
        "port_forwarding": "WAN → Virtual Server / Port Forwarding"}),
    (r"linksys|velop", "Linksys", {
        "admin": "myrouter.local (or http://{gw}) in a browser, or the Linksys app",
        "upnp": "Connectivity → Administration → untick 'Enable UPnP'",
        "wps": "Wireless → WPS → off",
        "firmware": "Connectivity → Basic → Firmware Update → Automatic",
        "guest": "Guest Access → on (guests are kept off the main network)",
        "ipv6_firewall": "Security → Firewall → IPv6 SPI firewall protection: Enabled",
        "dns": "Connectivity → Local Network → DHCP Server → Static DNS",
        "admin_password": "Connectivity → Basic → Router Password",
        "remote_admin": "Connectivity → Administration → Remote management access: off",
        "wifi_security": "Wireless → Wireless → Security mode: WPA2/WPA3 Mixed Personal",
        "channel": "Wireless → Wireless → Channel",
        "port_forwarding": "Security → Apps and Gaming → Single Port Forwarding"}),
    (r"eero", "eero", {
        "admin": "the eero app",
        "upnp": "eero app: Settings → Network settings → Advanced settings → UPnP → off",
        "wps": "eero doesn't offer WPS. Nothing to do.",
        "firmware": "eero app: Settings → Software updates (updates install automatically)",
        "guest": "eero app: Settings → Guest access",
        "ipv6_firewall": "eero app: Settings → Network settings → Advanced settings → IPv6. eero blocks unsolicited "
                         "incoming traffic; there's no separate switch",
        "dns": "eero app: Settings → Network settings → Advanced settings → DNS",
        "admin_password": "Protect the eero account instead: it's the phone/email you sign in with",
        "port_forwarding": "eero app: Settings → Network settings → Reservations & port forwarding"}),
    (r"google|nest wifi", "Google Nest Wifi / Google Wifi", {
        "admin": "the Google Home app",
        "upnp": "Google Home app: Wi-Fi → Settings (gear) → Advanced networking → UPnP → off",
        "wps": "Google Wifi doesn't offer WPS. Nothing to do.",
        "firmware": "Updates install automatically",
        "guest": "Google Home app: Wi-Fi → Guest network",
        "ipv6_firewall": "Google Home app: Wi-Fi → Settings → Advanced networking → IPv6",
        "dns": "Google Home app: Wi-Fi → Settings → Advanced networking → DNS",
        "admin_password": "Protect the Google account instead (2-Step Verification on)",
        "port_forwarding": "Google Home app: Wi-Fi → Settings → Advanced networking → Port management"}),
    (r"xfinity|comcast|\bxb[3-8]\b|cgm4\d{3}", "Xfinity gateway", {
        "admin": "the Xfinity app, or http://10.0.0.1 (username 'admin'; password set on first login)",
        "upnp": "10.0.0.1: Advanced → Device Discovery → UPnP: Disable",
        "wps": "10.0.0.1: Gateway → Connection → Wi-Fi → WPS: Disable",
        "firmware": "Updated automatically by Xfinity; if it's an old model, ask Xfinity for a newer gateway",
        "ipv6_firewall": "10.0.0.1: Gateway → Firewall → IPv6 → 'Typical Security' or higher",
        "dns": "Xfinity gateways don't let you change DNS: set it on each device, or put your own router behind it",
        "remote_admin": "10.0.0.1: Advanced → Remote Management → off",
        "port_forwarding": "Xfinity app: Connect → Advanced settings → Port forwarding"}),
    (r"fritz|avm", "FRITZ!Box", {
        "admin": "http://fritz.box in a browser (password on the sticker underneath)",
        "upnp": "Internet → Permit Access → Port Sharing → (each device) untick 'Permit independent port sharing'",
        "wps": "Wi-Fi → Security → WPS Quick Connection → untick 'WPS active'",
        "firmware": "System → Update → Auto-Update: install all updates",
        "guest": "Wi-Fi → Guest Access → on (guests can't reach the home network by default)",
        "ipv6_firewall": "FRITZ!Box blocks unsolicited incoming IPv6 by default; check Internet → Permit Access for IPv6 shares",
        "dns": "Internet → Account Information → DNS Server",
        "admin_password": "System → FRITZ!Box Users",
        "remote_admin": "Internet → Permit Access → FRITZ!Box Services → untick 'Internet access to the FRITZ!Box via HTTPS'",
        "port_forwarding": "Internet → Permit Access → Port Sharing"}),
    (r"at&t|\bbgw\d{3}|\bpace\b", "AT&T gateway", {
        "admin": "http://192.168.1.254 (the 'Device Access Code' on the sticker unlocks changes)"}),
    (r"verizon|fios|g3100|cr1000", "Verizon Fios router", {
        "admin": "http://192.168.1.1 or mynetworksettings.com (password on the sticker), or the My Fios app"}),
    (r"ubiquiti|unifi", "Ubiquiti UniFi", {
        "admin": "the UniFi Network app or console",
        "guest": "UniFi Network: create an 'IoT' network (VLAN) with its own Wi-Fi, then a firewall rule blocking IoT → main"}),
]
SETTING_FOR = [
    (r"^answer:router_pw_changed", "admin_password"), (r"^answer:router_auto_update|^router:kev|^answer:router_age_ok", "firmware"),
    (r"^answer:wps_off", "wps"), (r"^answer:remote_admin_off", "remote_admin"), (r"^answer:wifi_pw_strong", "wifi_security"),
    (r"^guest:|^iot:shared|^answer:guest_network", "guest"), (r"^dns:|malware-blocking dns", "dns"), (r"^ipv6:", "ipv6_firewall"),
    (r"^wifi:congestion", "channel"), (r"^exposure:ports", "port_forwarding"), (r"upnp", "upnp"),
    (r"wi-fi (has no password|uses wep|uses original wpa|could use wpa3)", "wifi_security"),
    (r"open on the router", "firmware"),
]


def router_brand(data):
    """Which guide fits this router: what the household said, else the router's own announcements."""
    gw = data.get("gateway")
    hint = data.get("router_brand") or ""
    rt = next((d for d in data.get("devices", []) if d["ip"] == gw), None) or {}
    c = rt.get("class") or (classify(rt) if rt else {})
    desc = ((rt.get("upnp") or {}).get("description") or {})
    web = " ".join(str((v or {}).get("title") or "") + " " + str((v or {}).get("server") or "") for v in (rt.get("web") or {}).values())
    text = " ".join(str(x or "") for x in (hint, c.get("vendor"), c.get("model"), c.get("name"), desc.get("manufacturer"),
                                           desc.get("modelName"), desc.get("friendlyName"), rt.get("hostname"), web))
    for rx, name, guide in ROUTER_GUIDES:
        if re.search(rx, text, re.I):
            return name, guide
    return None, {}


def router_how(setting, data, brand=None, guide=None):
    if brand is None:
        brand, guide = router_brand(data)
    gw = data.get("gateway") or "192.168.1.1"
    step = (guide or {}).get(setting)
    if step:
        return f"On your {brand}: {step.format(gw=gw)}."
    return f"Router settings: {GENERIC_GUIDE[setting].format(gw=gw)}"


def add_router_steps(findings, data):
    """Attach the exact router menu path to each fix that's done in the router."""
    brand, guide = router_brand(data)
    used = []
    for f in findings:
        k = finding_key(f)
        setting = next((s for rx, s in SETTING_FOR if re.search(rx, k, re.I)), None)
        if not setting:
            continue
        f["router_setting"] = setting
        fix = f["fix"] if isinstance(f["fix"], list) else [f["fix"]]
        how = router_how(setting, data, brand, guide)
        if how not in fix:
            f["fix"] = fix + [how]
        if setting not in used:
            used.append(setting)
    return {"brand": brand, "guide": guide, "used": used}


# ------------------------------------------------------------- calendar reminder
def write_ics(folder, household, due, why, open_count):
    """A calendar file for the next check-up, with a reminder a week before. Same UID each time, so re-importing updates it."""
    uid = f"homenet-checkup-{slugify(household)}@homenet"
    d0, d1 = due.strftime("%Y%m%d"), (due + dt.timedelta(days=1)).strftime("%Y%m%d")
    esc = lambda s: re.sub(r"([,;\\])", r"\\\1", s).replace("\n", "\\n")
    body = "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//homenet//check-up reminder//EN", "METHOD:PUBLISH",
        "BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
        f"DTSTART;VALUE=DATE:{d0}", f"DTEND;VALUE=DATE:{d1}",
        f"SUMMARY:{esc('Homenet check-up: ' + household)}",
        f"DESCRIPTION:{esc(f'Time to re-check the home network ({why}). {open_count} item(s) were still open. Run the check-up again; the report shows progress since last time.')}",
        "BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:-P7D", f"DESCRIPTION:{esc('Homenet check-up next week: ' + household)}", "END:VALARM",
        "END:VEVENT", "END:VCALENDAR", ""])
    path = os.path.join(folder, "next-checkup.ics")
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)
    return path


QUESTIONS = [
    ("router_pw_changed", "Has the router's admin password been changed from the one printed on its sticker?"),
    ("router_auto_update", "Does the router update its firmware automatically (or was it updated in the last 6 months)?"),
    ("router_age_ok", "Is the router less than ~5 years old / still getting updates from its maker?"),
    ("wps_off", "Is WPS (the push-button / PIN pairing feature) turned off in the router settings?"),
    ("remote_admin_off", "Is remote (internet-side) admin/management turned OFF in the router?"),
    ("guest_network", "Is there a separate guest/IoT Wi-Fi network that smart gadgets are supposed to use?"),
    ("wifi_pw_strong", "Is the Wi-Fi password at least 12 characters and not a name/address/phone number?"),
    ("wifi_pw_limited", "Is the Wi-Fi password shared only with people who need it (not printed on the fridge for every visitor)?"),
    ("devices_update", "Do the computers and phones install updates automatically?"),
    ("backups", "Are important files/photos backed up somewhere other than the computer itself?"),
    ("mfa_email", "Is two-factor authentication on for the main email accounts?"),
    ("password_manager", "Does the household use a password manager?"),
    ("iot_accounts_mfa", "Do the camera/doorbell/smart-home apps (Ring, Nest, Wyze, Alexa...) have two-factor login on?"),
]


def interview(prev=None, skip=()):
    prev = prev or {}
    word = {True: "y", False: "n", None: "?"}
    print("\nA few questions about things a scan can't see. Answer y / n / ? (don't know)."
          + ("\nLast visit's answer is shown in [brackets]; press Enter to keep it." if prev else "") + "\n")
    answers = {}
    for key, q in QUESTIONS:
        if key in skip:
            continue
        hint = f" [{word[prev[key]]}]" if key in prev else ""
        while True:
            a = input(f"  {q}{hint}\n  > ").strip().lower()[:1]
            if not a and key in prev:
                answers[key] = prev[key]
                break
            if a in ("y", "n", "?"):
                answers[key] = {"y": True, "n": False, "?": None}[a]
                break
    return answers


def unidentified_devices(devices, gw, me):
    """Devices the scan couldn't pin down: the household may recognise them."""
    todo = [d for d in devices if d["ip"] not in (gw, me)]
    return [d for d in todo if (lambda c: c["category"] in ("unknown", "generic_iot") or c["confidence"] == "low"
                                and c["category"] != "personal")(classify(d))]


def label_devices(devices, gw, me):
    """Let the household name devices the scan couldn't pin down. Their answer becomes the strongest clue."""
    todo = unidentified_devices(devices, gw, me)
    if not todo:
        return
    print(f"\n{len(todo)} device(s) couldn't be identified for sure. If the household recognises one, type what it is "
          "(e.g. 'Wyze cam in garage', 'Kasa plug lamp'); press Enter to skip.\n")
    for d in todo[:25]:
        c = classify(d)
        hint = ", ".join(x for x in (c["vendor"], c["model"], d.get("hostname"), d.get("mac")) if x) or "no clues"
        ans = input(f"  {d['ip']:<15} {CATS[c['category']][0]} ({hint})\n  > ").strip()
        if ans:
            d["user_label"] = ans[:60]



# ================================================ actively-exploited vulnerability matching
KEV_CAT_WORDS = {
    "camera": r"camera|\bipc\b|\bnvr\b|\bdvr\b|video|surveillance", "dvr": r"camera|\bnvr\b|\bdvr\b|video|surveillance",
    "network": r"router|gateway|wireless|access point|extender|mesh|wi-?fi|\bcpe\b|modem",
    "nas": r"\bnas\b|diskstation|\bdsm\b|\bqts\b|quts|storage|my ?cloud|photo station",
    "printer": r"printer|laserjet|officejet|\bprint", "plug": r"\bplug|\bbulb|smart home|kasa|tapo",
    "tv": r"\btv\b|tvos|webos|tizen|television|streaming|chromecast", "speaker": r"speaker|sonos|\becho\b",
    "hub": r"\bhub\b|bridge|smart home", "lock": r"\block\b|alarm|garage", "thermostat": r"thermostat",
    "appliance": r"vacuum|appliance|charger|inverter|solar", "tvbox": r"android tv|tv box|set-top",
    "generic_iot": r"\biot\b|smart home",
}
KEV_CAT_WORDS = {k: re.compile(v, re.I) for k, v in KEV_CAT_WORDS.items()}
KEV_VENDOR_ALIAS = {"tplinkkasa": "tplink", "tplinktapo": "tplink", "xiongmaixmeye": "xiongmai", "philipshue": "philips",
                    "googlenest": "google", "blinkamazon": "amazon", "eufyanker": "anker", "honeywellresideo": "honeywell",
                    "chamberlainmyq": "chamberlain", "samsungsmartthings": "samsung", "sonyplaystation": "sony",
                    "microsoftxbox": "microsoft", "wdmycloud": "westerndigital"}
_KEV_INDEX = {}


def norm_vendor(v):
    n = re.sub(r"[^a-z0-9]", "", (v or "").lower())
    return KEV_VENDOR_ALIAS.get(n, n)


def kev_matches(cls, category, kev):
    """CISA-listed, actively exploited flaws for this device's maker (and model, when named)."""
    if not kev or not cls.get("vendor") or cls.get("vendor_from_oui_only") or category in ("personal", "unknown", "diy"):
        return []
    idx = _KEV_INDEX.get(id(kev))
    if idx is None:
        idx = collections.defaultdict(list)
        for r in kev.get("vulnerabilities", []):
            idx[norm_vendor(r.get("vendorProject"))].append(r)
        _KEV_INDEX[id(kev)] = idx
    v = norm_vendor(cls["vendor"])
    if len(v) < 3:
        return []
    rows = [r for nv, rs in idx.items() if nv == v or (len(nv) >= 4 and len(v) >= 4 and (nv.startswith(v) or v.startswith(nv)))
            for r in rs]
    tokens = [t for t in re.findall(r"[A-Za-z0-9][A-Za-z0-9+_-]{3,}", cls.get("model") or "")
              if re.search(r"\d", t) and re.search(r"[A-Za-z]", t)]
    words = KEV_CAT_WORDS.get(category)
    out = []
    for r in rows:
        text = " ".join(str(r.get(k) or "") for k in ("product", "vulnerabilityName", "shortDescription"))
        strong = any(re.search(r"(?<![A-Za-z0-9])" + re.escape(t) + r"(?![A-Za-z0-9+])", text, re.I) for t in tokens)
        weak = bool(words and words.search(text)) or re.fullmatch(r"(multiple )?(\w+ )?products?", (r.get("product") or "").lower())
        if strong or (weak and cls["vendor"] not in WELL_SUPPORTED):
            out.append({"cve": r.get("cveID"), "name": r.get("vulnerabilityName"), "date": r.get("dateAdded"),
                        "product": r.get("product"), "ransomware": (r.get("knownRansomwareCampaignUse") or "").lower() == "known",
                        "strength": "model" if strong else "maker"})
    out.sort(key=lambda m: (m["strength"] != "model", m["date"] or ""), reverse=False)
    model = [m for m in out if m["strength"] == "model"]
    maker = sorted([m for m in out if m["strength"] == "maker"], key=lambda m: m["date"] or "", reverse=True)
    return model + maker


# ================================================ before/after comparison
def finding_key(f):
    return f.get("key") or re.sub(r"\(not sure\)|\d+|[^\w ]", "", f["title"]).strip().lower()


def device_key(d):
    mac = d.get("mac")
    if mac and not mac_is_randomized(mac):
        return "mac:" + mac
    c = d.get("class") or {}
    if c.get("name"):
        return "name:" + c["name"].lower()
    return "ip:" + d["ip"]


def find_previous(out_dir, household, exclude=None):
    slug = re.sub(r"[^a-z0-9]+", "-", household.lower()).strip("-") or "home"
    try:
        cands = [os.path.join(out_dir, f) for f in os.listdir(out_dir)
                 if f.startswith(f"network-data-{slug}-") and f.endswith(".json")]
    except OSError:
        return None
    cands = [c for c in cands if not exclude or os.path.abspath(c) != os.path.abspath(exclude)]
    return max(cands, key=os.path.getmtime) if cands else None


def compare_scans(prev_data, cur_data, cur_findings, exclude=()):
    """Re-analyse the old scan with today's rules so the two are judged the same way."""
    import copy
    prev = copy.deepcopy(prev_data)
    prev["_kev"] = cur_data.get("_kev")
    prev.pop("previous_scan", None)
    pf, _ = analyze(prev, plan=False)
    pf = [f for f in pf if finding_key(f) not in exclude]
    ps, pg = score(pf)
    cs, cg = score(cur_findings)
    pk = {finding_key(f): f for f in pf}
    ck = {finding_key(f): f for f in cur_findings}
    pdev = {device_key(d): d for d in prev["devices"] if d["ip"] != prev.get("my_ip")}
    cdev = {device_key(d): d for d in cur_data["devices"] if d["ip"] != cur_data.get("my_ip")}
    lab = lambda d: d.get("display") or d["ip"] if d["ip"] in (d.get("display") or d["ip"]) else f"{d['display']} ({d['ip']})"
    changed = []
    for k in set(pdev) & set(cdev):
        a, b = (pdev[k].get("risk") or {}).get("tier"), (cdev[k].get("risk") or {}).get("tier")
        if a and b and a != b:
            changed.append({"device": lab(cdev[k]), "from": a, "to": b, "better": TIER_ORDER[b] > TIER_ORDER[a]})
    return {"prev_date": prev_data.get("date"), "prev_score": ps, "prev_grade": pg, "score": cs, "grade": cg,
            "fixed": [pk[k]["title"] for k in pk if k not in ck],
            "new": [ck[k]["title"] for k in ck if k not in pk],
            "still_open": sum(1 for k in ck if k in pk),
            "new_devices": [lab(cdev[k]) for k in cdev if k not in pdev],
            "gone_devices": [lab(pdev[k]) for k in pdev if k not in cdev],
            "changed_devices": changed}


# ================================================ smart-device separation (IoT network) plan
VENDOR_APP = {
    "Wyze": "Wyze app", "Ring": "Ring app", "Google": "Google Home app", "Google Nest": "Google Home app",
    "Amazon": "Alexa app (Fire TV: Settings → Network on the TV)", "Blink (Amazon)": "Blink app", "Roku": "on the TV: Settings → Network",
    "TP-Link Kasa": "Kasa app", "TP-Link Tapo": "Tapo app", "Shelly": "Shelly Smart Control app (or its web page)",
    "Philips Hue": "usually wired to the router: leave it, or move the cable to an IoT port if the router has one",
    "ecobee": "on the thermostat's Wi-Fi settings", "Tuya": "Smart Life / Tuya app", "Sonos": "Sonos app",
    "Arlo": "Arlo app", "eufy (Anker)": "eufy Security app", "Reolink": "Reolink app", "Hikvision": "Hik-Connect app or the camera's web page",
    "Dahua": "DMSS app or the camera's web page", "iRobot": "iRobot Home app", "Apple": "Apple TV/HomePod: Home app / Settings → Network",
    "Sonoff (eWeLink)": "eWeLink app", "Meross": "Meross app", "Govee": "Govee Home app", "LIFX": "LIFX app", "Nanoleaf": "Nanoleaf app",
    "Lutron": "Lutron app", "Chamberlain myQ": "myQ app", "SimpliSafe": "SimpliSafe app", "Samsung SmartThings": "SmartThings app",
    "Honeywell / Resideo": "Resideo / Honeywell Home app", "Yeelight": "Yeelight app", "WiZ": "WiZ app", "Roborock": "Roborock app",
}
CAT_HOW = {"tv": "the TV's own network settings", "printer": "the printer's Wi-Fi setup menu",
           "console": "the console's network settings", "speaker": "the speaker's app"}
ROUTER_TIPS = [
    (r"eero", "In the eero app: Settings → Guest network."),
    (r"tp-?link|deco", "In the Deco/Tether app look for 'IoT Network' (recent Deco models) or 'Guest Network'."),
    (r"asus", "In the ASUS router app or web page: Guest Network (newer models: 'Guest Network Pro' → IoT network)."),
    (r"netgear|orbi|nighthawk", "In the Nighthawk/Orbi app or web page: Guest Wi-Fi (some Orbi models also offer an IoT network)."),
    (r"ubiquiti|unifi", "In UniFi Network: create an 'IoT' network (VLAN) with its own Wi-Fi, then a firewall rule blocking IoT → main."),
    (r"google|nest", "In the Google Home app: Wi-Fi → Guest network."),
    (r"linksys|velop", "In the Linksys app or web page: Guest Access."),
]


def separation_plan(data):
    gw, me = data["gateway"], data["my_ip"]
    rows = []
    for d in data["devices"]:
        if d["ip"] in (gw, me):
            continue
        c, r = d["class"], d.get("risk")
        cat = c["category"]
        caveat = None
        if cat == "personal":
            dest, why = "main", "Phone, tablet or computer: the devices you're protecting."
        elif cat == "nas":
            dest, why = "main", "Holds the family's files and computers need to reach it. Protect it by keeping it off the internet."
        elif cat == "printer":
            dest, why = "main", "Printing from phones and computers usually needs it on the same network. Keep it updated instead."
        elif cat == "network":
            dest, why = "infra", "Part of the network itself (mesh node, extender, access point): leave it as it is."
        elif cat == "tvbox":
            dest, why = "replace", "Unplug and replace: off-brand Android boxes can carry pre-installed malware."
        elif cat == "unknown":
            dest, why = "identify", "Work out what it is first. If nobody knows, block it."
        else:
            dest, why = "iot", f"{CAT_NOUN[cat][0].upper() + CAT_NOUN[cat][1:]}: doesn't need to reach your computers."
            svc = " ".join((d.get("mdns") or {}).get("services", []))
            if cat in ("tv", "speaker") and (re.search(r"googlecast|airplay|raop|sonos|spotify", svc) or
                                             c["vendor"] in ("Google", "Apple", "Sonos", "Roku")):
                caveat = "Phones cast/AirPlay to it: see the casting note above before moving it."
            if r and r["tier"] == "critical" and cat in ("camera", "dvr") and c["vendor"] in VENDOR_HISTORY:
                caveat = "Fix or replace it first (see the to-do list); isolation limits the damage but doesn't fix it."
        how = VENDOR_APP.get(c["vendor"]) or CAT_HOW.get(cat) or \
            "the maker's app: usually 'remove device', then set it up again while your phone is on the IoT network"
        rows.append({"ip": d["ip"], "display": d["display"], "icon": c["icon"], "make_model": make_model(c),
                     "category": c["category_label"], "dest": dest, "why": why, "how": how if dest == "iot" else "",
                     "caveat": caveat, "tier": (r or {}).get("tier")})
    n_iot = sum(1 for r in rows if r["dest"] == "iot")
    n_main = sum(1 for r in rows if r["dest"] == "main")
    rc = next((x for x in data["devices"] if x["ip"] == gw), {}).get("class") or {}
    rv = make_model(rc) or rc.get("name") or ""
    tip = next((t for rx, t in ROUTER_TIPS if re.search(rx, rv, re.I)), None)
    return {"rows": rows, "n_iot": n_iot, "n_main": n_main, "approach": "swap" if n_iot > n_main else "move",
            "casting": sum(1 for r in rows if r["caveat"] and "cast" in r["caveat"]),
            "router_tip": tip, "router": rv or None, "ssid": (data.get("wifi") or {}).get("ssid")}


# ================================================================ findings
def F(sev, title, detail, fix, device=None, key=None):
    return {"severity": sev, "title": title, "detail": detail, "fix": fix, "device": device, "key": key}


def enrich(data):
    """Classify and risk-score every device (pure function of the saved scan data)."""
    gw, me = data["gateway"], data["my_ip"]
    forwards = collections.defaultdict(list)
    for m in data.get("upnp_mappings") or []:
        forwards[m.get("internal_host")].append(m)
    for dev in data["devices"]:
        cls = classify(dev)
        cls["model"] = best_model(dev) or cls["model"]
        if dev["ip"] == gw:
            cls["category_label"], cls["icon"] = "Router / internet gateway", "🌐"
        elif dev["ip"] == me:
            cls["category_label"], cls["icon"] = "This scanning laptop", "💻"
        else:
            cls["category_label"], cls["icon"] = CATS[cls["category"]][0], CATS[cls["category"]][1]
        nb = dev.get("netbios") or {}
        cls["name"] = cls["name"] or nb.get("name")
        dev["class"] = cls
        dev["kev"] = kev_matches(cls, "network" if dev["ip"] == gw else cls["category"], data.get("_kev"))
        dev["risk"] = assess(dev, cls, data, forwards) if (cls["category"] in IOT_CATS and dev["ip"] not in (gw, me)) else None
        noun = CAT_NOUN.get(cls["category"], "device")
        if dev["ip"] == gw:
            noun = "router"
        if cls["name"]:
            dev["display"] = cls["name"]
        elif cls["vendor"] and not cls["vendor_from_oui_only"]:
            dev["display"] = f"{cls['vendor']} {cls['model'] or noun}" if not (cls["model"] or "").startswith(cls["vendor"]) \
                else cls["model"]
        elif cls["model"]:
            dev["display"] = cls["model"]
        else:
            dev["display"] = f"Unidentified {noun} ({dev['ip']})" if cls["category"] == "unknown" \
                else f"{noun[0].upper() + noun[1:]} ({dev['ip']})"
    return data


def analyze(data, plan=True):
    enrich(data)
    out, good = [], []
    w = data["wifi"]
    kind = classify_wifi_security(w.get("security"))
    sec = w.get("security") or "unknown"
    if kind == "open":
        out.append(F("critical", "Wi-Fi has no password",
                     "Anyone nearby can join the network and see the devices on it.",
                     "Turn on WPA2 or WPA3 'Personal' with a strong password in the router's Wi-Fi settings."))
    elif kind == "wep":
        out.append(F("critical", "Wi-Fi uses WEP encryption", "WEP can be cracked in minutes with free tools.",
                     "Switch to WPA2 or WPA3. If the router can't, replace it."))
    elif kind == "wpa":
        out.append(F("high", "Wi-Fi uses original WPA (TKIP)", "WPA/TKIP is outdated and weaker than WPA2.",
                     "Set the security mode to WPA2-AES or WPA3."))
    elif kind == "wpa2":
        out.append(F("low", "Wi-Fi could use WPA3",
                     f"Security is {sec}, which is fine. WPA3 resists password-guessing better.",
                     "If the router offers 'WPA2/WPA3 mixed' or 'WPA3', turn it on."))
        good.append(f"Wi-Fi is encrypted with WPA2 ({sec}).")
    elif kind.startswith("wpa3"):
        good.append(f"Wi-Fi uses modern WPA3 security ({sec}).")
    else:
        out.append(F("low", "Couldn't read Wi-Fi security type", "The scanning computer didn't report it (or is wired).",
                     "Check the router's Wi-Fi settings: it should say WPA2 or WPA3."))

    dns = data["dns"]
    if dns:
        names = [f"{d} ({KNOWN_DNS.get(d, 'router/ISP' if d == data['gateway'] else 'unknown')})" for d in dns]
        if any(d in FILTERING_DNS for d in dns):
            good.append("DNS blocks known malware sites: " + ", ".join(names) + ".")
        else:
            out.append(F("low", "Consider malware-blocking DNS", "DNS in use: " + ", ".join(names) + ".",
                         "In the router's DNS settings, use Quad9 (9.9.9.9) or Cloudflare 1.1.1.2 "
                         "(1.1.1.3 also filters adult content), so every device is protected."))

    # ---- Wi-Fi neighbourhood: lookalike networks, crowded channel, coverage by room
    survey, ssid = data.get("wifi_survey") or [], w.get("ssid")
    data["_chan"] = None
    if survey:
        twins, alikes = lookalikes(ssid, w.get("security"), survey)
        sig = lambda n: f"{n['dbm']} dBm" if n.get("dbm") is not None else "signal unknown"
        if twins:
            out.append(F("high", "An open network is using your Wi-Fi name",
                         f"Something nearby broadcasts “{ssid}” with no password ({', '.join(sig(n) for n in twins[:3])}). Phones that "
                         "remember the name can join it on their own, and whoever runs it can watch or redirect their traffic "
                         "(an 'evil twin'). It could also be an old extender or router of yours.",
                         ["Check for an old extender or spare router that might be broadcasting it: set a password on it or unplug it.",
                          "If it isn't yours, only join your Wi-Fi when the lock icon shows, and never type passwords into a page it pops up.",
                          "Consider giving your Wi-Fi a more unusual name, so copies stand out."], key="wifi:twin"))
        if alikes:
            risky = [n for n in alikes if n["kind"] in ("open", "wep")]
            out.append(F("high" if risky else "low", f"Lookalike Wi-Fi name nearby: “{alikes[0]['ssid']}”",
                         "A network with a name one or two characters away from yours is nearby: "
                         + "; ".join(f"“{n['ssid']}” ({'open' if n['kind'] in ('open', 'wep') else 'secured'}, {sig(n)})" for n in alikes[:4])
                         + ". It may be a coincidence, or someone hoping people pick the wrong one.",
                         [f"Make sure everyone's devices join “{ssid}” exactly; remove the lookalike from any device that has saved it.",
                          "If it's open and its signal is strong, treat it as hostile: never enter passwords on pages it shows."],
                         key="wifi:lookalike"))
        cl = data["_chan"] = channel_load(ssid, w.get("channel"), survey)
        if cl:
            crowded = (cl["band"] == "2.4" and (cl["loud"] >= 3 or cl["overlapping"] >= 6)) or (cl["band"] != "2.4" and cl["overlapping"] >= 4)
            if crowded:
                fix = []
                if cl["best"]:
                    fix.append(f"Set the 2.4 GHz channel to {cl['best']} (the quietest of 1, 6 and 11 here).")
                elif cl["band"] == "2.4":
                    fix.append("All the usual channels are busy here, so changing channel won't help much. Prefer 5 GHz instead.")
                fix += ["Use 5 GHz for devices that support it: it's less crowded and faster (2.4 GHz reaches further, though).",
                        "If the router is on a fixed channel, try Auto; if Auto keeps landing on a busy channel, fix it to the suggestion."]
                out.append(F("low", f"📶 Wi-Fi channel is crowded (channel {cl['channel']})",
                             f"Your Wi-Fi is on channel {cl['channel']} ({cl['band']} GHz) and shares it with {cl['overlapping']} other "
                             f"network(s) nearby, {cl['loud']} of them loud. Crowding slows Wi-Fi down and causes dropouts."
                             + (f" Channel {cl['channel']} also overlaps the standard channels on both sides." if cl["non_standard"] else ""),
                             fix, key="wifi:congestion"))
            else:
                good.append(f"Your Wi-Fi channel isn't crowded (channel {cl['channel']}, {cl['band']} GHz; {cl['heard']} access points heard nearby).")
        if not twins and not alikes and ssid:
            good.append("No nearby network copies or imitates your Wi-Fi name.")
    rooms = [r for r in data.get("rooms") or [] if r.get("dbm") is not None or r.get("loss_pct") is not None]
    if rooms:
        weak = [r for r in rooms if (r.get("dbm") is not None and r["dbm"] < -75) or (r.get("loss_pct") or 0) >= 20]
        fair = [r for r in rooms if r not in weak and r.get("dbm") is not None and r["dbm"] < -67]
        fixes = ["Put the router somewhere central and raised, out of cupboards and away from the TV, microwave and fish tank.",
                 "If that isn't enough, add a mesh point from the router's maker (or switch to a mesh system). Place it halfway "
                 "between the router and the weak room, not in the weak room itself.",
                 "Avoid plug-in extenders that create a second network name (“…_EXT”): devices cling to the weaker one.",
                 "If there's a network cable (or powerline adapter) near the weak area, a wired mesh point works best."]
        desc = lambda rs: ", ".join(f"{r['room']} ({r['dbm']} dBm{', ' + str(r['loss_pct']) + '% lost' if r.get('loss_pct') else ''})"
                                    if r.get("dbm") is not None else f"{r['room']} ({r.get('loss_pct')}% lost)" for r in rs)
        if weak:
            out.append(F("medium", f"📶 Weak Wi-Fi in {len(weak)} room(s): {', '.join(r['room'] for r in weak)[:60]}",
                         f"Measured on the walk-around: {desc(weak)}. Below about −75 dBm, video calls freeze and smart devices drop off."
                         + (f" Only fair in: {desc(fair)}." if fair else ""), fixes, key="wifi:coverage"))
        elif fair:
            out.append(F("low", f"📶 Wi-Fi is only fair in: {', '.join(r['room'] for r in fair)[:60]}",
                         f"Measured on the walk-around: {desc(fair)}. Fine for browsing; video calls may stutter.", fixes[:2], key="wifi:coverage"))
        else:
            good.append(f"Strong Wi-Fi in all {len(rooms)} room(s) tested.")

    # ---- IPv6: a second road in from the internet, guarded only by the router's IPv6 firewall
    v6 = data.get("ipv6")
    if v6 is not None:
        fw = v6.get("firewall")
        names = {d["ip"]: d.get("display") or d["ip"] for d in data["devices"]}
        v6devs = [names.get(n["ip4"], n["ip4"]) for n in v6.get("neighbours") or [] if n.get("ip4")]
        who = (f" Devices seen using IPv6: {', '.join(v6devs[:8])}{' …' if len(v6devs) > 8 else ''}." if v6devs else "")
        if not v6.get("in_use"):
            good.append("The network doesn't give out public IPv6 addresses, so there's no IPv6 route in from the internet.")
        elif fw and not fw["enabled"]:
            out.append(F("critical", "Router's IPv6 firewall is OFF",
                         f"This network gives devices public IPv6 addresses (prefix {v6.get('prefix')}), and the router reports its IPv6 "
                         "firewall is off. IPv4 may look safe, but over IPv6 these devices can be reached directly from the internet." + who,
                         ["Turn the router's IPv6 firewall on today.",
                          "If the router can't, turn IPv6 off in the router until it's replaced (some services get slightly slower)."],
                         key="ipv6:firewall"))
        elif fw and fw["enabled"]:
            good.append("The router reports its IPv6 firewall is on, so public IPv6 addresses aren't reachable from the internet.")
            if fw.get("pinholes"):
                out.append(F("low", "Devices can open IPv6 holes in the router (UPnP)",
                             "The router lets devices ask for incoming IPv6 'pinholes' without a person approving them." + who,
                             "Turn off UPnP (or 'IPv6 pinholes') unless a game console or app needs it.", key="upnp:ipv6-pinholes"))
        else:
            out.append(F("medium", "Check the router's IPv6 firewall",
                         f"This network gives devices public IPv6 addresses (prefix {v6.get('prefix') or '?'}). Unlike IPv4, they aren't "
                         "hidden behind the router's shared address, so only the router's IPv6 firewall keeps the internet out. "
                         "The router didn't report whether it's on, and a check from inside the home can't test it." + who,
                         ["In the router's IPv6 or Firewall settings, make sure incoming IPv6 traffic is blocked (often called "
                          "'IPv6 firewall', 'inbound filtering', 'Secured' or 'Typical security').",
                          "If there's no such setting, ask the internet provider or router maker whether it blocks unsolicited "
                          "incoming IPv6. Turning IPv6 off is a last resort."], key="ipv6:firewall"))

    # ---- DNS hijack check
    dc = data.get("dns_check") or {}
    srvs = dc.get("servers") or {}
    bad = [(s_, x) for s_, r in srvs.items() for x in r["canary_bad"]]
    susp = [(s_, x) for s_, r in srvs.items() for x in r["suspicious"]]
    if bad or susp:
        lines = [f"{s_} said {x['name']} is {', '.join(x['got'])} (it is always {' / '.join(x['expected'])})" for s_, x in bad] + \
                [f"{s_} sent {x['name']} to {x['got']}: {x['why']}" for s_, x in susp]
        out.append(F("critical", "DNS is giving false answers (possible hijack)",
                     "DNS turns names like paypal.com into addresses. This home's DNS gave wrong answers: " + "; ".join(lines[:5]) +
                     ". Router malware does this to send people to fake banking and email sites. A misconfigured filter can cause it too.",
                     ["Until it's sorted, don't log in to banking or email on this Wi-Fi; use mobile data.",
                      "In the router, check the DNS settings: remove servers nobody recognises, or set Quad9 (9.9.9.9) or Cloudflare (1.1.1.2).",
                      "Update the router's firmware and change its admin password. If the bad setting comes back, factory-reset the router.",
                      "If the wrong server is set on one computer rather than the router, scan that computer for malware."],
                     key="dns:hijack"))
    nx = [(s_, r["nx_redirect"]) for s_, r in srvs.items() if r.get("nx_redirect")]
    if nx:
        out.append(F("low", "Mistyped web addresses get redirected",
                     f"When a web address doesn't exist, {nx[0][0]} answers with {', '.join(nx[0][1][:2])} instead of 'not found'. "
                     "Internet providers do this to show search and ad pages; malware does it too.",
                     "Turn off the provider's 'search assist' / 'DNS assist' in your account, or switch the router's DNS to Quad9 or Cloudflare.",
                     key="dns:nxdomain"))
    answered = [s_ for s_, r in srvs.items() if r.get("answered")]
    if answered and not bad and not susp:
        good.append(f"DNS tells the truth: {', '.join(answered)} gave the right answers for well-known names"
                    + (", matching encrypted DNS and the sites' own HTTPS certificates" if dc.get("online") and dc.get("trusted_ok") else "") + ".")

    gw = data["gateway"]
    devs = data["devices"]
    router = next((d for d in devs if d["ip"] == gw), None)
    rname = "the router"
    if router:
        c = router["class"]
        mk = " ".join(x for x in (c["vendor"], c["model"]) if x)
        if mk:
            rname = f"the router ({mk})"
        for p in router["ports"]:
            name, risk, why = port_info(p)
            if p == 80 and not (router["ports"] and {443, 8443} & set(router["ports"])):
                out.append(F("low", "Router admin page is unencrypted (HTTP only)",
                             "The router's settings page is served without HTTPS, so its password crosses the "
                             "network in plain text.",
                             "Enable HTTPS admin if available; only log in to it from a trusted device.", gw))
            elif p in (23, 2323, 7547):
                out.append(F("critical", f"{name} open on {rname}", why + f" (port {p})",
                             f"Disable {name} on the router (or ask the ISP to) and update its firmware. If the router "
                             "is old or ISP-supplied, ask for a replacement.", gw))
            elif risk in ("high", "critical") or p in (21, 445, 139, 3389, 5900):
                out.append(F("high" if risk in ("high", "critical") else "medium", f"{name} open on {rname}",
                             why + f" (port {p})", f"Turn {name} off on the router unless you use it.", gw))

    if router:
        rk = router.get("kev") or []
        strong = [m for m in rk if m["strength"] == "model"]
        if strong:
            out.append(F("critical", f"{rname[0].upper() + rname[1:]} is on CISA's actively-exploited list",
                         "Attackers are actively exploiting flaws in this router model: "
                         + "; ".join(f"{m['cve']} ({m['name']})" for m in strong[:4]) + ".",
                         ["Update the router's firmware today.",
                          "If the maker has stopped supporting this model, replace it (or ask the ISP for a new one)."],
                         gw, key="router:kev"))
        elif rk:
            out.append(F("medium", "Routers from this maker have actively exploited flaws",
                         f"CISA lists {len(rk)} actively exploited flaw(s) in {router['class']['vendor']} routers "
                         f"(latest added {rk[0]['date']}). This exact model wasn't named.",
                         "Make sure the router's firmware is current and automatic updates are on.", gw, key="router:kev"))

    ex = data.get("exposure") or {}
    idb = ex.get("internetdb") or {}
    if ex.get("cgnat"):
        good.append("The internet provider uses carrier-grade NAT, so devices can't be reached directly from the internet.")
    elif idb.get("error") or (ex and not ex.get("public_ip")):
        out.append(F("low", "Couldn't check what's visible from the internet",
                     f"The internet-exposure lookup failed ({idb.get('error') or 'no public IP found'}).",
                     "Re-run with an internet connection, or check the router's port-forwarding page by hand.", key="exposure:unknown"))
    elif ex.get("public_ip") and idb is not None and "ports" in idb:
        ports = [int(p) for p in idb.get("ports", [])]
        fwd = {str(m.get("external")): m for m in data.get("upnp_mappings") or []}
        name_of = {d["ip"]: d["display"] for d in devs}
        if ports:
            lines, worst = [], "medium"
            for p in ports:
                pname, prisk, _ = port_info(p)
                m = fwd.get(str(p))
                who = f"forwarded to {name_of.get(m['internal_host'], m['internal_host'])}" if m else "the router itself or a manual port forward"
                lines.append(f"{p} ({pname}, {who})")
                if prisk in ("critical", "high") or p in (23, 2323, 7547, 3389, 5900, 445, 554, 8554, 5555, 34567, 37777, 1883):
                    worst = "critical"
                elif p in (80, 443, 8080, 8443, 8000, 8081) and worst != "critical":
                    worst = "high"
            out.append(F(worst, f"{len(ports)} port(s) on this home's internet address are visible to the whole internet",
                         f"Internet scanners (Shodan) have seen these open on {ex['public_ip']}: " + "; ".join(lines) +
                         ". Shodan's data can be a few days or weeks old.",
                         ["In the router, open the port-forwarding and UPnP pages and remove anything you don't need.",
                          "If a camera or recorder is listed, remove its forward and use the maker's app for remote viewing.",
                          "If the router's own admin page is listed, turn off remote/WAN management."], key="exposure:ports"))
        else:
            good.append(f"Nothing on this home's internet address ({ex['public_ip']}) shows up in Shodan's internet-wide scans.")
        vulns = idb.get("vulns") or []
        if vulns:
            kev_ids = {r.get("cveID") for r in (data.get("_kev") or {}).get("vulnerabilities", [])}
            hot = [v for v in vulns if v in kev_ids]
            out.append(F("critical" if hot else "high",
                         f"Internet scanners link {len(vulns)} known vulnerabilit{'y' if len(vulns) == 1 else 'ies'} to this home's address",
                         f"Based on what's visible on {ex['public_ip']} (software versions Shodan saw): {', '.join(vulns[:8])}"
                         f"{' …' if len(vulns) > 8 else ''}." + (f" {len(hot)} of them are on CISA's actively-exploited list: "
                                                                 f"{', '.join(hot[:5])}." if hot else ""),
                         "Close the exposed ports above; then update whatever device was behind them.", key="exposure:vulns"))

    up = data["upnp"]
    if gw and gw in up:
        maps = data.get("upnp_mappings")
        if maps:
            lines = "; ".join(f"port {m['external']}/{m['protocol']} → {m['internal_host']} "
                              f"({m['description'] or 'no description'})" for m in maps[:10])
            out.append(F("high", f"Router has {len(maps)} automatic port forward(s) via UPnP",
                         "Devices have opened holes from the internet into the home: " + lines + ".",
                         "Check each is expected (game consoles and Plex are typical). Turn off UPnP if nothing "
                         "needs it, and remove unknown forwards."))
        else:
            out.append(F("medium", "UPnP is on at the router",
                         "UPnP lets any device on the network open ports to the internet without asking. Malware uses it too.",
                         "Turn UPnP off in the router unless a game console or app needs it."))
    elif gw:
        good.append("The router does not advertise UPnP, so devices can't silently open ports to the internet.")

    # ---- smart devices: one to-do item per risky device
    iot = sorted([d for d in devs if d.get("risk")], key=lambda d: -d["risk"]["score"])
    low = []
    for d in iot:
        r, c = d["risk"], d["class"]
        mk = make_model(c)
        title = f"{c['icon']} {d['display']}"
        if c["name"]:
            title += f" — {CAT_NOUN[c['category']]}"
        if mk and mk not in d["display"]:
            title += f" ({mk})"
        if c["category"] == "unknown" and not r["specific_problems"]:
            continue  # covered by the 'couldn't be identified' item
        if r["tier"] == "low":
            low.append(f"{d['display']} ({d['ip']})")
            continue
        out.append(F(r["tier"], title, " ".join(r["reasons"][1:] or r["reasons"]) + f" [{d['ip']}]",
                     r["actions"], d["ip"], key="dev:" + device_key(d)))
    if low:
        out.append(F("low", f"Keep {len(low)} lower-risk smart device(s) updated",
                     "These look reasonably safe: " + ", ".join(low) + ".",
                     ["Leave automatic updates on in each device's app.", "Move them to a guest/IoT network when convenient."]))
    for d in iot:
        good.extend(f"{d['display']}: {g}" for g in d["risk"]["good"] if "Made by" not in g)

    a = data.get("answers") or {}
    if iot:
        worst = iot[0]["risk"]["tier"]
        sev = "high" if TIER_ORDER[worst] <= TIER_ORDER["high"] else "medium"
        detail = (f"{len(iot)} smart device(s) are on the same network as this laptop, so a hacked gadget could reach "
                  "the family's computers and phones.")
        if a.get("guest_network"):
            detail += " The household has a guest/IoT network, but these devices aren't on it (or this laptop is on it too)."
        out.append(F(sev, "Smart devices share the network with computers and phones", detail,
                     ["Follow the 'Separating smart devices' plan below: it lists which network each device belongs on "
                      "and the quickest way to move them.",
                      "Re-run this check afterwards: the main network should then show only phones, computers and the printer/NAS."],
                     key="iot:shared"))

    gt = data.get("guest_test")
    if gt:
        if gt.get("warning"):
            out.append(F("low", "Guest network test didn't run properly", gt["warning"],
                         "Re-run with: homenet --guest-check <this scan's .json> while on the guest Wi-Fi.", key="guest:invalid"))
        elif gt.get("reachable"):
            names = {d["ip"]: d["display"] for d in devs}
            lst = ", ".join(f"{names.get(r['ip'], r['ip'])} ({r['ip']}" + (f", ports {', '.join(map(str, r['ports']))}" if r["ports"] else ", ping")
                            + ")" for r in gt["reachable"][:10])
            out.append(F("high", f"Guest network '{gt.get('guest_ssid') or '?'}' is NOT isolated from the main network",
                         f"From the guest network we could reach {len(gt['reachable'])} main-network device(s): {lst}. "
                         "Anything hacked on the guest network could reach them too.",
                         ["In the router's guest-network settings, turn OFF 'allow guests to access the local network' / "
                          "'allow guests to see each other and access my local network'.",
                          "If the router can't isolate its guest network, consider a router or mesh system that can."],
                         key="guest:leaky"))
        else:
            good.append(f"The guest network '{gt.get('guest_ssid') or '?'}' is isolated: from it, none of the main network's "
                        "devices could be reached.")
        if gt.get("router_admin_reachable") and not gt.get("warning"):
            out.append(F("medium", "Router settings page is reachable from the guest network",
                         f"From the guest Wi-Fi, the router's admin page answered on port(s) "
                         f"{', '.join(map(str, gt['router_admin_reachable']))}. Guests (or a hacked gadget) can try its password.",
                         "Look for a setting like 'allow guests to access router settings' and turn it off; make sure the "
                         "router admin password is strong.", key="guest:admin"))
        if gt.get("mdns_seen_from_main") and not gt.get("reachable") and not gt.get("warning"):
            good.append("Main-network devices still announce themselves on the guest network (casting may still work), "
                        "but they can't be connected to.")
    unk = [d for d in devs if d["class"]["category"] == "unknown" and d["ip"] not in (gw, data["my_ip"])]
    if unk:
        out.append(F("medium", f"{len(unk)} device(s) couldn't be identified",
                     "Unidentified: " + ", ".join(f"{d['ip']}" + (f" ({d['mac']})" if d.get("mac") else "") for d in unk) + ".",
                     ["Match them up using the router's connected-devices page (it often shows names).",
                      "Anything nobody recognises: block it in the router and change the Wi-Fi password."]))
    # computers/phones exposing risky services
    for d in devs:
        if d["class"]["category"] != "personal" or d["ip"] in (gw, data["my_ip"]):
            continue
        risky = [p for p in d["ports"] if port_info(p)[1] in ("critical", "high", "medium")]
        if risky:
            sev = min((port_info(p)[1] for p in risky), key=lambda s: TIER_ORDER.get(s, 9))
            out.append(F("high" if sev == "critical" else sev if sev in TIER_ORDER else "medium",
                         f"{d['display']} ({d['ip']}) is sharing: " + ", ".join(port_info(p)[0] for p in risky),
                         " ".join(port_info(p)[2] for p in risky),
                         "Turn off sharing/remote features you don't use; make sure any that stay on need a strong password.",
                         d["ip"]))

    rules = [
        ("router_pw_changed", "critical", "Router admin password may still be the default",
         "Default router passwords are printed on stickers and published online.",
         "Log in to the router and set a unique admin password; store it in a password manager.",
         "Router admin password has been changed."),
        ("router_auto_update", "high", "Router firmware may be out of date", "Router bugs are actively exploited; updates fix them.",
         "Turn on automatic updates in the router, or update manually now.", "Router firmware is kept up to date."),
        ("router_age_ok", "high", "Router may be past end-of-support",
         f"Routers that no longer get updates stay vulnerable forever. Check {rname} on the maker's support page.",
         "If it's end-of-life, replace it (or ask the ISP for a new one).", "Router is still supported by its maker."),
        ("wps_off", "medium", "WPS may be on", "WPS PIN mode can be brute-forced to reveal the Wi-Fi password.",
         "Turn off WPS in the router's Wi-Fi settings.", "WPS is off."),
        ("remote_admin_off", "high", "Remote router management may be on",
         "Lets the router's admin page be reached from the internet.", "Turn off remote/WAN management in the router.",
         "Remote router admin is off."),
        ("wifi_pw_strong", "high", "Wi-Fi password may be weak", "Short or guessable Wi-Fi passwords can be cracked offline.",
         "Use a 12+ character passphrase, e.g. four random words.", "Wi-Fi password is strong."),
        ("wifi_pw_limited", "low", "Wi-Fi password is widely shared", "Everyone who has it can see devices on the network.",
         "Give visitors the guest network instead; rotate the main password once a year.", "Main Wi-Fi password is shared carefully."),
        ("devices_update", "high", "Computers/phones may not auto-update", "Most break-ins use bugs that already have a fix.",
         "Turn on automatic updates on every computer, phone and tablet.", "Devices update automatically."),
        ("backups", "high", "No off-device backups",
         "Ransomware, theft or a dead drive would lose photos and documents for good.",
         "Set up a cloud backup or an external drive kept unplugged between backups.", "Important files are backed up."),
        ("mfa_email", "critical", "Email accounts lack two-factor authentication",
         "Email is the master key to every other account (password resets go there).",
         "Turn on 2-step verification for each person's email, ideally with an authenticator app or passkey.",
         "Email accounts use two-factor authentication."),
        ("password_manager", "medium", "No password manager", "Re-used passwords mean one leak unlocks many accounts.",
         "Adopt a password manager (Bitwarden, 1Password, Apple/Google built-in) and use it for new accounts first.",
         "Household uses a password manager."),
        ("iot_accounts_mfa", "high", "Smart-home app accounts lack two-factor login",
         "Most camera break-ins happen through the cloud account (reused passwords), not the device itself.",
         "Turn on two-factor login in the Ring/Nest/Wyze/Alexa/etc. apps and use unique passwords.",
         "Smart-home app accounts use two-factor login."),
    ]
    wps = data.get("wps") or {}
    for key, sev, title, detail, fix, praise in rules:
        if key not in a:
            continue
        if key == "wps_off" and wps.get("how"):
            title = "WPS is on" if wps.get("on") else title
            detail = f"Found by the scan: {wps['how']}. " + detail
            praise = f"WPS is off (checked by the scan: {wps['how']})."
        if a[key] is True:
            good.append(praise)
        elif a[key] is False:
            out.append(F(sev, title, detail, fix, key=f"answer:{key}"))
        else:
            out.append(F(sev, title + " (not sure)", detail + " Nobody was sure, so worth checking.", fix, key=f"answer:{key}"))

    out.sort(key=lambda f: TIER_ORDER[f["severity"]])
    data["_router_guide"] = add_router_steps(out, data)
    if plan:
        data["_plan"] = separation_plan(data)
    return out, good


def score(findings):
    """100 for a clean bill of health, decaying smoothly as problems add up, so it never pins at 0
    and every fix moves it (an urgent item weighs about as much as three 'this week' items)."""
    import math
    weight = {"critical": 20, "high": 6, "medium": 3, "low": 1}
    raw = sum(weight[f["severity"]] for f in findings)
    s = round(100 * math.exp(-raw / 120))
    grade = "A" if s >= 90 else "B" if s >= 75 else "C" if s >= 60 else "D" if s >= 40 else "F"
    return s, grade


# ================================================================== report
CSS = """
body{font:15px/1.5 -apple-system,Segoe UI,Roboto,sans-serif;max-width:1000px;margin:2rem auto;padding:0 1rem;color:#1d2330;background:#fafafa}
h1{margin-bottom:.2rem}h2{margin-top:2.4rem;border-bottom:2px solid #e3e6ec;padding-bottom:.3rem}
.muted{color:#667085}.small{font-size:13px}.card{background:#fff;border:1px solid #e3e6ec;border-radius:10px;padding:1rem 1.2rem;margin:.7rem 0}
.score{display:flex;gap:1.5rem;align-items:center}.grade{font-size:3rem;font-weight:700;width:5rem;height:5rem;border-radius:50%;display:flex;align-items:center;justify-content:center;color:#fff;flex:none}
.tier{border-left:6px solid;padding-left:1rem;margin:1.2rem 0}.critical{border-color:#c0262d}.high{border-color:#e07b00}.medium{border-color:#c9a400}.low{border-color:#3a7bd5}
.f{margin:.8rem 0}.f>b{display:block}.fix{background:#f2f7ff;border-radius:6px;padding:.4rem .7rem;margin-top:.3rem}.fix ul{margin:.2rem 0;padding-left:1.2rem}
.box{display:inline-block;width:1em;height:1em;border:2px solid #667085;border-radius:3px;margin-right:.4rem;vertical-align:-2px}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;padding:.4rem .5rem;border-bottom:1px solid #eceef2;vertical-align:top}
th{background:#f3f4f7}.good li{margin:.2rem 0}.tag{font-size:12px;padding:1px 6px;border-radius:8px;background:#eef0f4;margin:0 3px 3px 0;display:inline-block;white-space:nowrap}
.chips{display:flex;flex-wrap:wrap;gap:.5rem}.chip{background:#fff;border:1px solid #e3e6ec;border-radius:10px;padding:.5rem .8rem;min-width:7rem}.chip b{font-size:1.4rem;display:block}
.dev{border-left:6px solid;}.dev h3{margin:.1rem 0 .3rem;font-size:1.05rem}.meter{height:8px;background:#eceef2;border-radius:4px;overflow:hidden;width:160px;display:inline-block;vertical-align:middle;margin-right:.4rem}
.meter span{display:block;height:100%}.pill{font-size:12px;font-weight:600;color:#fff;border-radius:8px;padding:1px 8px;margin-left:.4rem}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:1rem}.cols ul{margin:.2rem 0;padding-left:1.2rem}@media(max-width:700px){.cols{grid-template-columns:1fr}}
.facts{display:grid;grid-template-columns:repeat(3,1fr);gap:.4rem 1rem;margin:.6rem 0;font-size:14px}
details summary{cursor:pointer;color:#667085;font-size:13px}
@media print{body{background:#fff}.card,.f{break-inside:avoid}details{display:block}}
"""
GRADE_COLOR = {"A": "#1f8a4c", "B": "#4c9a2a", "C": "#c9a400", "D": "#e07b00", "F": "#c0262d"}
TIER_COLOR = {"critical": "#c0262d", "high": "#e07b00", "medium": "#c9a400", "low": "#3a7bd5"}
TIER_WORD = {"critical": "Critical", "high": "High", "medium": "Medium", "low": "Low"}


# ------------------------------------------------------------- report pieces for the newer checks
def channel_chart_svg(counts, mine):
    """Bar chart: how many networks are heard on each 2.4 GHz channel; this home's channel is labelled."""
    W, H, L, B, T = 560, 170, 34, 26, 22
    pw, ph = W - L - 10, H - B - T
    mx = max(max(counts.values() or [0]), 1)
    top = max(2, mx + (mx % 2))
    step = pw / 13
    bw = max(8, step - 6)
    s = [f"<svg viewBox='0 0 {W} {H}' width='100%' style='max-width:{W}px' role='img' "
         f"aria-label='Networks heard per 2.4 GHz channel'>"]
    for v in (0, top // 2, top):
        y = T + ph - ph * v / top
        s.append(f"<line x1='{L}' x2='{W - 10}' y1='{y:.1f}' y2='{y:.1f}' stroke='#e6e8ec' stroke-width='1'/>"
                 f"<text x='{L - 6}' y='{y + 4:.1f}' font-size='11' text-anchor='end' fill='#667085'>{v}</text>")
    for c in range(1, 14):
        n = counts.get(c, 0)
        x = L + (c - 1) * step + (step - bw) / 2
        h = ph * n / top
        y = T + ph - h
        if n:
            r = min(4, h, bw / 2)
            s.append(f"<path d='M{x:.1f},{T + ph:.1f} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} H{x + bw - r:.1f} "
                     f"Q{x + bw:.1f},{y:.1f} {x + bw:.1f},{y + r:.1f} V{T + ph:.1f} Z' fill='#257de0'/>")
        s.append(f"<rect x='{x - 2:.1f}' y='{T}' width='{bw + 4:.1f}' height='{ph}' fill='transparent'>"
                 f"<title>Channel {c}: {n} network(s){' (yours)' if c == mine else ''}</title></rect>")
        s.append(f"<text x='{x + bw / 2:.1f}' y='{H - 8}' font-size='11' text-anchor='middle' fill='#667085'>{c}</text>")
        if c == mine:
            s.append(f"<text x='{x + bw / 2:.1f}' y='{y - 6:.1f}' font-size='12' font-weight='600' text-anchor='middle' "
                     f"fill='#1d2330'>yours</text>")
    s.append("</svg>")
    return "".join(s)


PLAIN = [  # (pattern on the item's key, what to do, why) in words for the fridge sheet
    (r"^answer:mfa_email", "Turn on two-step login for everyone's email", "Email can reset every other password."),
    (r"^answer:password_manager", "Start using a password manager", "Then one leaked password can't open your other accounts."),
    (r"^answer:backups", "Back up your photos and important files", "A broken or stolen computer won't take them with it."),
    (r"^answer:devices_update", "Turn on automatic updates on every phone and computer", "Most break-ins use problems that already have a fix."),
    (r"^answer:iot_accounts_mfa", "Turn on two-step login in your camera and smart-home apps", "Camera break-ins usually happen through the app account."),
    (r"^answer:router_pw_changed", "Change the router's admin password from the one on its sticker", "Sticker passwords are easy to look up."),
    (r"^answer:router_auto_update", "Update the router and turn on automatic updates", "Router flaws are attacked all the time."),
    (r"^answer:router_age_ok", "Check the router still gets updates; replace it if not", "An unsupported router never gets fixed."),
    (r"^answer:wps_off", "Turn off WPS (the pairing-button feature) on the router", "It can be used to work out your Wi-Fi password."),
    (r"^answer:remote_admin_off", "Turn off remote management on the router", "It puts the router's login page on the internet."),
    (r"^answer:wifi_pw_strong", "Change the Wi-Fi password to a long one, like four random words", "Short passwords can be cracked."),
    (r"^answer:wifi_pw_limited", "Give visitors the guest Wi-Fi, not the main password", "Everyone with the main password can see your devices."),
    (r"^router:kev", "Update the router today, or replace it", "Attackers are actively breaking into this router model."),
    (r"^exposure:ports", "Close the doors the internet can see (port forwards on the router)", "Anyone online can try to get in through them."),
    (r"^exposure:vulns", "Update or unplug whatever the internet can see", "Known flaws are visible from outside the home."),
    (r"^dns:hijack", "Get the router's DNS checked before doing online banking", "It's giving false answers, which can send you to fake sites."),
    (r"^dns:nxdomain", "Optional: turn off the provider's 'search page for typos'", "Mistyped addresses get redirected."),
    (r"^ipv6:", "Make sure the router's IPv6 firewall is on", "Without it, gadgets can be reached directly from the internet."),
    (r"^upnp:|upnp", "Turn off UPnP on the router", "It lets gadgets open doors to the internet without asking."),
    (r"^wifi:twin", "Only join your Wi-Fi when the lock icon shows", "An open network nearby is copying your Wi-Fi name."),
    (r"^wifi:lookalike", "Watch out for a Wi-Fi name that looks like yours", "A lookalike network can trick people into joining it."),
    (r"^wifi:coverage", "Fix the weak Wi-Fi spots", "Move the router somewhere central, or add a mesh point."),
    (r"^wifi:congestion", "Move the Wi-Fi to a quieter channel", "Neighbours' networks are slowing yours down."),
    (r"^iot:shared", "Put smart gadgets on the guest Wi-Fi", "Then a hacked gadget can't reach your computers."),
    (r"^guest:", "Make the guest Wi-Fi truly separate", "Right now guests and gadgets can reach your main devices."),
    (r"wi-fi has no password|wi-fi uses wep|original wpa", "Put a strong password on the Wi-Fi (WPA2 or WPA3)", "Anyone nearby can get on it."),
    (r"couldn't be identified", "Help work out what the unknown devices are", "Anything nobody recognises should be blocked."),
]


def plain_words(f):
    k = finding_key(f)
    for rx, what, why in PLAIN:
        if re.search(rx, k, re.I):
            return what, why
    fix = f["fix"][0] if isinstance(f["fix"], list) and f["fix"] else str(f["fix"])
    title = re.sub(r"^[^\w(]+", "", f["title"]).split(" — ")[0]
    if k.startswith("dev:"):
        return f"{title}: {fix[0].lower() + fix[1:]}", (f["detail"].split(". ")[0].rstrip(".") + ".")[:160]
    return fix, (f["detail"].split(". ")[0].rstrip(".") + ".")[:160]


# ================================================================ fix guides
# Plain-language walkthroughs for the five most common fixes, with simple drawings (not screenshots, so they fit any
# brand). Each guide fills in what the check-up knows: the router's brand and address, the cameras it found, the
# gadgets to move. Written to fix-guides.html in the household folder; the shareable report carries them inline.
_INK, _BLUE, _PALE, _LINE, _OK, _BAD = "#1d2330", "#2a64b8", "#eef4fc", "#c9ced8", "#1f8a4c", "#c0262d"


def _svg(body, w=260, h=130):
    return (f"<svg class='pic' viewBox='0 0 {w} {h}' role='img' xmlns='http://www.w3.org/2000/svg' "
            f"font-family='-apple-system,Segoe UI,Roboto,sans-serif'>{body}</svg>")


def _router_box(x, y, label=True):
    return (f"<rect x='{x}' y='{y}' width='110' height='42' rx='8' fill='#fff' stroke='{_INK}' stroke-width='2.5'/>"
            f"<line x1='{x + 22}' y1='{y}' x2='{x + 14}' y2='{y - 22}' stroke='{_INK}' stroke-width='3' stroke-linecap='round'/>"
            f"<line x1='{x + 88}' y1='{y}' x2='{x + 96}' y2='{y - 22}' stroke='{_INK}' stroke-width='3' stroke-linecap='round'/>"
            + "".join(f"<circle cx='{x + 20 + i * 14}' cy='{y + 21}' r='3.5' fill='{_OK}'/>" for i in range(4))
            + (f"<text x='{x + 98}' y='{y + 25}' font-size='9' text-anchor='end' fill='{_INK}'>router</text>" if label else ""))


PIC = {
    "sticker": _svg(
        _router_box(18, 48, False) +
        f"<rect x='140' y='14' width='108' height='104' rx='8' fill='#fff' stroke='{_LINE}' stroke-width='2'/>"
        f"<text x='150' y='34' font-size='10' font-weight='700' fill='{_INK}'>Label underneath</text>"
        f"<text x='150' y='54' font-size='9' fill='#667085'>Wi-Fi name: …</text>"
        f"<text x='150' y='70' font-size='9' fill='#667085'>Wi-Fi password: …</text>"
        f"<rect x='145' y='80' width='98' height='30' rx='5' fill='{_PALE}' stroke='{_BLUE}' stroke-width='2'/>"
        f"<text x='150' y='93' font-size='9' font-weight='700' fill='{_BLUE}'>Admin / router login</text>"
        f"<text x='150' y='105' font-size='9' fill='{_BLUE}'>password: admin1234</text>"
        f"<path d='M128 74 Q134 86 142 92' fill='none' stroke='{_BLUE}' stroke-width='2' marker-end='url(#a)'/>"
        f"<defs><marker id='a' viewBox='0 0 10 10' refX='8' refY='5' markerWidth='6' markerHeight='6' orient='auto'>"
        f"<path d='M0 0L10 5L0 10z' fill='{_BLUE}'/></marker></defs>"),
    "browser": _svg(
        f"<rect x='10' y='12' width='240' height='106' rx='10' fill='#fff' stroke='{_INK}' stroke-width='2.5'/>"
        f"<line x1='10' y1='34' x2='250' y2='34' stroke='{_LINE}' stroke-width='2'/>"
        + "".join(f"<circle cx='{24 + i * 12}' cy='23' r='3.5' fill='{_LINE}'/>" for i in range(3)) +
        f"<rect x='62' y='16' width='176' height='14' rx='7' fill='{_PALE}' stroke='{_BLUE}' stroke-width='1.5'/>"
        f"<text x='72' y='27' font-size='10' fill='{_BLUE}' font-family='ui-monospace,Menlo,monospace'>{{gw}}</text>"
        f"<text x='130' y='60' font-size='11' font-weight='700' fill='{_INK}' text-anchor='middle'>Router login</text>"
        f"<rect x='70' y='68' width='120' height='16' rx='4' fill='#fff' stroke='{_LINE}' stroke-width='1.5'/>"
        f"<text x='76' y='80' font-size='9' fill='#667085'>••••••••</text>"
        f"<rect x='100' y='90' width='60' height='18' rx='5' fill='{_BLUE}'/>"
        f"<text x='130' y='103' font-size='10' font-weight='700' fill='#fff' text-anchor='middle'>Sign in</text>"),
    "newpass": _svg(
        f"<rect x='20' y='30' width='220' height='30' rx='6' fill='#fff' stroke='{_BLUE}' stroke-width='2'/>"
        f"<text x='30' y='50' font-size='12' fill='{_INK}' font-family='ui-monospace,Menlo,monospace'>maple-river-lantern-42</text>"
        f"<text x='20' y='22' font-size='10' font-weight='700' fill='{_INK}'>New admin password</text>"
        f"<rect x='20' y='74' width='220' height='42' rx='6' fill='{_PALE}'/>"
        f"<text x='30' y='92' font-size='10' fill='{_INK}'>Three or four random words, plus a number.</text>"
        f"<text x='30' y='107' font-size='10' fill='{_INK}'>Long beats complicated, and it's easier to type.</text>"),
    "update": _svg(
        _router_box(16, 50) +
        f"<rect x='144' y='30' width='104' height='16' rx='8' fill='{_PALE}' stroke='{_BLUE}' stroke-width='1.5'/>"
        f"<rect x='146' y='32' width='62' height='12' rx='6' fill='{_BLUE}'/>"
        f"<text x='196' y='24' font-size='10' font-weight='700' fill='{_INK}' text-anchor='middle'>Updating… 60%</text>"
        f"<g transform='translate(170 62)'><rect x='0' y='12' width='30' height='22' rx='4' fill='#fff' stroke='{_INK}' stroke-width='2'/>"
        f"<line x1='9' y1='0' x2='9' y2='12' stroke='{_INK}' stroke-width='3'/><line x1='21' y1='0' x2='21' y2='12' stroke='{_INK}' stroke-width='3'/>"
        f"<line x1='15' y1='34' x2='15' y2='50' stroke='{_INK}' stroke-width='3'/>"
        f"<circle cx='15' cy='23' r='26' fill='none' stroke='{_BAD}' stroke-width='3'/>"
        f"<line x1='-3' y1='5' x2='33' y2='41' stroke='{_BAD}' stroke-width='3'/></g>"
        f"<text x='240' y='124' font-size='9' fill='{_BAD}' text-anchor='end' font-weight='700'>don't unplug it</text>"),
    "guest": _svg(
        f"<rect x='8' y='10' width='116' height='110' rx='10' fill='{_PALE}' stroke='{_BLUE}' stroke-width='2'/>"
        f"<text x='66' y='28' font-size='10' font-weight='700' fill='{_BLUE}' text-anchor='middle'>Main Wi-Fi</text>"
        f"<text x='66' y='60' font-size='22' text-anchor='middle'>💻 📱</text>"
        f"<text x='66' y='90' font-size='9' fill='{_INK}' text-anchor='middle'>computers, phones,</text>"
        f"<text x='66' y='102' font-size='9' fill='{_INK}' text-anchor='middle'>tablets, printer</text>"
        f"<rect x='136' y='10' width='116' height='110' rx='10' fill='#fff7ed' stroke='#c2410c' stroke-width='2'/>"
        f"<text x='194' y='28' font-size='10' font-weight='700' fill='#c2410c' text-anchor='middle'>Guest Wi-Fi</text>"
        f"<text x='194' y='60' font-size='22' text-anchor='middle'>🎥 💡 📺</text>"
        f"<text x='194' y='90' font-size='9' fill='{_INK}' text-anchor='middle'>cameras, plugs, TVs,</text>"
        f"<text x='194' y='102' font-size='9' fill='{_INK}' text-anchor='middle'>visitors</text>"
        f"<line x1='130' y1='14' x2='130' y2='116' stroke='{_INK}' stroke-width='4' stroke-dasharray='6 4'/>"),
    "camera": _svg(
        f"<g transform='translate(40 30)'><rect x='0' y='10' width='86' height='52' rx='12' fill='#fff' stroke='{_INK}' stroke-width='2.5'/>"
        f"<circle cx='43' cy='36' r='18' fill='{_PALE}' stroke='{_INK}' stroke-width='2.5'/><circle cx='43' cy='36' r='7' fill='{_INK}'/>"
        f"<rect x='34' y='62' width='18' height='18' fill='{_INK}'/></g>"
        f"<g transform='translate(160 40)'><path d='M12 26V16a16 16 0 0 1 32 0v10' fill='none' stroke='{_OK}' stroke-width='5'/>"
        f"<rect x='2' y='26' width='52' height='40' rx='8' fill='{_OK}'/><circle cx='28' cy='44' r='5' fill='#fff'/>"
        f"<rect x='26' y='46' width='4' height='10' fill='#fff'/></g>"),
    "code": _svg(
        f"<rect x='88' y='6' width='84' height='118' rx='14' fill='#fff' stroke='{_INK}' stroke-width='2.5'/>"
        f"<rect x='96' y='18' width='68' height='90' rx='4' fill='{_PALE}'/>"
        f"<text x='130' y='44' font-size='9' fill='{_INK}' text-anchor='middle'>Your sign-in code</text>"
        f"<text x='130' y='70' font-size='17' font-weight='800' fill='{_BLUE}' text-anchor='middle' letter-spacing='1'>482 913</text>"
        f"<text x='130' y='92' font-size='8' fill='#667085' text-anchor='middle'>never share it</text>"
        f"<text x='40' y='62' font-size='9' fill='{_INK}' text-anchor='middle'>password</text>"
        f"<text x='40' y='76' font-size='16' text-anchor='middle'>🔑</text>"
        f"<text x='72' y='72' font-size='16' fill='{_INK}' text-anchor='middle'>+</text>"
        f"<text x='220' y='62' font-size='9' fill='{_INK}' text-anchor='middle'>= only you</text>"
        f"<text x='220' y='80' font-size='16' text-anchor='middle'>✅</text>"),
}

TWO_FACTOR_PLACES = [
    ("Gmail / Google", "myaccount.google.com → Security → 2-Step Verification"),
    ("Outlook / Hotmail / Microsoft", "account.microsoft.com → Security → Two-step verification (under 'Advanced security options' on some accounts)"),
    ("iCloud / Apple Account", "On an iPhone: Settings → your name → Sign-In & Security → Two-Factor Authentication"),
    ("Yahoo", "Account info → Account security → 2-step verification"),
    ("Ring", "Ring app → menu → Control Center → Two-Step Verification"),
    ("Nest / Google Home", "Uses the Google account: turn on 2-Step Verification for it"),
    ("Wyze", "Wyze app → Account → Security → Two-Factor Authentication"),
    ("Amazon / Alexa", "amazon.com → Account → Login & security → 2-step verification"),
]


def guide_for(f, data):
    """Which fix guide helps with this to-do item, if any."""
    k = finding_key(f)
    if k == "answer:router_pw_changed" or k == "guest:admin":
        return "router-password"
    if k in ("answer:router_auto_update", "answer:router_age_ok", "router:kev"):
        return "firmware"
    if k in ("answer:guest_network", "iot:shared") or k.startswith("guest:"):
        return "guest-network"
    if k in ("answer:mfa_email", "answer:iot_accounts_mfa"):
        return "two-factor"
    if k.startswith("dev:") and f.get("device"):
        d = next((x for x in data.get("devices", []) if x["ip"] == f["device"]), None)
        cat = ((d or {}).get("class") or (classify(d) if d else {})).get("category")
        if f["device"] == data.get("gateway"):
            return "firmware"
        if cat in ("camera", "dvr"):
            return "camera-passwords"
    return None


GUIDE_TITLES = {"router-password": "Change the router's admin password", "firmware": "Update the router's software",
                "guest-network": "Put gadgets on a guest Wi-Fi", "camera-passwords": "Lock down the cameras",
                "two-factor": "Turn on two-step sign-in"}


def guides_html(data, findings, link_prefix="fix-guides.html#"):
    """The five guides as HTML sections (no page wrapper), the ones on this home's to-do list first."""
    e = html.escape
    brand, guide = router_brand(data)
    gw = data.get("gateway") or "192.168.1.1"
    how = lambda setting: router_how(setting, data, brand, guide)
    needed = {}
    for f in findings:
        g = guide_for(f, data)
        if g:
            needed.setdefault(g, []).append(f["title"])
    cams = [d for d in data.get("devices", []) if (d.get("class") or {}).get("category") in ("camera", "dvr")]
    plan = data.get("_plan") or {}
    movers = [r for r in plan.get("rows", []) if r.get("dest") == "iot"]
    ssid = (data.get("wifi") or {}).get("ssid") or "your Wi-Fi"
    tip = "<p class='tip'>Menus differ between models and change with updates. If a step doesn't match, look for a similarly named item, or search the web for your router model plus the setting's name.</p>"
    step = lambda n, text, pic=None: (f"<li><div class='st'><span class='num'>{n}</span><div>{text}</div></div>"
                                      + (f"<div class='picbox'>{pic}</div>" if pic else "") + "</li>")
    sections = {}

    sections["router-password"] = (
        "<p class='why'>The router is the front door to everything on the Wi-Fi. If its settings are still protected by the "
        "password printed on it (or 'admin'), anyone on the Wi-Fi, or a hacked gadget, could change them: send you to fake "
        "websites, turn off protections, or let others in. This is <b>not</b> the Wi-Fi password; nobody else needs this one.</p>"
        "<p class='meta'>⏱ About 10 minutes · You need: a computer or phone on the Wi-Fi, and the current router password</p><ol>"
        + step(1, "Find the router's current <b>admin</b> (login) password. It's usually on the label underneath, separate from the Wi-Fi password.", PIC["sticker"])
        + step(2, f"Open the router's settings. {e(how('admin'))}", PIC["browser"].replace("{gw}", e(gw)))
        + step(3, f"Sign in, then find the admin password setting. {e(how('admin_password'))}")
        + step(4, "Choose a new password: three or four random words and a number. Save it in your password manager, or write "
                  "it on paper kept with the router (not on the router).", PIC["newpass"])
        + step(5, "Save. The router may sign you out: sign in again with the new password to check it worked.")
        + "</ol>" + tip)

    sections["firmware"] = (
        "<p class='why'>Router makers fix security holes with software updates (\"firmware\"). An out-of-date router is one of "
        "the most common ways homes get attacked, and it's an easy fix.</p>"
        "<p class='meta'>⏱ 10–20 minutes, mostly waiting · Best done when nobody needs the internet</p><ol>"
        + step(1, f"Open the router's settings and sign in. {e(how('admin'))}")
        + step(2, f"Find the update page. {e(how('firmware'))}")
        + step(3, "Choose <b>Check for updates</b>. If one is found, start it.")
        + step(4, "Wait. The internet goes off for a few minutes and the lights may blink. <b>Don't unplug or restart the "
                  "router</b> until it's finished.", PIC["update"])
        + step(5, "Turn on <b>automatic updates</b> if there's a switch for it, so this happens by itself from now on.")
        + step(6, "If the router says it hasn't had an update in years, or the maker no longer supports it, it's time to "
                  "replace it. Most routers get updates for about 5 years.")
        + "</ol>" + tip)

    move_list = ""
    if movers:
        move_list = ("<p><b>Gadgets the check-up suggests moving:</b></p><ul class='cols2'>" +
                     "".join(f"<li>{e(r['icon'])} {e(r['display'])}</li>" for r in movers[:16]) + "</ul>")
    sections["guest-network"] = (
        "<p class='why'>Cheap smart gadgets are the easiest things on a home network to hack. A separate guest Wi-Fi for them "
        "(and for visitors) means a hacked plug or camera can't reach the family's computers and phones.</p>"
        "<p class='meta'>⏱ 15 minutes to set up, then a few minutes per gadget</p><ol>"
        + step(1, f"Open the router's settings and sign in. {e(how('admin'))}")
        + step(2, f"Turn on the guest network. {e(how('guest'))}", PIC["guest"])
        + step(3, f"Give it its own name and password, e.g. <b>{e(ssid)}-Gadgets</b>. Most gadgets only use 2.4 GHz, so make "
                  "sure that band is on.")
        + step(4, "Make sure guests <b>can't reach the local network</b>: the setting is often called 'Allow guests to see "
                  "each other and access my local network' (turn it <b>off</b>) or 'Isolation' (turn it <b>on</b>).")
        + step(5, "Move gadgets one at a time: in each gadget's app, look for 'Change Wi-Fi network'. If there isn't one, "
                  "remove the gadget in the app and set it up again while your phone is on the guest Wi-Fi. Keep computers, "
                  "phones and the printer on the main Wi-Fi.")
        + step(6, "At the next check-up, Homenet tests that the guest Wi-Fi really is separated.")
        + "</ol>" + move_list + tip)

    cam_list = ""
    if cams:
        cam_list = ("<p><b>Cameras and recorders found:</b></p><ul>" +
                    "".join(f"<li>{e((d.get('class') or {}).get('icon') or '🎥')} {e(d.get('display') or d['ip'])}</li>" for d in cams[:10]) + "</ul>")
    sections["camera-passwords"] = (
        "<p class='why'>Cameras see inside and around the home, so they're the gadgets attackers want most. Many cheaper "
        "models ship with no password, or one that's the same on every camera.</p>"
        "<p class='meta'>⏱ About 10 minutes per camera · You need: the camera's app and its account</p><ol>"
        + step(1, "Open the camera's app (Ring, Wyze, Reolink, Eufy, Hik-Connect…) and give the <b>account</b> a strong password "
                  "you don't use anywhere else.", PIC["camera"])
        + step(2, "Turn on two-step sign-in for the account (see the next guide).")
        + step(3, "In the camera's own settings, set a <b>device password</b>. If there's an option like 'RTSP', 'ONVIF' or "
                  "'local streaming' that nobody uses, turn it off.")
        + step(4, "Update the camera: look for 'Firmware' or 'Device info' in the app, and turn on automatic updates if offered.")
        + step(5, "Check who the camera is shared with (often 'Shared users' or 'Members') and remove anyone who shouldn't see it.")
        + step(6, "Very old or no-name cameras that can't be updated are best replaced, or at least moved to the guest Wi-Fi.")
        + "</ol>" + cam_list)

    places = "".join(f"<tr><td><b>{e(a)}</b></td><td>{e(b)}</td></tr>" for a, b in TWO_FACTOR_PLACES)
    sections["two-factor"] = (
        "<p class='why'>With two-step sign-in, a stolen password isn't enough: signing in on a new device also needs a code "
        "from your phone. Email comes first, because whoever controls your email can reset every other password.</p>"
        "<p class='meta'>⏱ 5 minutes per account · You need: your phone</p><ol>"
        + step(1, "Start with the main email accounts, then the camera and smart-home apps.", PIC["code"])
        + step(2, "Open the account's security settings and turn on two-step sign-in (where to find it is below).")
        + step(3, "Choose how to get codes: an authenticator app or the phone's built-in passkey/prompt is best; text messages are fine.")
        + step(4, "Save the <b>backup codes</b> it offers: print them or write them down and keep them somewhere safe at home.")
        + step(5, "Never read a code out to someone who calls or texts you, even if they say they're the bank or tech support.")
        + "</ol><table class='where'><tr><th>Account</th><th>Where to turn it on</th></tr>" + places + "</table>"
        "<p class='tip'>These menus change from time to time. If one has moved, search the web for the service's name plus "
        "'two-step verification'.</p>")

    order = sorted(GUIDE_TITLES, key=lambda g: (g not in needed, list(GUIDE_TITLES).index(g)))
    toc = "".join(f"<li><a href='{link_prefix}{g}'>{e(GUIDE_TITLES[g])}</a>"
                  + (" <span class='onlist'>on your to-do list</span>" if g in needed else "") + "</li>" for g in order)
    out = [f"<nav class='toc'><ol>{toc}</ol></nav>"]
    for g in order:
        badge = (f"<p class='forthis'>On your to-do list: {e('; '.join(needed[g][:3]))}</p>" if g in needed else "")
        out.append(f"<section class='guide' id='{g}'><h2>{e(GUIDE_TITLES[g])}</h2>{badge}{sections[g]}</section>")
    return "".join(out)


GUIDE_CSS = (".toc ol{padding-left:1.3rem}.toc li{margin:.2rem 0}.onlist,.forthis{background:#fff4e5;color:#8a3b00;border-radius:6px;"
             "padding:1px 7px;font-size:13px}.forthis{display:inline-block;margin:.2rem 0 .4rem}"
             ".guide{background:#fff;border:1px solid #e3e6ec;border-radius:12px;padding:1rem 1.3rem;margin:1.2rem 0;break-before:page}"
             ".guide h2{margin-top:.2rem;border:0}.guide .why{font-size:16px}.guide .meta{color:#667085;font-size:14px}"
             ".guide ol{list-style:none;padding:0;margin:.8rem 0}.guide li{margin:0 0 1rem}"
             ".st{display:flex;gap:.8rem;align-items:flex-start;font-size:16px}.num{flex:none;width:1.9rem;height:1.9rem;border-radius:50%;"
             "background:#2a64b8;color:#fff;font-weight:700;display:flex;align-items:center;justify-content:center}"
             ".picbox{margin:.5rem 0 0 2.7rem}.pic{width:100%;max-width:340px;height:auto;background:#f8fafc;border-radius:10px}"
             ".tip{color:#667085;font-size:13px}.cols2{columns:2}.where{margin-top:.5rem}"
             "@media print{.guide{border:0;padding:0}.toc{display:none}}")


def render_guides(data, findings, path):
    e = html.escape
    page = (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Homenet fix guides: {e(data['household'])}</title>{FAVICON}"
            f"<style>{CSS}{BRAND_CSS}{GUIDE_CSS}</style></head><body>"
            f"{brand_header('Fix guides', 'Step by step, in plain words')}"
            f"<p class='muted'>{e(data['household'])} · Five common fixes, each a few minutes. The ones on your to-do list come first. "
            "Print a guide, or keep this page open on a phone while you work. Nothing here needs special skills.</p>"
            + guides_html(data, findings, "#") + "</body></html>")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(page)
    return path


def render_fridge(data, findings, path, tr=None):
    """One printable page: the three things to do next, in plain words."""
    e = html.escape
    s, g = score(findings)
    top = findings[:3]
    who = data.get("auditor") or ""
    self_run = who.strip().lower() in ("", "you", "a friend", "me")  # easy mode: the family ran it themselves
    ask = "someone who knows routers" if self_run else who
    tell = "whoever helps you with tech" if self_run else who
    due = None
    if tr and tr.get("items"):
        due = suggested_next_visit(tr)[0]
    cards = []
    for i, f in enumerate(top, 1):
        what, why = plain_words(f)
        gid = guide_for(f, data)
        notes = ([f"Guide: “{e(GUIDE_TITLES[gid])}”"] if gid else []) + \
            ([f"Router setting: ask {e(ask)} if you're unsure."] if f.get("router_setting") else [])
        helper = f" <span class='who'>{' · '.join(notes)}</span>" if notes else ""
        cards.append(f"<div class='todo'><div class='n'>{i}</div><div><div class='what'>{e(what)}</div>"
                     f"<div class='why'>Why: {e(why)}{helper}</div></div><div class='tick'>☐ Done</div></div>")
    if not cards:
        cards.append("<div class='todo'><div class='n'>✓</div><div><div class='what'>Nothing urgent right now.</div>"
                     "<div class='why'>Keep the habits below going.</div></div></div>")
    more = len(findings) - len(top)
    css = ("@page{size:auto;margin:12mm}body{font:17px/1.45 -apple-system,Segoe UI,Roboto,sans-serif;color:#1d2330;max-width:760px;"
           "margin:1.1rem auto;padding:0 1rem}h1{font-size:30px;margin:0 0 .2rem}.sub{color:#667085;margin-bottom:1.2rem}"
           ".todo{display:flex;gap:1rem;align-items:flex-start;border:2px solid #1d2330;border-radius:14px;padding:.8rem 1.1rem;"
           "margin:.6rem 0;break-inside:avoid}.n{font-size:34px;font-weight:800;width:2.4rem;flex:none;text-align:center}"
           ".what{font-size:22px;font-weight:700;line-height:1.25}.why{margin-top:.3rem;color:#3a4150}.who{display:block;font-size:14px;"
           "color:#667085;margin-top:.2rem}.tick{margin-left:auto;font-size:18px;white-space:nowrap;flex:none}"
           ".habits{margin-top:1.1rem;border-top:2px dashed #c9ced8;padding-top:.8rem}.habits li{margin:.25rem 0}"
           ".foot{margin-top:1.2rem;font-size:15px;color:#3a4150}.grade{display:inline-block;background:" + GRADE_COLOR[g] +
           ";color:#fff;border-radius:8px;padding:0 .5rem;font-weight:700}")
    body = (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Homenet fridge sheet: {e(data['household'])}</title>{FAVICON}"
            f"<style>{css}{BRAND_CSS}.brand img{{width:40px;height:40px}}.brand h1{{font-size:30px}}</style></head><body>"
            f"{brand_header('📌 Our home internet: ' + (str(len(top)) + ' thing' + ('s' if len(top) != 1 else '') if top else 'no things') + ' to do', 'Homenet fridge sheet')}"
            f"<div class='sub'>{e(data['household'])} · checked {e(data['date'].rsplit(' ', 1)[0])} "
            f"{'' if self_run else 'by ' + e(who) + ' '}· grade <span class='grade'>{g}</span></div>" + "".join(cards) +
            (f"<p class='why'>Plus {more} smaller item(s) in the full report.</p>" if more > 0 else "") +
            "<div class='habits'><b>Every day</b><ul>"
            "<li>Install updates when your phone or computer asks.</li>"
            "<li>Never give a code or password to someone who calls or texts you, even if they say they're the bank or tech support.</li>"
            + ("<li>Visitors and new gadgets go on the <b>guest</b> Wi-Fi.</li>"
               if (data.get("answers") or {}).get("guest_network") or data.get("guest_test") else
               f"<li>Before adding a new smart gadget, ask {e(ask)} about a separate guest Wi-Fi for it.</li>") +
            f"<li>Something odd (pop-ups, new devices, slow internet)? Tell {e(tell)}.</li></ul></div>"
            f"<div class='foot'>{'Next check-up: <b>' + e(due.strftime('%B %Y')) + '</b> · ' if due else ''}"
            "Step-by-step guides: <b>fix-guides.html</b></div>"
            "</body></html>")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    return path


def render_wifi_section(data, e):
    """Coverage by room, channel crowding and lookalike networks."""
    survey, rooms, cl = data.get("wifi_survey") or [], data.get("rooms") or [], data.get("_chan")
    if not (survey or rooms):
        return ""
    w = data["wifi"]
    p = ["<h2>Wi-Fi: coverage, neighbours and channel</h2>"]
    if rooms:
        rows = []
        for r in rooms:
            word, col = signal_word(r.get("dbm"))
            pct = 0 if r.get("dbm") is None else max(4, min(100, round((r["dbm"] + 95) * 100 / 50)))
            ping = "–" if r.get("ping_ms") is None else f"{r['ping_ms']} ms" + (f", {r['loss_pct']}% lost" if r.get("loss_pct") else "")
            rows.append(f"<tr><td><b>{e(r['room'])}</b></td><td><span class='meter'><span style='width:{pct}%;background:{col}'></span>"
                        f"</span>{'' if r.get('dbm') is None else str(r['dbm']) + ' dBm'}</td>"
                        f"<td><b style='color:{col}'>{'●' if word != 'unknown' else '○'} {e(word.capitalize())}</b></td><td>{e(ping)}</td></tr>")
        p.append("<div class='card'><b>📶 Signal by room</b><p class='small muted'>Measured by carrying the laptop around. "
                 "Strong ≥ −60 dBm · good ≥ −67 · fair ≥ −75 (video calls may stutter) · weak below that. "
                 "Router round-trip shows whether the weak spots actually drop data.</p>"
                 "<table><tr><th>Room</th><th>Signal</th><th>Verdict</th><th>Router round-trip</th></tr>" + "".join(rows) + "</table></div>")
    if survey:
        twins, alikes = lookalikes(w.get("ssid"), w.get("security"), survey)
        tw = {id(n) for n in survey if any(n.get("bssid") == t.get("bssid") and n.get("channel") == t.get("channel") for t in twins)}
        mine = [n for n in survey if n.get("ssid") and n["ssid"] == w.get("ssid") and id(n) not in tw]
        bands = sorted({n["band"] for n in mine if n.get("band")})
        txt = (f"This laptop hears <b>{len(survey)}</b> Wi-Fi access point(s). Your network “{e(w.get('ssid') or '?')}” is broadcast by "
               f"{len(mine)} of them" + (f" on {' and '.join(b + ' GHz' for b in bands)}" if bands else "")
               + (f", plus {len(twins)} open cop{'y' if len(twins) == 1 else 'ies'} that may not be yours" if twins else "") + ".")
        look = ""
        if twins or alikes:
            look = "<p><b>Lookalikes:</b> " + "; ".join(
                f"“{e(n['ssid'])}” ({'open, no password' if n['kind'] in ('open', 'wep') else 'secured'}"
                f"{', ' + str(n['dbm']) + ' dBm' if n.get('dbm') is not None else ''})" for n in twins + alikes) + ". See the to-do list.</p>"
        else:
            look = "<p class='small'>No networks nearby copy or imitate your Wi-Fi name. 👍</p>"
        chart = ""
        if cl and cl["band"] == "2.4" and any(cl["counts24"].values()):
            chart = ("<p class='small muted' style='margin-bottom:0'>Networks heard on each 2.4 GHz channel (neighbours on "
                     "nearby channels interfere too; 1, 6 and 11 don't overlap each other)</p>"
                     + channel_chart_svg({int(k): v for k, v in cl["counts24"].items()}, cl["channel"]))
        elif cl:
            chart = (f"<p class='small'>Your Wi-Fi is on channel {cl['channel']} ({cl['band']} GHz), shared with "
                     f"{cl['overlapping']} other network(s) loud enough to matter.</p>")
        p.append(f"<div class='card'><b>📡 Wi-Fi neighbourhood</b><p>{txt}</p>{look}{chart}</div>")
    return "".join(p)


def render_v6_dns_cards(data, e):
    out = []
    v6 = data.get("ipv6")
    if v6 is not None:
        fw = v6.get("firewall")
        nd = len(v6.get("neighbours") or [])
        if not v6.get("in_use"):
            body = ("This network doesn't hand out public IPv6 addresses, so there's no IPv6 route in from the internet."
                    + (f" ({nd} device(s) use IPv6 locally only.)" if nd else ""))
        else:
            fwtxt = ("<b style='color:#1f8a4c'>on</b> (reported by the router)" if fw and fw["enabled"] else
                     "<b style='color:#c0262d'>OFF</b> (reported by the router)" if fw else
                     "<b>not reported</b>. Check it in the router settings (see the to-do list)")
            body = (f"Devices get <b>public IPv6 addresses</b> (prefix {e(v6.get('prefix') or '?')}). {nd} device(s) answered on IPv6. "
                    f"With IPv6, only the router's firewall keeps the internet out. IPv6 firewall: {fwtxt}.")
        out.append(f"<div class='card'><b>🌐 IPv6</b><p>{body}</p></div>")
    dc = data.get("dns_check")
    if dc and dc.get("servers"):
        rows = []
        for srv, r in dc["servers"].items():
            name = KNOWN_DNS.get(srv, "router" if srv == data.get("gateway") else "your provider / other")
            if not r["answered"]:
                verdict = "<span class='muted'>didn't answer</span>"
            elif r["canary_bad"] or r["suspicious"]:
                verdict = "<b style='color:#c0262d'>✖ false answers</b>"
            else:
                verdict = "<b style='color:#1f8a4c'>✔ truthful</b>" + (" · <span class='small'>redirects typos</span>" if r["nx_redirect"] else "")
            rows.append(f"<tr><td>{e(srv)} <span class='small muted'>{e(name)}</span></td><td>{verdict}</td></tr>")
        how = ("Asked each DNS server for names whose answers never change, and for popular sites; those answers were compared "
               "with encrypted DNS (Cloudflare/Google) and confirmed with the sites' HTTPS certificates."
               if dc.get("online") else "Asked each DNS server for names whose answers never change (offline mode: popular sites weren't compared).")
        out.append(f"<div class='card'><b>🧭 Do the DNS answers tell the truth?</b><table>{''.join(rows)}</table>"
                   f"<p class='small muted'>{e(how)}</p></div>")
    return "".join(out)


def render_router_guide(data, e):
    rg = data.get("_router_guide") or {}
    used = rg.get("used") or []
    if not used:
        return ""
    brand, guide = rg.get("brand"), rg.get("guide") or {}
    gw = data.get("gateway") or "192.168.1.1"
    rows = [("admin", guide.get("admin") or GENERIC_GUIDE["admin"])] + [(s, guide.get(s) or GENERIC_GUIDE[s]) for s in used]
    gen = " <span class='small muted'>(general advice)</span>" if brand else ""
    trs = "".join(f"<tr><th style='width:32%'>{e(SETTING_NAME[s])}</th><td>{e(t.format(gw=gw))}"
                  f"{'' if s in guide else gen}</td></tr>"
                  for s, t in rows)
    rt = next((d for d in data["devices"] if d["ip"] == data.get("gateway")), None)
    model = make_model((rt or {}).get("class") or {}) or brand or "router"
    search = "https://duckduckgo.com/?q=" + urllib.parse.quote(f"{model} user manual")
    return (f"<h2>Router settings guide{': ' + e(brand) if brand else ''}</h2><div class='card'>"
            + ("" if brand else "<p class='small muted'>The router's brand wasn't recognised, so these are general directions. "
               "Tell the tool the brand next time (it asks) for exact steps.</p>") +
            f"<table>{trs}</table><p class='small muted'>Typical menu paths: names move between models and firmware versions. "
            f"If a menu isn't there, search the <a href='{e(search)}'>router's manual</a> for the setting's name.</p></div>")


# ------------------------------------------------------------- home map: rooms, where devices are, network diagram
ROOM_WORDS = ["living room", "family room", "kitchen", "dining room", "garage", "basement", "attic", "office", "study",
              "den", "hallway", "hall", "landing", "porch", "front door", "back door", "doorbell", "driveway", "garden",
              "yard", "patio", "deck", "nursery", "laundry", "utility", "bathroom", "main bedroom", "master bedroom",
              "guest room", "playroom", "bedroom", "shed", "loft", "lounge", "conservatory"]


def place_key(d):
    """Stable key for remembering where a device lives (randomized phone MACs change, so they fall back to the IP)."""
    mac = d.get("mac")
    return "mac:" + mac if mac and not mac_is_randomized(mac) else "ip:" + d["ip"]


MAX_FLOORS = 3  # floors above ground; a basement can be added on top of these


def parse_floors(text):
    """'2' → two floors; '3b' / '3 + basement' → three floors and a basement. Raises ValueError with a friendly message."""
    t = text.strip().lower()
    m = re.match(r"^(\d+)\s*(?:\+|and|with)?\s*(b|basement|cellar)?$", t)
    if not m:
        raise ValueError("Type the number of floors above ground (1, 2 or 3), adding 'b' for a basement, e.g. '2b'.")
    n = int(m.group(1))
    if not 1 <= n <= MAX_FLOORS:
        raise ValueError(f"The map supports 1 to {MAX_FLOORS} floors above ground (plus a basement).")
    return {"floors": n, "basement": bool(m.group(2))}


def ask_floors(prev=None):
    """How many floors the home has, asked once per household and remembered."""
    prev = prev or {}
    shown = (f"{prev['floors']}{'b' if prev.get('basement') else ''}") if prev.get("floors") else ""
    while True:
        a = input(f"  How many floors does the home have above ground (1, 2 or 3)? Add 'b' if there's also a basement "
                  f"(e.g. '2b'){f' [{shown}]' if shown else ' [1]'}: ").strip()
        if not a:
            return {"floors": prev.get("floors") or 1, "basement": bool(prev.get("basement"))}
        try:
            return parse_floors(a)
        except ValueError as ex:
            print(f"    {ex}")


WORD_FLOOR = {"ground": 1, "main": 1, "first": 1, "1st": 1, "down": 1, "downstairs": 1,
              "second": 2, "2nd": 2, "third": 3, "3rd": 3}


def parse_spot(text, house=None):
    """'2 back left' → floor '2', row 2 (back), col 0 (left). Front of the house is the bottom row.
    Checked against the home's floors; raises ValueError with a message saying what to type instead."""
    house = house or {"floors": MAX_FLOORS, "basement": True}
    n = int(house.get("floors") or 1)
    t = text.lower()
    floor = None
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\b", t)
    if m:
        floor = int(m.group(1))
    elif re.search(r"\b(basement|cellar|b|lower)\b", t):
        floor = "B"
    elif re.search(r"\btop\b", t):
        floor = n
    elif re.search(r"\b(up|upstairs)\b", t):
        if n == 2:
            floor = 2
        elif n == 1:
            raise ValueError("This home has one floor. Type just front/back and left/right, e.g. 'back left'.")
        else:
            raise ValueError(f"This home has {n} floors: say which one, e.g. '2 back left' or '3 front'.")
    else:
        floor = next((v for w, v in WORD_FLOOR.items() if re.search(r"\b" + w + r"\b", t)), None)
    if floor is None:
        if n > 1:
            raise ValueError(f"Which floor? Start with 1–{n}{' or B' if house.get('basement') else ''}, e.g. '1 back left'.")
        floor = 1
    if floor == "B" and not house.get("basement"):
        house["basement"] = True  # they've told us there is one
    if floor != "B" and not 1 <= floor <= n:
        if n == 1:
            raise ValueError("This home has one floor above ground: leave the floor out, e.g. 'back left'"
                             + (", or use B for the basement." if house.get("basement") else "."))
        raise ValueError(f"This home has {n} floors above ground: use 1–{n}"
                         f"{' or B for the basement' if house.get('basement') else ''}.")
    row = 0 if re.search(r"\bfront\b", t) else 2 if re.search(r"\b(back|rear)\b", t) else 1
    col = 0 if re.search(r"\bleft\b", t) else 2 if re.search(r"\bright\b", t) else 1
    return {"floor": str(floor), "row": row, "col": col}


def floor_name(f, house=None):
    n = int((house or {}).get("floors") or 0)
    if f == "B":
        return "Basement"
    if f == "1":
        return "Ground floor (1)" if n != 1 else "Ground floor"
    if n == 2 and f == "2":
        return "Upstairs (2)"
    return f"Floor {f}" + (" (top)" if n >= 3 and f == str(n) else "")


def room_from_text(text, known):
    """Find a room in a device's name or label ('Wyze cam in garage' → Garage)."""
    t = (text or "").lower()
    for r in sorted(known, key=len, reverse=True):
        if r and re.search(r"\b" + re.escape(r.lower()) + r"\b", t):
            return r
    for w in ROOM_WORDS:
        if re.search(r"\b" + re.escape(w) + r"\b", t):
            return {"master bedroom": "Main bedroom", "doorbell": "Front door"}.get(w, w.capitalize())
    return None


def room_walk(gw, layout=None, house=None):
    """Walk the home with the laptop; measure the Wi-Fi signal and router round-trip in each room, and note where it is."""
    layout = layout or {}
    house = house if house is not None else {"floors": MAX_FLOORS, "basement": True}
    n = int(house.get("floors") or 1)
    eg = "'back left', 'front'" if n == 1 else "'1 front left', '2 back'" + (", '3 right'" if n >= 3 else "")
    print("\nWi-Fi walk-around: carry the laptop to each room, wait a few seconds, then type the room's name.\n"
          "For the home map, also say roughly where it is: " + ("" if n == 1 else "the floor, then ") +
          f"front/back and left/right as seen from the street (e.g. {eg}{', B for basement' if house.get('basement') else ''}).\n"
          "Press Enter on an empty room name when you're done.")
    rooms = []
    while True:
        name = input("  Room (Enter to finish): ").strip()
        if not name:
            break
        pos = layout.get(name.lower())
        if pos and pos.get("floor") not in [str(i) for i in range(1, n + 1)] + (["B"] if house.get("basement") else []):
            pos = None  # remembered on a floor this home no longer has: ask again
        while not pos:
            spot = input("    Where is it? (" + ("" if n == 1 else "floor + ") + "front/back + left/right; Enter to skip): ").strip()
            if not spot:
                break
            try:
                pos = parse_spot(spot, house)
            except ValueError as ex:
                print(f"    {ex}")
        r = measure_room(name, gw, pos)
        rooms.append(r)
        reading = f"{r['dbm']} dBm" if r["dbm"] is not None else "signal unreadable"
        print(f"    {name}: {reading} ({r['word']})"
              + (f", router round-trip {r['ping_ms']} ms" if r["ping_ms"] is not None else "")
              + (f", {r['loss_pct']}% lost" if r["loss_pct"] else ""))
    return rooms


def measure_room(name, gw, pos=None):
    """Wi-Fi signal (median of a few readings) and the router round-trip, measured where the laptop is now."""
    samples = []
    for _ in range(2 if SYSTEM == "Darwin" else 4):
        v = wifi_signal()
        if v is not None:
            samples.append(v)
        time.sleep(0.6)
    dbm = sorted(samples)[len(samples) // 2] if samples else None
    ps = ping_stats(gw) if gw else {}
    loss = round(100 * (1 - ps["received"] / ps["sent"])) if ps.get("sent") else None
    r = {"room": name[:40], "dbm": dbm, "word": signal_word(dbm)[0], "ping_ms": ps.get("avg_ms"), "loss_pct": loss}
    if pos:
        r.update(floor=pos["floor"], row=pos["row"], col=pos["col"])
    return r


def placement_list(devices, gw, me, names, prev):
    """(device, map key, what to call it, suggested room) for each device, router first, then the riskiest."""
    order = sorted((d for d in devices if d["ip"] != me),
                   key=lambda d: (d["ip"] != gw, -(d.get("risk") or {}).get("score", 0), d["ip"]))
    out = []
    for d in order:
        c = d.get("class") or classify(d)
        label = d.get("user_label") or c.get("name") or make_model(c) or c.get("category_label") or "device"
        guess = prev.get(place_key(d)) or room_from_text(
            " ".join(str(x or "") for x in (d.get("user_label"), c.get("name"), d.get("hostname"))), names)
        out.append((d, place_key(d), "the router" if d["ip"] == gw else label, guess))
    return out


def place_devices(devices, gw, me, room_names, prev=None):
    """Ask which room each device is in (Enter keeps the remembered/guessed room, '-' clears it, 'q' stops)."""
    prev = dict(prev or {})
    names = list(dict.fromkeys(room_names))
    print("\nPlace devices on the home map. Type a room for each (a new name is fine), Enter keeps the [suggestion], "
          "'-' = don't place, 'q' = stop." + (f"\n  Rooms so far: {', '.join(names)}" if names else ""))
    out = {}
    for d, k, who, guess in placement_list(devices, gw, me, names, prev):
        a = input(f"  {d['ip']:<15} {who[:40]}{f' [{guess}]' if guess else ''}: ").strip()
        if a.lower() == "q":
            break
        if a == "-":
            continue
        room = a or guess
        if room:
            room = next((n for n in names if n.lower() == room.lower()), room[:40])
            if room not in names:
                names.append(room)
            out[k] = room
    return out


def _map_rooms(data):
    """Rooms for the map: this visit's walk-around, plus rooms remembered from earlier visits (positions only)."""
    tr = data.get("_tracker") or {}
    rooms = {r["room"].lower(): dict(r) for r in data.get("rooms") or []}
    for k, pos in (tr.get("room_layout") or {}).items():
        if k in rooms:
            for f in ("floor", "row", "col"):
                rooms[k].setdefault(f, pos.get(f))
        else:
            rooms[k] = {"room": pos.get("name") or k.title(), "dbm": None, "word": "not measured", **{f: pos.get(f) for f in ("floor", "row", "col")}}
    return rooms


def device_rooms(data):
    """Which room each device is in: what the household said, else a room named in the device's label."""
    placed = dict(data.get("device_rooms") or {})
    known = [r["room"] for r in _map_rooms(data).values()]
    out = {}
    for d in data["devices"]:
        k = place_key(d)
        room = placed.get(k)
        if room is None:
            c = d.get("class") or {}
            room = room_from_text(" ".join(str(x or "") for x in (d.get("user_label"), c.get("name"))), known)
        if room:
            out[d["ip"]] = room
    if data.get("router_room") and data.get("gateway"):
        out[data["gateway"]] = data["router_room"]
    return out


SIGNAL_FILL = {"strong": "#1f8a4c", "good": "#4c9a2a", "fair": "#c9a400", "weak": "#c0262d"}


def _chip(d, e):
    c, r = d.get("class") or {}, d.get("risk") or {}
    col = TIER_COLOR.get(r.get("tier")) if r else None
    dot = f"<span class='dot' style='background:{col}' title='{e(TIER_WORD[r['tier']])} risk'></span>" if col else ""
    name = d.get("display") or d["ip"]
    short = re.sub(r"\s*\((?:\d{1,3}\.){3}\d{1,3}\)", "", name)
    short = short if len(short) <= 28 else short[:27].rsplit(" ", 1)[0] + "…"
    return f"<span class='dchip' title='{e(name)} ({e(d['ip'])})'>{dot}{c.get('icon', '')} {e(short)}</span>"


def render_home_map(data, e):
    rooms = _map_rooms(data)
    where = device_rooms(data)
    if not rooms and not where:
        return ""  # nothing measured or placed yet: a map of empty floors would only be noise
    for room in set(where.values()):
        if room.lower() not in rooms:
            rooms[room.lower()] = {"room": room, "dbm": None, "word": "not measured"}
    by_room = collections.defaultdict(list)
    devs = {d["ip"]: d for d in data["devices"]}
    for ip, room in where.items():
        if ip in devs and ip != data.get("my_ip"):
            by_room[room.lower()].append(devs[ip])

    def tile(k, r):
        col = SIGNAL_FILL.get(r.get("word"), "#98a2b3")
        here = sorted(by_room.get(k, []), key=lambda d: (d["ip"] != data.get("gateway"), -(d.get("risk") or {}).get("score", 0)))
        router = any(d["ip"] == data.get("gateway") for d in here)
        sig = (f"{r['dbm']} dBm · {r['word']}" if r.get("dbm") is not None else r.get("word") or "not measured")
        chips = "".join(_chip(d, e) for d in here if d["ip"] != data.get("gateway"))
        return (f"<div class='room' style='border-color:{col};background:{col}14'><b>{'📡 ' if router else ''}{e(r['room'])}</b>"
                f" <span class='small' style='color:{col if r.get('dbm') is not None else '#667085'}'>{e(sig)}</span>"
                f"{'<div class=small>router is here</div>' if router else ''}<div>{chips}</div></div>")

    floors = collections.defaultdict(dict)
    loose = []
    for k, r in rooms.items():
        if r.get("floor") is not None and r.get("row") is not None:
            floors[str(r["floor"])].setdefault((int(r["row"]), int(r["col"])), []).append((k, r))
        else:
            loose.append((k, r))
    house = data.get("house") or (data.get("_tracker") or {}).get("house") or {}
    for i in range(1, int(house.get("floors") or 0) + 1):
        floors.setdefault(str(i), {})
    if house.get("basement"):
        floors.setdefault("B", {})
    order = sorted(floors, key=lambda f: (f != "B", int(f) if f.isdigit() else 0), reverse=True)
    fname = lambda f: floor_name(f, house)
    out = ["<h2>Home map</h2><div class='card'><p class='small muted'>Rooms as the household placed them (front of the house at the "
           "bottom), coloured by the Wi-Fi signal measured there, with the devices in each room. A coloured dot on a device is its "
           "risk: <span class='dot' style='background:#c0262d'></span>critical <span class='dot' style='background:#e07b00'></span>high "
           "<span class='dot' style='background:#c9a400'></span>medium <span class='dot' style='background:#3a7bd5'></span>low. "
           "Room colours: <b style='color:#1f8a4c'>strong</b> · <b style='color:#4c9a2a'>good</b> · <b style='color:#c9a400'>fair</b> · "
           "<b style='color:#c0262d'>weak</b> · <b style='color:#98a2b3'>not measured</b>.</p>"]
    for f in order:
        cells = []
        for row in (2, 1, 0):
            for colm in (0, 1, 2):
                rs = floors[f].get((row, colm), [])
                cells.append("<div class='cell'>" + "".join(tile(k, r) for k, r in rs) + "</div>")
        if not floors[f]:
            out.append(f"<div class='floor'><div class='flabel'>{e(fname(f))}</div><div class='fempty'>No rooms placed on this "
                       "floor yet. Add them on the next walk-around.</div></div>")
            continue
        empty = ""
        out.append(f"<div class='floor'><div class='flabel'>{e(fname(f))}{empty}</div><div class='side'>back of the house</div>"
                   f"<div class='fgrid'>{''.join(cells)}</div><div class='side'>front (street side)</div></div>")
    if loose:
        out.append("<div class='floor'><div class='flabel'>" + ("Other rooms (no position given)" if order else "Rooms") +
                   "</div><div class='loose'>" + "".join(tile(k, r) for k, r in loose) + "</div></div>")
    unplaced = [d for d in data["devices"] if d["ip"] not in where and d.get("risk") and d["ip"] != data.get("my_ip")]
    if unplaced:
        out.append("<p class='small muted'>Smart devices not placed in a room yet: "
                   + "".join(_chip(d, e) for d in sorted(unplaced, key=lambda d: -d["risk"]["score"])[:20])
                   + f"{' …' if len(unplaced) > 20 else ''}<br>Place them with <code>--rooms \"{e(data['household'])}\"</code>.</p>")
    out.append("</div>")
    return "".join(out)


def render_net_diagram(data, e):
    """The network now, and after the separation plan: which devices sit together."""
    plan = data.get("_plan")
    if not plan or not plan.get("rows"):
        return ""
    devs = {d["ip"]: d for d in data["devices"]}
    rows = [r for r in plan["rows"] if r["ip"] in devs]
    group = lambda *dests: [devs[r["ip"]] for r in rows if r["dest"] in dests]

    def chips(ds, limit=14):
        ds = sorted(ds, key=lambda d: (-(d.get("risk") or {}).get("score", 0), d.get("display") or ""))
        more = len(ds) - limit
        return "".join(_chip(d, e) for d in ds[:limit]) + (f"<span class='small muted'> +{more} more</span>" if more > 0 else "")

    def box(title, ds, style="", note=""):
        if not ds and not note:
            return ""
        cnt = f" <span class='muted small'>({len(ds)})</span>" if ds else ""
        return (f"<div class='nbox' style='{style}'><div class='ntitle'>{title}{cnt}</div>"
                f"{'<div class=small>' + note + '</div>' if note else ''}{chips(ds)}</div>")

    rt = devs.get(data.get("gateway")) or {}
    rname = e(make_model(rt.get("class") or {}) or "Router")
    raw_ssid = (data.get("wifi") or {}).get("ssid")
    ssid = f"“{e(raw_ssid)}”" if raw_ssid else "your Wi-Fi"
    gt, a = data.get("guest_test") or {}, data.get("answers") or {}
    guest_name = e(gt.get("guest_ssid") or "guest Wi-Fi")
    has_guest = bool(gt) or a.get("guest_network") is True
    iot, main, repl, ident = group("iot"), group("main"), group("replace"), group("identify")
    infra = group("infra")
    risky = sum(1 for d in iot + repl if (d.get("risk") or {}).get("tier") in ("critical", "high"))
    top = (f"<div class='nbox ncenter'>🌍 Internet</div><div class='arrow'>↓</div>"
           f"<div class='nbox ncenter'>📡 {rname}" + (f"<div class='small muted'>+ {len(infra)} mesh / access point(s)</div>" if infra else "") +
           "</div><div class='arrow'>↓</div>")
    if has_guest:
        leak = gt.get("reachable")
        gnote = ("<b style='color:#c0262d'>Not isolated</b>: it can reach the main network." if leak else
                 "<b style='color:#1f8a4c'>Isolated</b> from the main network." if gt and not gt.get("warning") else "Isolation not tested yet.")
        guest_now = box(f"🛂 “{guest_name}”", [], "border-style:dashed", gnote + " Devices on it aren't visible to this scan.")
    else:
        guest_now = box("🛂 No guest / IoT network yet", [], "border-style:dashed;color:#667085", "Everything shares one network.")
    now = (f"<div class='ncol'><div class='nhead'>Now</div>{top}<div class='nrow'>"
           f"<div class='nbox' style='border-color:#c0262d'><div class='ntitle'>📶 {ssid[0].upper() + ssid[1:]}: everything together</div>"
           f"<div class='small'>{len(main)} phone(s)/computer(s) share it with {len(iot) + len(repl) + len(ident)} gadget(s)"
           + (f", <b style='color:#c0262d'>{risky} of them high-risk</b>" if risky else "") + ".</div>"
           + box("Phones, computers, printer, NAS", main) + box("Smart devices", iot) + box("To unplug or replace", repl)
           + box("Not identified", ident) + f"</div>{guest_now}</div></div>")
    after = (f"<div class='ncol'><div class='nhead'>After the plan</div>{top}<div class='nrow'>"
             + box(f"📶 Main: {ssid}" if plan.get("approach") != "swap" else "📶 Main: new name and password", main, "border-color:#1f8a4c",
                   "Phones, computers and the family's files only.")
             + box(f"🛂 Guest / IoT: “{guest_name}”" if plan.get("approach") != "swap" else f"🛂 Guest / IoT: takes over {ssid}", iot,
                   "border-color:#3a7bd5", "Can reach the internet, not your computers.")
             + "</div>" + box("🗑️ Unplugged or replaced", repl, "border-style:dashed") + box("❓ Identified first, then moved", ident, "border-style:dashed")
             + "</div>")
    return ("<h2>Your network, now and after the plan</h2><div class='card'><div class='ndiag'>" + now + after +
            "</div><p class='small muted'>Dots show each device's risk. The plan below says how to move each device.</p></div>")


MAP_CSS = """
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:3px;vertical-align:1px}
.dchip{display:inline-block;font-size:12px;background:#fff;border:1px solid #e3e6ec;border-radius:8px;padding:0 6px;margin:3px 3px 0 0;white-space:nowrap}
.floor{margin:.9rem 0}.flabel{font-weight:600;margin-bottom:.2rem}.side{font-size:11px;color:#98a2b3;text-align:center;text-transform:uppercase;letter-spacing:.05em;margin:.15rem 0}
.fgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;border:2px solid #c9ced8;border-radius:10px;padding:6px;background:#fff}
.cell{min-height:34px;display:flex;flex-direction:column;gap:6px}.room{border:2px solid;border-radius:8px;padding:.35rem .5rem;font-size:13px}
.fempty{border:2px dashed #c9ced8;border-radius:10px;padding:.5rem .8rem;color:#98a2b3;font-size:13px}
.loose{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:6px}
.ndiag{display:grid;grid-template-columns:1fr 1fr;gap:1.2rem}.ncol{min-width:0}.nhead{font-weight:700;margin-bottom:.4rem}
.nbox{border:2px solid #c9ced8;border-radius:10px;padding:.45rem .6rem;background:#fff;margin:.35rem 0}.nbox .nbox{border-width:1px;margin:.4rem 0 0}
.ncenter{text-align:center;font-weight:600;max-width:260px;margin-left:auto;margin-right:auto}.ntitle{font-weight:600;font-size:14px}
.arrow{text-align:center;color:#98a2b3;line-height:1}.nrow{display:flex;flex-direction:column}
@media(max-width:700px){.ndiag{grid-template-columns:1fr}.fgrid{grid-template-columns:1fr}}
"""


def render(data, findings, good, path, parked=()):
    e = html.escape
    s, g = score(findings)
    devs = data["devices"]
    iot = sorted([d for d in devs if d.get("risk")], key=lambda d: -d["risk"]["score"])
    parts = [f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Homenet report: {e(data['household'])}</title>{FAVICON}"
             f"<style>{CSS}{MAP_CSS}{BRAND_CSS}</style></head><body>",
             f"{brand_header('Homenet')}<div class='muted'>{e(data['household'])} · {e(data['date'])} · "
             f"prepared by {e(data['auditor'])}</div>"]
    counts = {t: sum(1 for f in findings if f["severity"] == t) for t, *_ in TIERS}
    tr = data.get("_tracker") or {}
    nextvisit = ""
    if tr.get("items"):
        due, why = suggested_next_visit(tr)
        nvis = len([v for v in tr.get("visits", []) if v.get("score") is not None])
        nextvisit = (f"<br><span class='small'>Visit {max(nvis, 1)} · next check-up suggested by "
                     f"<b>{e(due.strftime('%B %d, %Y'))}</b> ({e(why)}) · <a href='next-checkup.ics'>📅 add to calendar</a> · "
                     f"<a href='fridge-sheet.html'>🖨️ one-page fridge sheet</a> · <a href='fix-guides.html'>📘 fix guides</a></span>")
    parts.append(f"<div class='card score'><div class='grade' style='background:{GRADE_COLOR[g]}'>{g}</div><div>"
                 f"<b>Score {s}/100</b><br>{counts['critical']} urgent · {counts['high']} this week · "
                 f"{counts['medium']} this month · {counts['low']} good hygiene<br>"
                 f"<span class='muted'>{len(devs)} devices on {e(data['network'])} · "
                 f"Wi-Fi “{e(data['wifi'].get('ssid') or 'unknown')}”</span>{nextvisit}</div></div>")

    cams = sum(1 for d in iot if d["class"]["category"] in ("camera", "dvr"))
    mics = sum(1 for d in iot if "microphone" in d["risk"]["sensors"])
    hi = sum(1 for d in iot if d["risk"]["tier"] in ("critical", "high"))
    unk = sum(1 for d in devs if d["class"]["category"] in ("unknown", "generic_iot"))
    ident = sum(1 for d in devs if make_model(d["class"]))
    chips = [("Devices found", len(devs)), ("Make/model identified", ident), ("Smart devices", len(iot)),
             ("High-risk smart devices", hi), ("Cameras", cams), ("Microphones", mics), ("Unidentified", unk)]
    parts.append("<div class='chips'>" + "".join(f"<div class='chip'><b>{v}</b><span class='muted small'>{e(k)}</span></div>"
                                                 for k, v in chips) + "</div>")

    cmp_ = data.get("_comparison")
    if cmp_:
        delta = cmp_["score"] - cmp_["prev_score"]
        arrow = "▲" if delta > 0 else "▼" if delta < 0 else "＝"
        lis = lambda xs: "".join(f"<li>{e(x)}</li>" for x in xs[:15]) + (f"<li class='muted'>…and {len(xs) - 15} more</li>" if len(xs) > 15 else "")
        better = [f"{c['device']}: {TIER_WORD[c['from']]} → {TIER_WORD[c['to']]}" for c in cmp_["changed_devices"] if c["better"]]
        worse = [f"{c['device']}: {TIER_WORD[c['from']]} → {TIER_WORD[c['to']]}" for c in cmp_["changed_devices"] if not c["better"]]
        parts.append(f"<h2>Progress since {e(cmp_['prev_date'] or 'last check')}</h2><div class='card'>"
                     f"<p style='font-size:1.1rem'><b>{cmp_['prev_grade']} ({cmp_['prev_score']}) → {cmp_['grade']} ({cmp_['score']})</b> "
                     f"<span style='color:{'#1f8a4c' if delta >= 0 else '#c0262d'}'>{arrow} {abs(delta)} points</span> · "
                     f"{len(cmp_['fixed'])} fixed · {cmp_['still_open']} still open · {len(cmp_['new'])} new</p><div class='cols'>"
                     f"<div><b>✅ Fixed since last time</b><ul>{lis(cmp_['fixed']) or '<li class=muted>Nothing yet</li>'}</ul>"
                     + (f"<b>Devices now safer</b><ul>{lis(better)}</ul>" if better else "") +
                     f"</div><div><b>🆕 New since last time</b><ul>{lis(cmp_['new']) or '<li class=muted>Nothing new</li>'}</ul>"
                     + (f"<b>Devices now riskier</b><ul>{lis(worse)}</ul>" if worse else "")
                     + (f"<b>New devices on the network</b><ul>{lis(cmp_['new_devices'])}</ul>" if cmp_["new_devices"] else "")
                     + (f"<b>Devices no longer seen</b><ul>{lis(cmp_['gone_devices'])}</ul>" if cmp_["gone_devices"] else "")
                     + "</div></div></div>")

    vis = [v for v in tr.get("visits", []) if v.get("score") is not None]
    if len(vis) >= 2 or tr.get("work_log"):
        rows_ = []
        for v in vis:
            rows_.append((v["date"] + (v.get("scan") or "")[-20:-5], f"<td>Check-up scan</td><td><b>{e(v.get('grade') or '?')}</b> ({v.get('score')})</td>"
                                     f"<td>{len(v.get('fixed', []))} fixed · {len(v.get('new', []))} new</td>"))
        for w in tr.get("work_log", []):
            rows_.append((w["date"] + w.get("time", ""), f"<td>Work session</td><td>–</td><td class='small'>{len(w['items'])} item(s) updated: "
                                     f"{e('; '.join(w['items'][:4]))}{' …' if len(w['items']) > 4 else ''}</td>"))
        rows_.sort(key=lambda r: r[0])
        parts.append("<h2>History</h2><div class='card'>" + score_history_svg(vis) +
                     "<table class='small' style='margin-top:.6rem'><tr><th>Date</th><th>What</th><th>Grade</th><th>Changes</th></tr>" +
                     "".join(f"<tr><td style='white-space:nowrap'>{e(d[:10])}</td>{r}</tr>" for d, r in rows_) + "</table></div>")

    parts.append("<h2>Your to-do list</h2>")
    for key, name, blurb in TIERS:
        items = [f for f in findings if f["severity"] == key]
        if not items:
            continue
        parts.append(f"<div class='tier {key}'><h3>{e(name)} <span class='muted' style='font-weight:normal'>– {e(blurb)}</span></h3>")
        for f in items:
            fix = f["fix"]
            fixhtml = ("<ul>" + "".join(f"<li>{e(x)}</li>" for x in fix) + "</ul>") if isinstance(fix, list) else e(fix)
            meta = ""
            if f.get("status") == "reopened":
                meta = "<span class='pill' style='background:#c0262d'>Reopened</span> "
            elif f.get("first_seen") and len(tr.get("visits", [])) > 1:
                meta = ("<span class='pill' style='background:#3a7bd5'>New this visit</span> " if finding_key(f) in tr["visits"][-1].get("new", [])
                        else f"<span class='small muted'>open since {e(f['first_seen'])}</span> ")
            notes = "".join(f"<div class='small muted'>📝 {e(n)}</div>" for n in f.get("notes") or [])
            gid = guide_for(f, data)
            glink = f"<div class='small'><a href='fix-guides.html#{gid}'>📘 Step-by-step guide: {e(GUIDE_TITLES[gid])}</a></div>" if gid else ""
            parts.append(f"<div class='f'><b><span class='box'></span>{e(f['title'])}</b>{meta}{e(f['detail'])}{notes}"
                         f"<div class='fix'><b>Fix:</b> {fixhtml}{glink}</div></div>")
        parts.append("</div>")

    items = tr.get("items", {})
    done = [f for f in parked if f.get("status") == "done"]
    acc = [it for it in items.values() if it["status"] == "accepted"]
    fixed = sorted([it for it in items.values() if it["status"] == "fixed"], key=lambda i: i.get("fixed_on") or "", reverse=True)
    last_note = lambda it: next((h.get("note") for h in reversed(it.get("history", [])) if h.get("note")), None)
    if done:
        parts.append("<h3>✔️ Done, waiting for the next scan to confirm</h3><div class='card'><ul>" +
                     "".join(f"<li>{e(f['title'])}" + (f" <span class='small muted'>— {e(n)}</span>" if (n := last_note(items.get(finding_key(f), {}))) else "")
                             + "</li>" for f in done) + "</ul></div>")
    if acc:
        parts.append("<h3>🤝 Accepted risks</h3><div class='card'><p class='small muted'>Left as they are on purpose. "
                     "They don't count against the score; worth reconsidering at each visit.</p><ul>" +
                     "".join(f"<li><b>{e(it['title'])}</b> <span class='small muted'>({e(TIER_WORD.get(it['severity'], ''))}; "
                             f"accepted {e(next((h['date'] for h in reversed(it.get('history', [])) if h['event'] == 'accepted'), '?'))})</span>"
                             f"<br><span class='small'>Why: {e(it.get('accepted_reason') or '?')}</span></li>" for it in acc) + "</ul></div>")
    if fixed:
        parts.append(f"<h3>🏆 Fixed so far ({len(fixed)})</h3><div class='card'><details open><summary>Show the list</summary><table>"
                     "<tr><th>Fixed on</th><th>Item</th><th>How we know</th></tr>" +
                     "".join(f"<tr><td class='small'>{e(it.get('fixed_on') or '?')}</td><td>{e(it['title'])}</td>"
                             f"<td class='small muted'>{e(last_note(it) or '')}</td></tr>" for it in fixed) + "</table></details></div>")

    parts.append(render_router_guide(data, e))
    ex, gt = data.get("exposure") or {}, data.get("guest_test")
    v6dns = render_v6_dns_cards(data, e)
    if ex or gt or v6dns:
        parts.append("<h2>Seen from outside, and from the guest network</h2><div class='cols'>")
        idb = ex.get("internetdb") or {}
        if ex:
            if ex.get("cgnat"):
                body = ("Your internet provider shares one public address between many homes (carrier-grade NAT), so "
                        "nothing in this home can be reached directly from the internet.")
            elif idb.get("ports"):
                body = (f"Internet-wide scanners have seen <b>{len(idb['ports'])} open port(s)</b> on {e(ex['public_ip'])}: "
                        + ", ".join(f"{p} ({e(port_info(p)[0])})" for p in idb["ports"]) + ". See the to-do list.")
            elif "ports" in idb:
                body = f"Nothing open was seen on {e(ex['public_ip'] or '?')} by internet-wide scanners. 👍"
            else:
                body = "The internet-side check couldn't run (no connection to the lookup services)."
            wan = (f"<br><span class='small muted'>Router's internet address: {e(ex['wan_ip'])}</span>" if ex.get("wan_ip") else "")
            parts.append(f"<div class='card'><b>🌍 What the internet can see</b><p>{body}{wan}</p><p class='small muted'>Source: "
                         "Shodan InternetDB (a free lookup of what Shodan's scanners recorded; only the home's public IP "
                         "address was sent, and no scan was run against it).</p></div>")
        if gt:
            if gt.get("warning"):
                body = e(gt["warning"])
            elif gt.get("reachable"):
                body = (f"<b style='color:#c0262d'>Not isolated.</b> From guest network “{e(gt.get('guest_ssid') or '?')}” we reached "
                        f"{len(gt['reachable'])} main-network device(s). See the to-do list.")
            else:
                body = (f"<b style='color:#1f8a4c'>Isolated.</b> From guest network “{e(gt.get('guest_ssid') or '?')}” none of the "
                        f"{len([d for d in devs if d['ip'] not in (data['gateway'], data['my_ip'])])} main-network devices could be reached.")
            extra = []
            if gt.get("router_admin_reachable"):
                extra.append("Router settings page reachable from guest Wi-Fi.")
            if gt.get("guest_peers"):
                extra.append(f"{len(gt['guest_peers'])} other device(s) on the guest network can see each other (normal for most "
                             "IoT networks; smart devices often need it).")
            parts.append(f"<div class='card'><b>🚧 Guest/IoT network isolation test</b><p>{body}</p>"
                         + "".join(f"<p class='small'>{e(x)}</p>" for x in extra) + "</div>")
        else:
            parts.append("<div class='card'><b>🚧 Guest/IoT network isolation test</b><p class='muted'>Not run. To test it, connect "
                         "the laptop to the guest Wi-Fi and run <code>homenet --guest-check &lt;this scan's .json&gt;</code>.</p></div>")
        parts.append(v6dns + "</div>")
    parts.append(render_wifi_section(data, e))
    parts.append(render_home_map(data, e))

    if iot:
        parts.append("<h2>Smart devices, riskiest first</h2><p class='muted'>Each smart device scored 0–100 from what it is, "
                     "who made it, and what we found it doing. Makes and models come from what the devices announce about "
                     "themselves; confidence shows how sure the identification is.</p>")
        for d in [d for d in iot if d["risk"]["tier"] != "low"]:
            r, c = d["risk"], d["class"]
            col = TIER_COLOR[r["tier"]]
            link = advisory_link(c)
            fw = d.get("firmware") or {}
            fwtxt = (fw.get("version") or "?") + (f" (update waiting: {fw.get('new_version') or 'yes'})" if fw.get("update_available") else "") \
                if fw else "not reported"
            facts = [("Type", c["category_label"]), ("Make", c["vendor"] or "unknown"), ("Model", c["model"] or "unknown"),
                     ("Address", d["ip"] + (f" · {d['mac']}" if d.get("mac") else "")), ("Can sense", r["sensors"] or "—"),
                     ("Identified with", f"{c['confidence']} confidence"), ("Firmware", fwtxt),
                     ("Actively exploited flaws (CISA)", (f"{sum(1 for m in d.get('kev') or [] if m['strength'] == 'model')} for this model, "
                                                          f"{sum(1 for m in d.get('kev') or [] if m['strength'] == 'maker')} for the maker")
                      if d.get("kev") else ("none listed" if data.get("_kev") else "not checked"))]
            parts.append(
                f"<div class='card dev' style='border-left-color:{col}'><h3>{c['icon']} {e(d['display'])}"
                f"<span class='pill' style='background:{col}'>{TIER_WORD[r['tier']]} risk</span></h3>"
                f"<div><span class='meter'><span style='width:{r['score']}%;background:{col}'></span></span>"
                f"<span class='small muted'>{r['score']}/100</span></div>"
                "<div class='facts'>" +
                "".join(f"<div><span class='muted small'>{e(k)}</span><br>{e(str(v))}</div>" for k, v in facts) +
                "</div><div class='cols'><div><b>Why this rating</b><ul>" +
                "".join(f"<li>{e(x)}</li>" for x in r["reasons"]) +
                ("".join(f"<li>✅ {e(x)}</li>" for x in r["good"])) +
                "</ul></div><div><b>What to do</b><ul>" + "".join(f"<li>{e(x)}</li>" for x in r["actions"]) +
                (f"<li><a href='{e(link)}'>Look up updates &amp; security notices for this model</a></li>" if link else "") +
                "</ul><b>Ask the household</b><ul class='small'><li>Do you recognise it, and is it still used?</li>"
                "<li>Whose app/account controls it, and does that account have two-factor login?</li>"
                "<li>When was it bought? (Most cheap gadgets stop getting updates after 2–3 years.)</li></ul></div></div>" +
                ("<details><summary>Actively exploited flaws listed by CISA</summary><ul class='small'>" +
                 "".join(f"<li><b>{e(m['cve'] or '')}</b> {e(m['name'] or '')} <span class='muted'>(added {e(m['date'] or '?')}"
                         f"{', this model' if m['strength'] == 'model' else ''}{', used in ransomware' if m['ransomware'] else ''})</span></li>"
                         for m in (d.get("kev") or [])[:8]) + "</ul></details>" if d.get("kev") else "") +
                f"<details><summary>How we identified it</summary><div class='small muted'>"
                f"{'<br>'.join(e(x) for x in c['evidence']) or 'No identifying clues.'}</div></details></div>")

    lows = [d for d in iot if d["risk"]["tier"] == "low"]
    if lows:
        parts.append("<h3>Lower-risk smart devices</h3><div class='card'><table><tr><th>Device</th><th>Make &amp; model</th>"
                     "<th>Type</th><th>Can sense</th><th>Score</th><th>Notes</th></tr>")
        for d in lows:
            c, r = d["class"], d["risk"]
            parts.append(f"<tr><td>{c['icon']} {e(d['display'])}<br><span class='muted small'>{e(d['ip'])}</span></td>"
                         f"<td>{e(make_model(c) or 'unknown')}</td><td>{e(c['category_label'])}</td>"
                         f"<td>{e(r['sensors'] or '—')}</td><td>{r['score']}</td>"
                         f"<td class='small'>{'<br>'.join('✅ ' + e(x) for x in r['good']) or '—'}</td></tr>")
        parts.append("</table><p class='small muted'>Keep automatic updates on; move them to a guest/IoT network when "
                     "convenient.</p></div>")

    plan = data.get("_plan")
    if plan and plan["n_iot"]:
        groups = [("iot", "➡️ Move to the guest/IoT network"), ("main", "🏠 Keep on the main network"),
                  ("replace", "🗑️ Remove or replace"), ("identify", "❓ Identify first"), ("infra", "📡 Network equipment (leave as is)")]
        swap = plan["approach"] == "swap"
        ssid = e(plan["ssid"] or "your current Wi-Fi")
        steps = ["Turn on the router's <b>guest network</b> (or <b>IoT network</b>) and make sure <b>'allow guests to access the "
                 "local network'</b> is OFF. " + (e(plan["router_tip"]) if plan["router_tip"] else
                                                  "Look for 'Guest network' or 'IoT network' in the router's app or web page."),
                 "Turn on <b>2.4 GHz</b> for it (many gadgets can't use 5 GHz) and use <b>WPA2/WPA3</b> (some older gadgets can't "
                 "join WPA3-only networks)."]
        if swap:
            steps += [f"<b>Swap trick (fewest re-pairings):</b> give the guest/IoT network your <b>current</b> Wi-Fi name and password "
                      f"(“{ssid}”), and give the main network a <b>new</b> name and password. The {plan['n_iot']} gadgets reconnect "
                      f"by themselves to the name they know, which is now the IoT network. You then re-join only the "
                      f"{plan['n_main']} phones, computers, printer/NAS listed under 'Keep on the main network'.",
                      "Do it when someone has 20 minutes and all phones and laptops handy."]
        else:
            steps += [f"Give the IoT network its own name (e.g. “{ssid}-IoT”) and password. Then move each device listed under "
                      "'Move to the guest/IoT network', using the app shown. Usually: remove the device in its app and add it "
                      "again while your phone is connected to the IoT network."]
        if plan.get("casting"):
            steps.append(f"<b>Casting note ({plan['casting']} device(s)):</b> phones can only cast/AirPlay to TVs and speakers on "
                         "the same network. After the move, casting from the main network stops unless the router passes "
                         "discovery between networks (look for 'mDNS/Bonjour reflection' or 'allow guests to see each other'). "
                         "Choose per device: move it and use its own remote/app, or leave it on the main network.")
        steps += ["Wired devices (plugged into the router with a cable) stay on the main network unless the router "
                  "supports VLANs; for hubs like the Hue Bridge that's usually fine.",
                  "Afterwards, re-run this check on the main network (it should show only the 'keep' devices) and run "
                  "<code>--guest-check</code> from the guest network to confirm it's isolated."]
        parts.append(render_net_diagram(data, e))
        parts.append("<h2>Separating smart devices (IoT network plan)</h2><div class='card'>"
                     f"<p><b>{plan['n_iot']} device(s) should move</b> to a separate guest/IoT network and <b>{plan['n_main']}</b> stay on "
                     "the main one. If a gadget is hacked, it can then only reach other gadgets, not the family's computers and "
                     f"phones. Recommended approach: <b>{'swap the networks' if swap else 'move the gadgets'}</b>"
                     + (f" (router: {e(plan['router'])})" if plan["router"] else "") + ".</p><ol>"
                     + "".join(f"<li>{x}</li>" for x in steps) + "</ol></div>")
        for key, title in groups:
            rows = [r for r in plan["rows"] if r["dest"] == key]
            if not rows:
                continue
            parts.append(f"<h3>{title} ({len(rows)})</h3><div class='card'><table><tr><th>Device</th><th>Make &amp; model</th><th>Why</th>"
                         + ("<th>How to move it</th>" if key == "iot" else "") + "</tr>")
            for r in rows:
                pill = (f"<span class='pill' style='background:{TIER_COLOR[r['tier']]}'>{TIER_WORD[r['tier']]}</span>"
                        if r["tier"] and r["tier"] != "low" else "")
                parts.append(f"<tr><td>{r['icon']} {e(r['display'])}{pill}<br><span class='muted small'>{e(r['ip'])}</span></td>"
                             f"<td>{e(r['make_model'] or '–')}</td><td class='small'>{e(r['why'])}"
                             + (f"<br><b>⚠️</b> {e(r['caveat'])}" if r["caveat"] else "") + "</td>"
                             + (f"<td class='small'>{e(r['how'])}</td>" if key == "iot" else "") + "</tr>")
            parts.append("</table></div>")

    if good:
        parts.append("<h2>What's already good</h2><div class='card good'><ul>" +
                     "".join(f"<li>✅ {e(x)}</li>" for x in good) + "</ul></div>")

    parts.append("<h2>Every device on the network</h2><div class='card'><table><tr><th>Device</th><th>Type</th>"
                 "<th>Make</th><th>Model</th><th>Address</th><th>Open services</th></tr>")
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    for d in sorted(devs, key=lambda d: (d["ip"] != data["gateway"], order.get((d.get("risk") or {}).get("tier"), 4),
                                          ipaddress.ip_address(d["ip"]))):
        c = d["class"]
        tags = "".join(f"<span class='tag'>{e(port_info(p)[0])}{'' if port_info(p)[0].startswith('port ') else ' ' + str(p)}</span>"
                       for p in d["ports"])
        risk = d.get("risk")
        pill = f"<span class='pill' style='background:{TIER_COLOR[risk['tier']]}'>{TIER_WORD[risk['tier']]}</span>" if risk else ""
        mac = e(d.get("mac") or "")
        if mac_is_randomized(d.get("mac")):
            mac += " <span class='tag'>private address</span>"
        conf = "" if c["confidence"] == "high" or not (c["vendor"] or c["model"]) else f" <span class='muted small'>({c['confidence']})</span>"
        parts.append(f"<tr><td>{c['icon']} {e(d['display'])}{pill}</td><td>{e(c['category_label'])}</td>"
                     f"<td>{e(c['vendor'] or '–')}{conf}</td><td>{e(c['model'] or '–')}"
                     + (f"<br><span class='muted small'>fw {e(str(d['firmware'].get('version') or '?'))}"
                        f"{' · update waiting' if d['firmware'].get('update_available') else ''}</span>" if d.get("firmware") else "")
                     + "</td>"
                     f"<td>{e(d['ip'])}<br><span class='muted small'>{mac}</span></td>"
                     f"<td>{tags or '<span class=muted>none of the checked ports</span>'}</td></tr>")
    parts.append("</table></div>")

    w = data["wifi"]
    rt = next((d for d in devs if d["ip"] == data["gateway"]), None)
    rmodel = " ".join(x for x in ((rt or {}).get("class", {}).get("vendor"), (rt or {}).get("class", {}).get("model")) if x)
    parts.append("<h2>Details</h2><div class='card'><table>"
                 f"<tr><th>Wi-Fi name</th><td>{e(w.get('ssid') or '?')}</td></tr>"
                 f"<tr><th>Wi-Fi security</th><td>{e(w.get('security') or '?')}</td></tr>"
                 f"<tr><th>Band / channel</th><td>{e(str(w.get('band') or '?'))} / {e(str(w.get('channel') or '?'))}</td></tr>"
                 f"<tr><th>Signal where scanned</th><td>{e(str(w.get('dbm')) + ' dBm (' + signal_word(w.get('dbm'))[0] + ')' if w.get('dbm') is not None else '?')}</td></tr>"
                 f"<tr><th>Wi-Fi access points heard</th><td>{len(data.get('wifi_survey') or [])}</td></tr>"
                 f"<tr><th>WPS</th><td>{e({True: 'on', False: 'off'}.get((data.get('wps') or {}).get('on'), 'not detectable from this computer'))}</td></tr>"
                 f"<tr><th>Router</th><td>{e(data['gateway'] or '?')} {e(rmodel)}</td></tr>"
                 f"<tr><th>DNS servers</th><td>{e(', '.join(data['dns']) or '?')}</td></tr>"
                 f"<tr><th>Devices answering discovery</th><td>mDNS/Bonjour {data.get('stats', {}).get('mdns', 0)} · "
                 f"UPnP {len(data['upnp'])} · ONVIF/WSD {data.get('stats', {}).get('wsd', 0)}</td></tr>"
                 f"<tr><th>MAC vendor list</th><td>{e(data.get('oui_source') or 'not available')}</td></tr>"
                 "</table></div>")
    parts.append("<h2>About this Homenet check-up</h2><p class='muted'>This was a friendly, permission-based check run from a "
                 "laptop on your Wi-Fi. It listened to what devices announce about themselves, looked at which services "
                 "they offer, and asked a few devices whether they require a password. It did not try any passwords or "
                 "break into anything. It can't see devices on a separate guest network, Zigbee/Z-Wave/Bluetooth gadgets "
                 "behind a hub, what's reachable from the internet side, or malware already on a device. Makes and models "
                 "are best guesses from the devices' own announcements. A clean report is a good sign, not a guarantee. "
                 f"Homenet v{VERSION}, a project of nDessk.</p></body></html>")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("".join(parts))



# ================================================ household folders & progress tracker
DEFAULT_HOME = os.environ.get("HOMENET_HOME") or os.path.join(os.path.expanduser("~"), "homenet-checkups")
STATUS_WORD = {"open": "Open", "reopened": "Reopened", "done": "Done (waiting for a scan to confirm)",
               "fixed": "Fixed", "accepted": "Accepted risk"}
ACTIVE = ("open", "reopened")


def slugify(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "home"


def today():
    return dt.date.today().isoformat()


def load_tracker(folder, household=None):
    path = os.path.join(folder, "tracker.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return {"household": household, "created": today(), "items": {}, "visits": [], "answers": {}, "labels": {},
            "recheck_months": 6}


def save_tracker(folder, tr):
    tr["updated"] = dt.datetime.now().isoformat(timespec="seconds")
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, ".tracker.json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(tr, fh, indent=1, default=str)
    os.replace(tmp, os.path.join(folder, "tracker.json"))  # atomic: never leaves a half-written tracker


def checked_this_time(key, data):
    """Was the check that produces this item actually run in this scan? If not, an absent item proves nothing."""
    if key.startswith("exposure:"):
        return "ports" in ((data.get("exposure") or {}).get("internetdb") or {})
    if key.startswith("guest:"):
        gt = data.get("guest_test")
        return bool(gt) and not gt.get("warning")
    if key.startswith("answer:"):
        return key[7:] in (data.get("answers") or {})
    if key == "router:kev":
        return bool(data.get("_kev"))
    if key.startswith("wifi:"):
        return bool(data.get("rooms")) if key == "wifi:coverage" else bool(data.get("wifi_survey"))
    if key.startswith(("ipv6:", "upnp:ipv6")):
        return data.get("ipv6") is not None
    if key.startswith("dns:"):
        return any(r.get("answered") for r in ((data.get("dns_check") or {}).get("servers") or {}).values())
    return True


def _hist(item, event, note=None, when=None):
    item.setdefault("history", []).append({"date": when or today(), "event": event, **({"note": note} if note else {})})


TIER_NAME = {t[0]: t[1].lower() for t in TIERS}
SEV_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}


def update_tracker(tr, findings, data, scan_file=None, verify="all"):
    """Merge one analysis into the tracker.
    verify='all'  : a new scan: absent items are fixed, items marked done but still present are reopened.
    verify=prefix : only items whose key starts with it are resolved (e.g. 'guest:' after a guest-only test).
    verify=None   : only add new items (re-rendering old data must never resolve anything)."""
    items, now = tr.setdefault("items", {}), today()
    seen_devices = {device_key(d) for d in data["devices"]}
    current = {finding_key(f): f for f in findings}
    new_keys, fixed_keys = [], []
    for k, f in current.items():
        it = items.get(k)
        if it is None:
            it = items[k] = {"key": k, "status": "open", "first_seen": now}
            _hist(it, "found")
            new_keys.append(k)
        was_sev = it.get("severity", f["severity"])
        it.update(title=f["title"], severity=f["severity"], detail=f["detail"], fix=f["fix"], device=f.get("device"),
                  last_seen=now)
        if verify and (verify == "all" or k.startswith(verify)):
            if it["status"] in ("fixed", "done"):
                if it["status"] == "done" and SEV_RANK.get(f["severity"], 0) < SEV_RANK.get(was_sev, 0):
                    # The work helped (e.g. a password got set) but something smaller is left on the same device.
                    _hist(it, "improved", f"partly fixed: was '{TIER_NAME[was_sev]}', now '{TIER_NAME[f['severity']]}'")
                    it["status"] = "open"
                else:
                    _hist(it, "reopened", "still detected after being marked done" if it["status"] == "done" else "came back")
                    it["status"], it["reopened_on"] = "reopened", now
                it.pop("fixed_on", None)
    if verify:
        for k, it in items.items():
            if k in current or it["status"] not in ("open", "reopened", "done", "accepted"):
                continue
            if verify != "all" and not k.startswith(verify):
                continue
            if not checked_this_time(k, data):
                continue
            note = "no longer detected"
            if k.startswith("dev:") and k[4:] not in seen_devices:
                note = "device not seen on this scan (unplugged or removed?)"
            elif k.startswith("answer:"):
                note = "confirmed by the household"
            it["status"], it["fixed_on"] = "fixed", now
            _hist(it, "fixed", note)
            fixed_keys.append(k)
    if scan_file and verify == "all":
        tr.setdefault("visits", []).append({"date": now, "when": data.get("date"), "scan": os.path.basename(scan_file),
                                            "new": new_keys, "fixed": fixed_keys})
    return new_keys, fixed_keys


def split_by_status(findings, tr):
    """To-do list = open/reopened items. Done and accepted items are shown separately and don't count in the score."""
    items = (tr or {}).get("items", {})
    active, parked = [], []
    for f in findings:
        it = items.get(finding_key(f))
        f["status"] = it["status"] if it else "open"
        f["first_seen"] = it.get("first_seen") if it else None
        f["notes"] = [h["note"] for h in (it or {}).get("history", []) if h["event"] in ("note", "improved")][-2:]
        (parked if f["status"] in ("done", "accepted") else active).append(f)
    return active, parked


def suggested_next_visit(tr):
    """Sooner when urgent work is still open."""
    items = tr.get("items", {}).values()
    open_sev = {i["severity"] for i in items if i["status"] in ACTIVE}
    last = (tr.get("visits") or [{}])[-1].get("date") or today()
    d = dt.date.fromisoformat(last)
    if "critical" in open_sev:
        return d + dt.timedelta(days=14), "urgent items still open"
    if "high" in open_sev:
        return d + dt.timedelta(days=30), "'this week' items still open"
    return d + dt.timedelta(days=int(30.5 * tr.get("recheck_months", 6))), "routine re-check"


def score_history_svg(visits):
    """Single-series line chart of the score per visit (one hue, 2px line, 8px markers, end label, hover titles)."""
    pts = [(v.get("date"), v.get("score")) for v in visits if v.get("score") is not None]
    if len(pts) < 2:
        return ""
    W, H, L, R, T, B = 640, 180, 36, 60, 14, 28
    xs = [L + i * (W - L - R) / (len(pts) - 1) for i in range(len(pts))]
    y = lambda s: T + (100 - s) * (H - T - B) / 100
    grid = "".join(f"<line x1='{L}' x2='{W - R}' y1='{y(v):.1f}' y2='{y(v):.1f}' stroke='#e6e8ec' stroke-width='1'/>"
                   f"<text x='{L - 6}' y='{y(v) + 4:.1f}' text-anchor='end' font-size='11' fill='#667085'>{v}</text>"
                   for v in (0, 50, 100))
    path = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y(s):.1f}" for i, (x, (_, s)) in enumerate(zip(xs, pts)))
    dots = "".join(f"<g><circle cx='{x:.1f}' cy='{y(s):.1f}' r='9' fill='transparent'/>"
                   f"<circle cx='{x:.1f}' cy='{y(s):.1f}' r='4' fill='#257de0' stroke='#fff' stroke-width='2'/>"
                   f"<title>{html.escape(str(d))}: score {s}</title></g>" for x, (d, s) in zip(xs, pts))
    xl = "".join(f"<text x='{x:.1f}' y='{H - 8}' text-anchor='middle' font-size='11' fill='#667085'>"
                 f"{html.escape(dt.date.fromisoformat(d).strftime('%b %d') if d else '?')}</text>" for x, (d, _) in zip(xs, pts))
    end = f"<text x='{xs[-1] + 10:.1f}' y='{y(pts[-1][1]) + 4:.1f}' font-size='12' font-weight='600' fill='#1d2330'>{pts[-1][1]}</text>"
    return (f"<svg viewBox='0 0 {W} {H}' width='100%' style='max-width:{W}px' role='img' "
            f"aria-label='Score at each visit, from {pts[0][1]} to {pts[-1][1]}'>{grid}"
            f"<path d='{path}' fill='none' stroke='#257de0' stroke-width='2' stroke-linejoin='round' stroke-linecap='round'/>"
            f"{dots}{xl}{end}</svg>")


def tracker_summary(tr):
    items = list(tr.get("items", {}).values())
    cnt = collections.Counter(i["status"] for i in items)
    sev = collections.Counter(i["severity"] for i in items if i["status"] in ACTIVE)
    return cnt, sev


def write_index(home):
    """One page listing every household: grade, open urgent work, last visit, next visit due."""
    rows = []
    try:
        names = sorted(os.listdir(home))
    except OSError:
        return None
    for name in names:
        folder = os.path.join(home, name)
        if not os.path.exists(os.path.join(folder, "tracker.json")):
            continue
        tr = load_tracker(folder)
        visits = [v for v in tr.get("visits", []) if v.get("score") is not None]
        cnt, sev = tracker_summary(tr)
        due, why = suggested_next_visit(tr)
        last, prev = (visits[-1] if visits else {}), (visits[-2] if len(visits) > 1 else None)
        rows.append({"name": tr.get("household") or name, "folder": name, "last": last.get("date"), "grade": last.get("grade"),
                     "score": last.get("score"), "trend": (last.get("score", 0) - prev["score"]) if prev else None,
                     "crit": sev["critical"], "high": sev["high"], "open": cnt["open"] + cnt["reopened"],
                     "fixed": cnt["fixed"], "accepted": cnt["accepted"], "visits": len(visits), "due": due, "why": why})
    rows.sort(key=lambda r: (r["due"], r["name"]))
    e = html.escape
    body = []
    for r in rows:
        overdue = r["due"] <= dt.date.today()
        soon = not overdue and (r["due"] - dt.date.today()).days <= 30
        trend = "" if r["trend"] is None else (f" <span style='color:#1f8a4c'>▲{r['trend']}</span>" if r["trend"] > 0
                                                else f" <span style='color:#c0262d'>▼{-r['trend']}</span>" if r["trend"] < 0 else " ＝")
        g = r["grade"] or "?"
        body.append(
            f"<tr><td><a href='{e(urllib.parse.quote(r['folder']))}/latest-report.html'><b>{e(r['name'])}</b></a>"
            f"<br><span class='muted small'>{r['visits']} visit(s)</span></td>"
            f"<td><span class='g' style='background:{GRADE_COLOR.get(g, '#98a2b3')}'>{e(g)}</span> {r['score'] if r['score'] is not None else ''}{trend}</td>"
            f"<td>{'<b style=color:#c0262d>' + str(r['crit']) + ' urgent</b><br>' if r['crit'] else ''}"
            f"{str(r['high']) + ' this week<br>' if r['high'] else ''}{r['open']} open in total</td>"
            f"<td>{r['fixed']} fixed<br><span class='muted small'>{r['accepted']} accepted</span></td>"
            f"<td>{e(r['last'] or '–')}</td>"
            f"<td>{'⚠️ <b style=color:#c0262d>overdue</b> ' if overdue else '⏰ <b>due soon</b> ' if soon else ''}{e(r['due'].isoformat())}"
            f" <a class='small' href='{e(urllib.parse.quote(r['folder']))}/next-checkup.ics' title='Add to calendar'>📅</a>"
            f"<br><span class='muted small'>{e(r['why'])}</span></td></tr>")
    page = (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Homenet: all households</title>{FAVICON}<style>{CSS}{BRAND_CSS}"
            ".g{display:inline-block;width:1.7rem;height:1.7rem;line-height:1.7rem;text-align:center;border-radius:50%;color:#fff;font-weight:700}"
            "</style></head><body>"
            f"{brand_header('Homenet households', 'All home network check-ups')}"
            f"<div class='muted'>{len(rows)} household(s) · updated {dt.datetime.now().strftime('%B %d, %Y %H:%M')} · "
            "sorted by next visit due</div><div class='card'><table><tr><th>Household</th><th>Grade</th><th>Still to do</th>"
            "<th>Progress</th><th>Last visit</th><th>Next visit</th></tr>" + "".join(body) +
            "</table></div><p class='small muted'>Private: these folders list each home's devices and weaknesses. "
            "Keep them on your own computer or a private cloud folder; give each family only their report.</p></body></html>")
    path = os.path.join(home, "index.html")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(page)
    return path


def apply_track(tr, it, verb, note=None):
    """d = done, a = accept the risk (note is the reason), r = reopen, n = add a note. Returns True if anything changed."""
    if verb == "d":
        if it["key"].startswith("answer:"):  # nothing to scan for: the household's word is the check
            tr.setdefault("answers", {})[it["key"][7:]] = True
            it["status"], it["fixed_on"] = "fixed", today()
            _hist(it, "fixed", note or "confirmed by the household")
        else:
            it["status"] = "done"
            _hist(it, "marked done", note)
    elif verb == "a":
        if not note:
            raise ValueError("Say why this is being left as is.")
        it["status"], it["accepted_reason"] = "accepted", note
        _hist(it, "accepted", note)
    elif verb == "r":
        it["status"] = "open"
        it.pop("fixed_on", None)
        _hist(it, "reopened", "reopened by hand")
    elif verb == "n":
        if not note:
            return False
        _hist(it, "note", note)
    else:
        raise ValueError(f"unknown action {verb!r}")
    return True


def track_session(folder, rebuild):
    """Interactive: mark items done / accepted / reopened and add notes, then rebuild the latest report."""
    tr = load_tracker(folder)
    if not tr.get("items"):
        sys.exit(f"No tracker in {folder}. Run a scan for this household first.")
    show_all = False
    changed = []
    while True:
        items = sorted(tr["items"].values(), key=lambda i: (i["status"] not in ACTIVE + ("done",), TIER_ORDER.get(i["severity"], 9),
                                                           i.get("first_seen") or ""))
        listing = [i for i in items if show_all or i["status"] in ACTIVE + ("done",)]
        print(f"\n{tr.get('household')}: {sum(1 for i in items if i['status'] in ACTIVE)} open · "
              f"{sum(1 for i in items if i['status'] == 'done')} done (awaiting scan) · "
              f"{sum(1 for i in items if i['status'] == 'fixed')} fixed · {sum(1 for i in items if i['status'] == 'accepted')} accepted\n")
        for n, i in enumerate(listing, 1):
            tier = dict((t[0], t[1]) for t in TIERS).get(i["severity"], "")
            print(f"  {n:>2}. [{tier}] {i['title'][:70]}  ({STATUS_WORD[i['status']].lower()}"
                  f"{', since ' + i['first_seen'] if i['status'] in ACTIVE else ''})")
        print("\n  d 1 3 = mark done · a 2 = accept the risk · r 4 = reopen · n 5 = add a note · "
              f"{'open' if show_all else 'all'} = show {'open items only' if show_all else 'fixed/accepted too'} · q = save and quit")
        try:
            cmd = input("  > ").strip()
        except EOFError:
            cmd = "q"
        if cmd in ("q", "quit", ""):
            break
        if cmd in ("all", "open"):
            show_all = cmd == "all"
            continue
        verb, *nums = cmd.split()
        try:
            picked = [listing[int(x) - 1] for x in nums]
        except (ValueError, IndexError):
            print("  ? use the numbers from the list")
            continue
        if verb not in ("d", "a", "r", "n"):
            print("  ? unknown command")
            continue
        note = None
        if verb == "d":
            note = input("  What was done? (optional) ").strip() or None
        elif verb == "a":
            while not note:
                note = input("  Why is this being accepted (left as is)? ").strip()
        elif verb == "n":
            note = input("  Note: ").strip()
        for it in picked:
            if apply_track(tr, it, verb, note) and verb != "n":
                changed.append(it["title"])
    if changed:
        tr.setdefault("work_log", []).append({"date": today(), "time": dt.datetime.now().strftime("%Y%m%d-%H%M%S"), "items": changed})
    save_tracker(folder, tr)
    print(f"\nSaved {len(changed)} change(s).")
    rebuild()


# ==================================================================== main
def jsonable(x):
    if isinstance(x, set):
        return sorted(x)
    if isinstance(x, dict):
        return {k: jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    return x


# Any IPv6 address written in full or shortened with "::" (global, unique-local, link-local), not a MAC address.
GLOBAL_V6 = re.compile(
    r"(?<![\w:.])(?:"
    r"(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}"                                   # full
    r"|(?:[0-9a-fA-F]{1,4}:){1,6}:(?:[0-9a-fA-F]{1,4}(?::[0-9a-fA-F]{1,4}){0,5})?"  # shortened, e.g. fe80::1, 2001:db8::
    r"|::(?:[0-9a-fA-F]{1,4}(?::[0-9a-fA-F]{1,4}){0,6})"                          # leading ::
    r")(?:/\d{1,3})?(?![\w:])")
SHARE_NOTE = ("This is a copy to share with family. Private details are left out: device hardware (MAC) addresses, the "
              "home's internet address, its IPv6 addresses and neighbours' Wi-Fi names. The fix guides are at the end.")


def share_data(data):
    """A copy of the scan data for a report that's safe to email: no hardware addresses, no public internet or IPv6
    address, no neighbours' Wi-Fi names. Lookalike networks copying this home's name are kept: they're a finding."""
    d = dict(data)
    d["device_rooms"] = device_rooms(data)  # re-keyed by local address, since hardware addresses go
    d["router_room"] = None
    d["devices"] = [dict(x, mac=None) for x in data["devices"]]
    if data.get("exposure"):
        d["exposure"] = dict(data["exposure"], public_ip="(left out of this copy)", wan_ip=None)
    if data.get("ipv6"):
        d["ipv6"] = dict(data["ipv6"], prefix="(left out of this copy)", laptop_global=None,
                         neighbours=[{k: v for k, v in n.items() if k not in ("ip6", "mac", "addresses", "global")}
                                     for n in data["ipv6"].get("neighbours") or []])
    survey = data.get("wifi_survey") or []
    if survey:
        w = data.get("wifi") or {}
        twins, alikes = lookalikes(w.get("ssid"), w.get("security"), survey)
        keep = {w.get("ssid")} | {n.get("ssid") for n in list(twins) + list(alikes)}
        d["wifi_survey"] = [n if n.get("ssid") in keep else dict(n, ssid="", bssid=None) for n in survey]
    d["_plan"] = data.get("_plan")
    return d


def write_share(data, findings, good, path, parked=()):
    """share-report.html: one self-contained file to email or save as a PDF."""
    d = share_data(data)
    render(d, findings, good, path, parked)
    with open(path, encoding="utf-8") as fh:
        page = fh.read()
    bh = brand_header("Homenet")
    page = page.replace(bh, bh + f"<p class='card small' style='background:#f2f7ff'>🔒 {html.escape(SHARE_NOTE)}</p>", 1)
    page = re.sub(r"<a href='(?:next-checkup\.ics|fridge-sheet\.html|fix-guides\.html)'>[^<]*</a>(?: · )?", "", page)
    page = page.replace("href='fix-guides.html#", "href='#")
    # the analysis also mentions some of these in to-do text and notes: take them out of the finished page too
    secrets_ = {v for v in ((data.get("exposure") or {}).get("public_ip"), (data.get("exposure") or {}).get("wan_ip")) if v}
    secrets_ |= {x["mac"] for x in data["devices"] if x.get("mac")}
    secrets_ |= {n["mac"] for n in (data.get("ipv6") or {}).get("neighbours") or [] if n.get("mac")}
    secrets_ |= {n["bssid"] for n in data.get("wifi_survey") or [] if n.get("bssid")}
    # the same hardware addresses written with dashes or without separators
    secrets_ |= {m.replace(":", "-") for m in list(secrets_) if m.count(":") == 5}
    secrets_ |= {m.replace(":", "") for m in list(secrets_) if m.count(":") == 5}
    for v in sorted(secrets_, key=len, reverse=True):
        page = re.sub(re.escape(v), "[left out]", page, flags=re.I)
    page = GLOBAL_V6.sub("[left out]", page)
    page = page.replace("</style>", GUIDE_CSS + "</style>", 1)
    page = page.replace("</body></html>", "<h2 id='guides'>Fix guides</h2>" + guides_html(d, findings, "#") +
                        "<script>if(location.hash==='#print')addEventListener('load',function(){setTimeout(print,300)})</script>"
                        "</body></html>")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(page)
    return path


def write_outputs(data, out_dir, stamp=None, compare_path=None, no_compare=False, source=None,
                  mode="scan", only_latest=False, home=None):
    """mode: 'scan' (new visit), 'guest' (guest test added to a scan), 'rerender', or 'track' (after marking progress)."""
    os.makedirs(out_dir, exist_ok=True)
    tr = load_tracker(out_dir, data["household"])
    if tr.get("device_rooms"):  # rooms placed on earlier visits (this visit's answers win)
        data["device_rooms"] = {**tr["device_rooms"], **(data.get("device_rooms") or {})}
    if mode != "scan" and tr.get("answers"):  # answers confirmed later (e.g. '2FA is on now') override the scan's
        data["answers"] = {**(data.get("answers") or {}), **tr["answers"]}
    findings, good = analyze(data)
    slug = slugify(data["household"])
    stamp = stamp or dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    html_path = os.path.join(out_dir, f"network-report-{slug}-{stamp}.html")
    json_path = os.path.join(out_dir, f"network-data-{slug}-{stamp}.json")

    # which earlier scan to compare with: the previous visit in the tracker, else the newest file in the folder
    visits = list(tr.get("visits", []))  # copy: update_tracker appends this visit to the tracker's list
    prev_file = None
    if visits:
        if mode == "scan":
            prev_file = visits[-1].get("scan")
        else:
            older = [v for v in visits if v.get("scan") != os.path.basename(source or "")]
            if older and visits[-1].get("scan") == os.path.basename(source or ""):
                prev_file = older[-1].get("scan")
        prev_file = prev_file and os.path.join(out_dir, prev_file)

    verify = {"scan": "all", "guest": "guest:", "rooms": "wifi:coverage"}.get(mode)
    new_keys, fixed_keys = update_tracker(tr, findings, data, json_path if mode == "scan" else None, verify)
    if mode == "scan":
        tr.setdefault("answers", {}).update({k: v for k, v in (data.get("answers") or {}).items()})
        if data.get("router_brand"):
            tr["router_brand"] = data["router_brand"]
        if data.get("recheck_months"):
            tr["recheck_months"] = int(data["recheck_months"])
    if mode in ("scan", "rooms"):
        if data.get("house"):
            tr["house"] = data["house"]
        for r in data.get("rooms") or []:
            if r.get("floor") is not None:
                tr.setdefault("room_layout", {})[r["room"].lower()] = {"name": r["room"], "floor": r["floor"], "row": r["row"], "col": r["col"]}
        if data.get("device_rooms"):
            tr.setdefault("device_rooms", {}).update(data["device_rooms"])
        for d in data["devices"]:
            if d.get("user_label") and d.get("mac") and not mac_is_randomized(d["mac"]):
                tr.setdefault("labels", {})[d["mac"]] = d["user_label"]
    active, parked = split_by_status(findings, tr)
    sc, gr = score(active)
    if mode in ("scan", "guest") and tr.get("visits"):
        tr["visits"][-1].update(score=sc, grade=gr, report=os.path.basename(html_path))
    tr["current"] = {"score": sc, "grade": gr, "as_of": today()}
    tr["household"] = data["household"]

    if not no_compare:
        prev_path = compare_path or prev_file or (find_previous(out_dir, data["household"], exclude=source) if not visits else None)
        if prev_path and os.path.exists(prev_path):
            try:
                with open(prev_path, encoding="utf-8") as fh:
                    prev = json.load(fh)["data"]
                if os.path.abspath(prev_path) != os.path.abspath(source or ""):  # never compare a scan with itself
                    parked_keys = {k for k, it in tr.get("items", {}).items() if it["status"] in ("done", "accepted")}
                    data["_comparison"] = cmp_ = compare_scans(prev, data, active, exclude=parked_keys)
                    rec = next((v for v in visits if v.get("scan") == os.path.basename(prev_path) and v.get("score") is not None), None)
                    if rec:  # show the grade the family was actually given that day
                        cmp_["prev_score"], cmp_["prev_grade"] = rec["score"], rec["grade"]
                    log(f"Compared with the earlier check from {prev.get('date')} ({os.path.basename(prev_path)}).")
            except (OSError, ValueError, KeyError) as e:
                log(f"Couldn't compare with {prev_path}: {e}")

    data["_tracker"] = tr
    latest = os.path.join(out_dir, "latest-report.html")
    render(data, active, good, latest, parked)
    if not only_latest:
        import shutil
        shutil.copyfile(latest, html_path)
        raw = {k: v for k, v in data.items() if not k.startswith("_")}
        raw["devices"] = [{k: v for k, v in d.items() if k not in ("class", "risk", "display", "kev")} for d in data["devices"]]
        with open(json_path, "w", encoding="utf-8") as fh:
            json.dump({"version": VERSION, "data": jsonable(raw), "findings": findings, "strengths": good,
                       "comparison": data.get("_comparison"), "iot_plan": data.get("_plan"),
                       "classified": [{"ip": d["ip"], **d["class"], "risk": d["risk"], "kev": d.get("kev")} for d in data["devices"]]},
                      fh, indent=2, default=str)
    fridge = render_fridge(data, active, os.path.join(out_dir, "fridge-sheet.html"), tr)
    guides = render_guides(data, active, os.path.join(out_dir, "fix-guides.html"))
    share = write_share(data, active, good, os.path.join(out_dir, "share-report.html"), parked)
    due, why = suggested_next_visit(tr)
    ics = write_ics(out_dir, data["household"], due, why, len(active))
    save_tracker(out_dir, tr)
    idx = None
    if home and os.path.abspath(os.path.dirname(os.path.abspath(out_dir))) == os.path.abspath(home):
        idx = write_index(home)
    print(f"\nDone. Grade {gr} ({sc}/100), {len(active)} to-do items"
          + (f" · {len(fixed_keys)} fixed since last time" if mode == "scan" and visits else "")
          + (f" · {len(new_keys)} new" if mode == "scan" and visits else "") + ".")
    print(f"  Report: {os.path.abspath(latest)}" + ("" if only_latest else f"\n  Snapshot: {os.path.abspath(html_path)}"))
    if not only_latest:
        print(f"  Raw data (keep private): {os.path.abspath(json_path)}")
    print(f"  Fridge sheet (print this): {os.path.abspath(fridge)}")
    print(f"  Fix guides (step by step, with pictures): {os.path.abspath(guides)}")
    print(f"  To send to family (private details left out; open it and Print → Save as PDF for a PDF): {os.path.abspath(share)}")
    print(f"  Next check-up {due:%B %d, %Y}; calendar reminder: {os.path.abspath(ics)}")
    print(f"  Progress tracker: {os.path.abspath(os.path.join(out_dir, 'tracker.json'))}")
    if idx:
        print(f"  All households: {os.path.abspath(idx)}")
    return latest, json_path


def run_guest_test(data):
    """Interactive: switch the laptop to the guest Wi-Fi, test isolation, switch back."""
    before = local_ip()
    input("\nConnect this laptop to the GUEST / IoT Wi-Fi network now, then press Enter ... ")
    for _ in range(15):  # give the new connection a moment to come up
        try:
            if local_ip() != before:
                break
        except OSError:
            pass
        time.sleep(2)
    log("Testing whether the guest network can reach main-network devices ...")
    try:
        res = guest_isolation_test(data)
    except OSError as e:
        log(f"Guest test failed: {e}")
        return None
    log("  isolated" if res.get("isolated") else f"  {len(res.get('reachable', []))} main-network device(s) reachable"
        + (f" ({res['warning']})" if res.get("warning") else ""))
    print("You can reconnect the laptop to the main Wi-Fi now.")
    return res


def finish_scan(data, out_dir, home, compare_path=None, no_compare=False):
    """Analyse a finished scan (plus the household's answers) and write the report, fridge sheet and tracker."""
    if data.get("wps"):  # the scan saw WPS itself: that beats the household's memory
        data.setdefault("answers", {})["wps_off"] = not data["wps"]["on"]
    return write_outputs(data, out_dir, compare_path=compare_path, no_compare=no_compare, mode="scan", home=home)


def apply_layout_edits(data, tr, layout=None, renames=None):
    """Apply room renames and moved squares from the window's home layout grid.

    renames: [{"from": old, "to": new}], applied in order. layout: the grid as edited,
    [{"name", "floor", "row", "col"}], one entry per room shown on it (already validated).
    Renames carry through to the remembered layout, this visit's measured rooms and the rooms devices were
    placed in (this visit's and earlier visits'), so nothing is left pointing at the old name."""
    layout_mem = tr.setdefault("room_layout", {})
    for rn in renames or []:
        old, new = rn["from"], rn["to"]
        ok, nk = old.lower(), new.lower()
        if ok == nk and old == new:
            continue
        if ok != nk:
            taken = set(layout_mem) | {str(r.get("room") or "").lower() for r in data.get("rooms") or []}
            if nk in taken:
                raise ValueError(f"There is already a room called {new}.")
        if ok in layout_mem:
            pos = layout_mem.pop(ok)
            pos["name"] = new
            layout_mem[nk] = pos
        for r in data.get("rooms") or []:
            if str(r.get("room") or "").lower() == ok:
                r["room"] = new
        for store in (data.get("device_rooms"), tr.get("device_rooms")):
            for k, v in list((store or {}).items()):
                if str(v or "").strip().lower() == ok:
                    store[k] = new
    for e in layout or []:
        k = e["name"].lower()
        pos = {"floor": e["floor"], "row": e["row"], "col": e["col"]}
        prev = layout_mem.get(k) or {}
        layout_mem[k] = dict(pos, name=prev.get("name") or e["name"])
        for r in data.get("rooms") or []:
            if str(r.get("room") or "").lower() == k:
                r.update(pos)


def update_rooms(folder, rooms, placed, house, home, compare_path=None, no_compare=False, layout=None, renames=None):
    """Add a Wi-Fi walk-around and/or device rooms to the household's latest check-up and rebuild its report.
    layout/renames: edits made on the home layout grid (see apply_layout_edits)."""
    tr0 = load_tracker(folder)
    if not tr0.get("visits"):
        raise ValueError("No check-ups yet for this household. Run a check-up first.")
    src = os.path.join(folder, tr0["visits"][-1]["scan"])
    with open(src, encoding="utf-8") as fh:
        full = json.load(fh)
    d = full["data"]
    if house:
        d["house"] = house
    names = {r["room"].lower() for r in rooms or []}
    d["rooms"] = [r for r in d.get("rooms") or [] if r["room"].lower() not in names] + list(rooms or [])
    if placed:
        d["device_rooms"] = {**(d.get("device_rooms") or {}), **placed}
    if layout is not None or renames:
        # after the rooms and placements sent by the window, so a rename also reaches those
        apply_layout_edits(d, tr0, layout, renames)
        save_tracker(folder, tr0)
    with open(src, "w", encoding="utf-8") as fh:
        json.dump(full, fh, indent=2, default=str)
    d["_kev"] = load_kev(offline=True)
    return write_outputs(d, folder, source=src, no_compare=no_compare, compare_path=compare_path, mode="rooms",
                         only_latest=True, home=home)


def update_device(folder, ip, label=None, room=None, home=None):
    """Name a device and/or put it in a room in the household's latest check-up, then rebuild the report."""
    tr0 = load_tracker(folder)
    if not tr0.get("visits"):
        raise ValueError("No check-ups yet for this household.")
    src = os.path.join(folder, tr0["visits"][-1]["scan"])
    with open(src, encoding="utf-8") as fh:
        full = json.load(fh)
    dev = next((d for d in full["data"]["devices"] if d["ip"] == ip), None)
    if not dev:
        raise ValueError("That device isn't in the latest check-up.")
    if label:
        dev["user_label"] = label.strip()[:60]
        with open(src, "w", encoding="utf-8") as fh:
            json.dump(full, fh, indent=2, default=str)
    room = (room or "").strip()[:40]
    return update_rooms(folder, [], {place_key(dev): room} if room else None, None, home)


def collect_scan(opts, tr):
    """The scan itself (no questions asked). opts has household, auditor, network, offline, no_exposure_check,
    no_dns_check, oui_file and router_brand; tr is the household's tracker. Returns the scan data."""
    me = local_ip()
    gw, prefix = gateway_and_prefix(me)
    try:
        net = ipaddress.ip_network(opts.network or f"{me}/{max(prefix, 22)}", strict=False)
    except ValueError:
        raise ValueError(f"The network range {opts.network!r} isn't valid; use a form like 192.168.1.0/24.") from None
    if net.version != 4:
        raise ValueError("The network range must be an IPv4 network, e.g. 192.168.1.0/24.")
    if not net.is_private:
        raise ValueError(f"{net} is not a private home network range; refusing to scan.")
    log(f"This computer: {me}   Router: {gw}   Network: {net}")

    log("Reading Wi-Fi and DNS settings, and listening for nearby Wi-Fi networks ...")
    wifi, dns = wifi_info(), dns_servers()
    survey = wifi_survey(wifi.get("raw") if SYSTEM == "Darwin" else None)
    here = next((n for n in survey if n.get("connected") and n.get("dbm") is not None), None)
    wifi["dbm"] = here["dbm"] if here else wifi_signal()
    oui_db, oui_src = load_oui(opts.oui_file, opts.offline)
    kev = load_kev(offline=opts.offline)

    log("Listening for devices announcing themselves (Bonjour, UPnP, ONVIF) ...")
    with cf.ThreadPoolExecutor(3) as ex:
        f_m, f_u, f_w = ex.submit(mdns_discover, me), ex.submit(upnp_discover, me), ex.submit(wsd_discover, me)
        mdns, upnp, wsd = f_m.result(), f_u.result(), f_w.result()
    inside = lambda ip: ipaddress.ip_address(ip) in net
    mdns = {ip: v for ip, v in mdns.items() if inside(ip)}
    upnp = {ip: v for ip, v in upnp.items() if inside(ip)}
    wsd = {ip: v for ip, v in wsd.items() if inside(ip)}
    log(f"  {len(mdns)} via Bonjour, {len(upnp)} via UPnP, {len(wsd)} via ONVIF/WSD")
    wps = wps_state(wifi.get("ssid"), (upnp.get(gw) or {}).get("types"))

    alive, arp = discover(net, me)
    alive = sorted(set(alive) | set(mdns) | set(upnp) | set(wsd), key=ipaddress.ip_address)
    arp.update(arp_table())
    log(f"Found {len(alive)} devices. Identifying each one and checking its services and firmware ...")

    def probe(ip):
        ports = scan_ports(ip)
        dev = {"ip": ip, "mac": arp.get(ip), "hostname": reverse_name(ip), "ports": ports}
        dev["oui_vendor"] = oui_vendor(oui_db, dev["mac"])
        dev["web"] = {p: http_peek(ip, p, tls) for p, tls in
                      ((80, False), (8080, False), (8000, False), (443, True), (8443, True)) if p in ports}
        if 80 in ports:
            dev["shelly"] = shelly_info(ip)
        if 8060 in ports:
            dev["roku"] = roku_info(ip)
        dev["rtsp"] = {p: rtsp_check(ip, p) for p in (554, 8554) if p in ports}
        if 1883 in ports:
            dev["mqtt"] = mqtt_check(ip)
        if ports and {139, 445} & set(ports) or not dev["hostname"]:
            dev["netbios"] = netbios_name(ip)
        if ip in mdns:
            dev["mdns"] = mdns[ip]
        if ip in upnp:
            dev["upnp"] = dict(upnp[ip])
            dev["upnp"]["description"] = upnp_describe(ip, upnp[ip]["locations"])
        if ip in wsd:
            dev["wsd"] = wsd[ip]
        if 631 in ports:
            dev["ipp"] = ipp_attributes(ip)
        if 8008 in ports:
            dev["cast_fw"] = cast_firmware(ip)
        dev["firmware"] = collect_firmware(dev)
        return jsonable(dev)

    with cf.ThreadPoolExecutor(16) as ex:
        devices = list(ex.map(probe, alive))

    mappings = None
    if gw in upnp:
        for loc in sorted(upnp[gw]["locations"]):
            mappings = upnp_port_mappings(loc)
            if mappings is not None:
                break

    log("Checking IPv6 (public addresses, devices using it, the router's IPv6 firewall) ...")
    v6 = ipv6_check((upnp.get(gw) or {}).get("locations"), devices)
    dnsc = None
    if not opts.no_dns_check:
        log("Checking that DNS tells the truth" + (" (local check only: --offline) ..." if opts.offline else
            " (popular site names are also looked up via Cloudflare/Google encrypted DNS) ..."))
        dnsc = dns_check(dns, gw, online=not opts.offline)

    exposure = None
    if not (opts.offline or opts.no_exposure_check):
        log("Checking what the internet can see (sends only this home's public IP to ipify.org and Shodan InternetDB) ...")
        exposure = exposure_check(upnp.get(gw, {}).get("locations"))

    data = {
        "household": opts.household, "auditor": opts.auditor,
        "date": dt.datetime.now().strftime("%B %d, %Y %H:%M"),
        "my_ip": me, "gateway": gw, "network": str(net), "wifi": {k: v for k, v in wifi.items() if k != "raw"},
        "dns": dns, "devices": devices, "answers": {},
        "upnp": jsonable({ip: {"server": v["server"], "types": v["types"]} for ip, v in upnp.items()}),
        "upnp_mappings": mappings, "oui_source": oui_src, "exposure": exposure,
        "kev_catalog": (kev or {}).get("catalogVersion"),
        "stats": {"mdns": len(mdns), "wsd": len(wsd)}, "_kev": kev,
        "wifi_survey": survey, "wps": wps, "ipv6": v6, "dns_check": dnsc, "rooms": [],
        "router_brand": opts.router_brand or tr.get("router_brand"),
    }
    for d in devices:  # names the household gave devices on earlier visits
        if d.get("mac") in tr.get("labels", {}):
            d["user_label"] = tr["labels"][d["mac"]]
    data["_wps_found"] = bool(wps)
    return data


def main():
    ap = argparse.ArgumentParser(prog="homenet", description="Homenet: friendly home network check-up (a project of nDessk).")
    ap.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    ap.add_argument("--household", help="Whose home this is, e.g. 'Aunt Jo'")
    ap.add_argument("--auditor", default=os.environ.get("USER") or os.environ.get("USERNAME") or "a friend")
    ap.add_argument("--no-interview", action="store_true", help="Skip the questions, device naming and guest test prompt")
    ap.add_argument("--network", help="Override subnet to scan, e.g. 192.168.1.0/24")
    ap.add_argument("--home-dir", default=DEFAULT_HOME,
                    help=f"Where household folders live (default {DEFAULT_HOME}; or set HOMENET_HOME)")
    ap.add_argument("--out", help="Folder for this household's files (default: <home-dir>/<household>)")
    ap.add_argument("--track", metavar="HOUSEHOLD", help="Mark items done/accepted and add notes, then rebuild the report")
    ap.add_argument("--list", action="store_true", help="List all households and what's due")
    ap.add_argument("--index", action="store_true", help="Rebuild the all-households index page")
    ap.add_argument("--yes", action="store_true", help="Skip the permission prompt (owner already agreed)")
    ap.add_argument("--oui-file", help="Use this IEEE oui.csv / Wireshark manuf file for MAC vendors")
    ap.add_argument("--offline", action="store_true",
                    help="No internet lookups at all (vendor list, CISA list, public IP / Shodan); uses cached lists")
    ap.add_argument("--no-exposure-check", action="store_true",
                    help="Don't send the home's public IP to ipify/Shodan InternetDB")
    ap.add_argument("--compare", metavar="JSON", help="Compare with this earlier network-data-*.json "
                                                      "(default: the latest one for the same household in --out)")
    ap.add_argument("--no-compare", action="store_true", help="Don't compare with an earlier check")
    ap.add_argument("--guest-check", metavar="JSON", help="Run only the guest/IoT isolation test against a saved scan "
                                                          "(connect to the guest Wi-Fi first)")
    ap.add_argument("--rerender", metavar="JSON", help="Rebuild a report from a saved network-data-*.json (no scan)")
    ap.add_argument("--rooms", metavar="HOUSEHOLD", help="Walk the home measuring Wi-Fi per room and/or place devices on the "
                                                         "home map, then update the latest report")
    ap.add_argument("--floors", metavar="N", help="Floors above ground for the home map (1-3), with 'b' for a basement, e.g. 2b")
    ap.add_argument("--no-rooms", action="store_true", help="Don't offer the Wi-Fi walk-around or the home map during a scan")
    ap.add_argument("--no-dns-check", action="store_true", help="Skip the DNS hijack check")
    ap.add_argument("--router-brand", help="Router brand for the step-by-step settings guide (e.g. Netgear), if not detected")
    ap.add_argument("--recheck-months", type=int, help="Routine re-check interval for this household (default 6)")
    ap.add_argument("--open", action="store_true", help="Open the report in the web browser when done")
    ap.add_argument("--gui", action="store_true", help="Use the point-and-click window in the web browser "
                                                       "(the default when run with no options)")
    ap.add_argument("--text", action="store_true", help="With no other options: ask the questions in this terminal "
                                                        "instead of opening the browser window")
    for st in (sys.stdout, sys.stderr):  # Windows consoles can't print every character; never crash over it
        try:
            st.reconfigure(errors="replace")
        except Exception:
            pass
    easy = sys.argv[1:] in ([], ["--text"])
    args = ap.parse_args()
    home = os.path.abspath(os.path.expanduser(args.home_dir))
    if args.gui or (easy and not args.text):
        try:
            import homenet_gui
        except ImportError:
            if args.gui:
                sys.exit("The window version (homenet_gui.py) isn't next to this file. Run without --gui to use the terminal.")
            print("(The window version isn't installed here, so the questions are asked in this terminal.)")
        else:
            homenet_gui.serve(home, {"auditor": "" if easy else args.auditor, "network": args.network,
                                     "offline": args.offline, "oui_file": args.oui_file})
            return
    if easy:
        print("\nHomenet: home network check-up\n==============================\nThis checks the Wi-Fi network this computer is connected to: "
              "which devices are on it, which ones look risky, and what to fix. It doesn't change anything or try any passwords.\n"
              "It takes a few minutes. Keep this window open.\n")
        args.household = input("What should we call this home? (e.g. The Smiths) [My home]: ").strip() or "My home"
        me_ = os.environ.get("USER") or os.environ.get("USERNAME") or ""
        args.auditor = input(f"Your name, shown on the report [{me_ or 'skip'}]: ").strip() or me_ or "you"
        args.open = True

    def saved(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)["data"]

    house_arg = None
    if args.floors:
        try:
            house_arg = parse_floors(args.floors)
        except ValueError as ex:
            ap.error(f"--floors: {ex}")
    if args.index or args.list:
        idx = write_index(home)
        if args.list:
            for name in sorted(os.listdir(home)) if os.path.isdir(home) else []:
                f = os.path.join(home, name)
                if os.path.exists(os.path.join(f, "tracker.json")):
                    tr = load_tracker(f)
                    cnt, sev = tracker_summary(tr)
                    due, why = suggested_next_visit(tr)
                    cur = tr.get("current") or {}
                    print(f"  {tr.get('household') or name:<28} {cur.get('grade') or '?'} {str(cur.get('score') or ''):>3}  "
                          f"{sev['critical']} urgent, {cnt['open'] + cnt['reopened']} open, {cnt['fixed']} fixed  "
                          f"next: {due}{' (OVERDUE)' if due <= dt.date.today() else ' (due soon)' if (due - dt.date.today()).days <= 30 else ''}")
        print(f"Index: {idx}" if idx else f"No households yet in {home}")
        return
    if args.track:
        folder = args.out or os.path.join(home, slugify(args.track))
        tr0 = load_tracker(folder)
        if not tr0.get("visits"):
            sys.exit(f"No check-ups found for '{args.track}' in {folder}.")

        def rebuild():
            src = os.path.join(folder, tr0["visits"][-1]["scan"])
            d = saved(src)
            d["_kev"] = load_kev(offline=True)
            write_outputs(d, folder, compare_path=args.compare, no_compare=args.no_compare, source=src,
                          mode="track", only_latest=True, home=home)
        track_session(folder, rebuild)
        return

    if args.rooms:
        folder = args.out or os.path.join(home, slugify(args.rooms))
        tr0 = load_tracker(folder)
        if not tr0.get("visits"):
            sys.exit(f"No check-ups found for '{args.rooms}' in {folder}. Run a check-up first.")
        src = os.path.join(folder, tr0["visits"][-1]["scan"])
        with open(src, encoding="utf-8") as fh:
            full = json.load(fh)
        d = full["data"]
        try:
            gw_now = gateway_and_prefix(local_ip())[0]
        except OSError:
            gw_now = None
        rooms = []
        if input("Walk around measuring Wi-Fi in each room? (y/n) ").strip().lower()[:1] == "y":
            d["house"] = house_arg or ask_floors(tr0.get("house"))
            rooms = room_walk(gw_now or d.get("gateway"), tr0.get("room_layout"), d["house"])
        placed = None
        if input("Place devices on the home map (which room each one is in)? (y/n) ").strip().lower()[:1] == "y":
            known = [r["room"] for r in rooms + (d.get("rooms") or [])] + [v["name"] for v in (tr0.get("room_layout") or {}).values()]
            placed = place_devices(d["devices"], d.get("gateway"), d.get("my_ip"), known + list((tr0.get("device_rooms") or {}).values()),
                                   tr0.get("device_rooms"))
        if rooms or placed:
            update_rooms(folder, rooms, placed, d.get("house"), home, compare_path=args.compare, no_compare=args.no_compare)
        return

    if args.rerender or args.guest_check:
        src = args.rerender or args.guest_check
        data = saved(src)
        data["_kev"] = load_kev(offline=args.offline)
        suffix, mode = "-v2", "rerender"
        if args.guest_check:
            log(f"Guest isolation test against the scan of {data['household']} ({data.get('date')}).")
            data["guest_test"] = guest_isolation_test(data)
            suffix, mode = "-guest", "guest"
        stamp = re.search(r"(\d{8}-\d{4,6})", os.path.basename(src))
        write_outputs(data, args.out or os.path.dirname(os.path.abspath(src)),
                      (stamp.group(1) + suffix) if stamp else None, args.compare, args.no_compare, source=src,
                      mode=mode, home=home)
        return
    if not args.household:
        ap.error("--household is required (unless using --track, --list, --index, --rerender or --guest-check)")

    out_dir = args.out or os.path.join(home, slugify(args.household))
    tr = load_tracker(out_dir, args.household)
    print(f"\nHomenet v{VERSION} check-up for: {args.household}"
          + (f" (visit {len(tr.get('visits', [])) + 1}; files in {out_dir})" if tr.get("visits") else f" (files in {out_dir})"))
    if not args.yes:
        ok = input("Is this your own network, or has its owner said you can check it? (yes/no) " if easy else
                   "Has the network owner given you permission to scan this network? (yes/no) ").strip().lower()
        if ok not in ("y", "yes"):
            sys.exit("Stopping: only scan networks you have permission to scan.")

    try:
        data = collect_scan(args, tr)
    except ValueError as ex:
        sys.exit(str(ex))
    if args.recheck_months:
        data["recheck_months"] = args.recheck_months
    devices, gw, me, wps = data["devices"], data["gateway"], data["my_ip"], data["wps"]
    if not args.no_interview:
        label_devices([d for d in devices if not d.get("user_label")], gw, me)
        if not router_brand(data)[0]:
            hint = f" [{data['router_brand']}]" if data.get("router_brand") else ""
            b = input(f"\nWhat brand is the router (e.g. Netgear, TP-Link, ASUS, eero, Xfinity)? Enter to skip{hint}: ").strip()
            data["router_brand"] = b or data.get("router_brand")
        if input("\nDoes the home have a guest or IoT Wi-Fi network you can test now? (y/n) ").strip().lower()[:1] == "y":
            data["guest_test"] = run_guest_test(data)
        if not args.no_rooms and input("\nWalk around the home measuring Wi-Fi in each room? Takes a few minutes. (y/n) "
                                       ).strip().lower()[:1] == "y":
            data["house"] = house_arg or ask_floors(tr.get("house"))
            data["rooms"] = room_walk(gw, tr.get("room_layout"), data["house"])
        if not args.no_rooms and input("\nPlace devices on the home map (which room each one is in)? (y/n) ").strip().lower()[:1] == "y":
            names = [r["room"] for r in data["rooms"]] + [v["name"] for v in (tr.get("room_layout") or {}).values()]
            data["device_rooms"] = place_devices(devices, gw, me, names + list((tr.get("device_rooms") or {}).values()),
                                                 tr.get("device_rooms"))
        data["answers"] = interview(tr.get("answers"), skip=("wps_off",) if wps else ())
    elif tr.get("answers"):
        data["answers"] = dict(tr["answers"])  # no interview this time: carry last visit's answers forward
    latest, _ = finish_scan(data, out_dir, home, compare_path=args.compare, no_compare=args.no_compare)
    if args.open:
        import webbrowser
        for page in (latest, os.path.join(out_dir, "fridge-sheet.html")):
            webbrowser.open(pathlib.Path(page).resolve().as_uri())
    if easy:
        print("\nThe report has opened in your web browser. Print the 'fridge sheet' page and stick it somewhere handy.")


OWN_FILES = re.compile(r"^(tracker\.json|\.tracker\.json\.tmp|latest-report\.html|fridge-sheet\.html|next-checkup\.ics|"
                       r"fix-guides\.html|share-report\.html|"
                       r"network-report-.+\.html|network-data-.+\.json)$")


def _make_private(root):
    """Make reports saved by older versions private to this user (new ones already are, via the umask).
    Touches only Homenet's own files: household folders (those with a tracker.json) get 0700 and the files Homenet
    writes in them 0600, plus the households index. Anything else in the folder, which may be a folder the person
    already uses for other things, is left alone; links are never followed. No-op on Windows."""
    if os.name == "nt" or not root or not os.path.isdir(root) or os.path.islink(root):
        return

    def chmod(path, mode):
        try:
            if not os.path.islink(path):
                os.chmod(path, mode)
        except OSError:
            pass
    try:
        entries = os.listdir(root)
    except OSError:
        return
    ours = True
    for name in entries:
        path = os.path.join(root, name)
        if name == "index.html":
            chmod(path, 0o600)
        elif os.path.isdir(path) and not os.path.islink(path) and os.path.isfile(os.path.join(path, "tracker.json")):
            chmod(path, 0o700)
            try:
                for f in os.listdir(path):
                    if OWN_FILES.match(f):
                        chmod(os.path.join(path, f), 0o600)
            except OSError:
                pass
        else:
            ours = False
    if ours:  # the folder holds only Homenet's files: close the folder itself too
        chmod(root, 0o700)


def gui_cli():
    """Entry point for the installed 'homenet-gui' command: same as 'homenet --gui'."""
    if "--gui" not in sys.argv[1:]:
        sys.argv.insert(1, "--gui")
    cli()


def cli():
    """Entry point for the installed 'homenet' command (and for running this file directly)."""
    _easy = sys.argv[1:] in ([], ["--text"])
    if os.name != "nt":
        os.umask(0o077)  # new reports, scan data and caches are private to this user
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
    except SystemExit as _e:
        if _easy and _e.code not in (None, 0):
            print(_e.code)
        elif not _easy:
            raise
    except Exception:
        if not _easy:
            raise
        import traceback
        traceback.print_exc()
        print("\nSomething went wrong. Please send the text above to whoever gave you this tool.")
    home = os.path.abspath(os.path.expanduser(DEFAULT_HOME))
    for i, a in enumerate(sys.argv):
        if a == "--home-dir" and i + 1 < len(sys.argv):
            home = os.path.abspath(os.path.expanduser(sys.argv[i + 1]))
        elif a.startswith("--home-dir="):
            home = os.path.abspath(os.path.expanduser(a.split("=", 1)[1]))
    _make_private(home)
    if _easy:
        try:
            input("\nPress Enter to close this window ... ")
        except (EOFError, KeyboardInterrupt):
            pass


if __name__ == "__main__":
    cli()
