<p align="center"><img src="assets/ndessk-square-logo-512.png" alt="nDessk square logo" width="96" height="96"></p>

# Homenet

<p align="center"><i>Home network check-up · a project of nDessk</i></p>

A friendly, permission-based home network audit with a focus on smart devices. Run it from a laptop connected to the household's Wi-Fi, either in a **point-and-click window in the web browser** or in the terminal. It produces an HTML report with:

- a grade and a tiered to-do list
- **make, model, type and name for every device** it can identify: phones, computers, router, cameras, TVs, speakers, plugs, printers and more
- a **risk score for every smart device**, riskiest first, explaining why and what to do
- **what the internet can see** of the home, and which **actively exploited flaws** (CISA list) affect its devices
- **firmware versions**, and whether a device says an update is waiting
- a **plan for separating smart devices** onto a guest/IoT network, device by device
- a **guest network isolation test**
- **Wi-Fi checks**: lookalike networks copying the home's Wi-Fi name, WPS, crowded channels, and signal strength room by room
- an **IPv6 check**: whether devices get public IPv6 addresses, and whether the router's IPv6 firewall is protecting them
- a **DNS hijack check**: whether the home's DNS gives truthful answers
- **step-by-step router menu paths** for each fix (Netgear, Orbi, TP-Link, Deco, ASUS, Linksys, eero, Google Nest Wifi, Xfinity, FRITZ!Box)
- a **home map**: rooms laid out by floor, coloured by Wi-Fi signal, with each device shown in its room and coloured by risk
- a **network diagram**, now and after the separation plan
- a printable one-page **fridge sheet** with the top three things to do, in plain words
- **progress since the last check** (score change, what's fixed, new devices), and a calendar reminder for the next check-up
- what's already good

Open `sample-report.html` to see an example: a made-up family on their second visit, with the history, the home map, the network diagram, the router guide, and the Wi-Fi, IPv6 and DNS sections. `sample-fridge-sheet.html` is its one-page printout, `sample-fix-guides.html` its fix guides, and `sample-share-report.html` the copy made for sending to family. All the data is made up.

## Install (Mac and Linux)

It needs only Python 3.8 or newer. From this folder:

```bash
sh install.sh
```

What the installer does:
- **Installs for you only**, with no admin rights: the program goes in `~/.local/share/homenet` and the `homenet` and `homenet-gui` commands in `~/.local/bin`.
- **Puts the command on your PATH,** asking first. It adds one line to `~/.zprofile` (zsh, the Mac default), `~/.bashrc` (bash on Linux), `~/.bash_profile` (bash on a Mac) or `~/.profile`. Open a new terminal window afterwards.
- **Finds Python.** On a Mac without Python it starts Apple's free command line tools install; run the installer again when that finishes. On Linux it says which package to install.
- **Checks optional Linux tools** (`ip`, `ping`, `nmcli`, `iw`): the check-up runs without them but sees less, and it prints the install command for Debian/Ubuntu and Fedora.

Afterwards:
- **Update:** get the new version and run `sh install.sh` again.
- **Uninstall:** `sh install.sh --uninstall`. Household reports in `~/homenet-checkups` are kept.
- **Python users can install it as a package instead:** `pipx install .` (or `pip install .` in a virtual environment) gives the same `homenet` command, plus `homenet-gui`.
- **Older installs:** if an earlier copy was installed as `homenet-checkup`, the installer removes that old command and program folder. Reports are unaffected.
- **Two commands:** `homenet` and `homenet-gui`. With no options, `homenet` opens the browser window; `homenet-gui` always opens it (the same as `homenet --gui`).

Windows: use the `.exe` (see **Giving it to a friend** below), or run the file directly with Python.

### macOS (Apple Silicon and Intel)

1. Python 3 comes with Apple's Command Line Tools. Check with `python3 --version`; if macOS offers to install the tools, accept, or run `xcode-select --install`.
2. Get the code: `git clone https://github.com/TeebooTed/homenet.git && cd homenet`, or copy this folder over.
3. `sh install.sh --yes`, then open a new Terminal window and run `homenet --version` (it should print `homenet 3.3.1`), then `homenet-gui` to open the browser window. If `homenet` isn't found, run `~/.local/bin/homenet --version`.
4. The first scan may ask to let Terminal (or your terminal app) find devices on the **Local Network**: click **Allow**. Nearby Wi-Fi names need Location Services permission for the terminal app; without it macOS hides them and the lookalike-network check sees less.
5. No administrator rights or `sudo` are needed.

### Linux (supported distributions)

Homenet uses only the Python 3.8+ standard library and standard Linux networking utilities (`ip`, `ping`, `nmcli`, `iw`, and optionally `arp` and `resolvectl`). No `sudo` or third-party Python packages are needed to run it. It works on any modern Linux distribution with Python 3.8+, including:

| Family | Supported distributions | Optional tools for full Wi-Fi & LAN checks |
| --- | --- | --- |
| **Debian / Ubuntu** | Ubuntu 20.04+, Debian 11+, Linux Mint, Pop!_OS, Zorin OS, elementary OS, MX Linux, Raspberry Pi OS | `sudo apt install python3 iproute2 iputils-ping network-manager iw net-tools` |
| **Fedora / RHEL** | Fedora, RHEL 9+, Rocky Linux, AlmaLinux, CentOS Stream, Nobara | `sudo dnf install python3 iproute iputils NetworkManager iw net-tools` |
| **Arch** | Arch Linux, Manjaro, EndeavourOS, Garuda, CachyOS, SteamOS | `sudo pacman -S python iproute2 iputils networkmanager iw net-tools` |
| **openSUSE** | openSUSE Tumbleweed, openSUSE Leap 15+ | `sudo zypper install python3 iproute2 iputils NetworkManager iw net-tools` |
| **Alpine** | Alpine Linux 3.13+ | `sudo apk add python3 iproute2 iputils networkmanager-cli iw net-tools` |
| **Void** | Void Linux | `sudo xbps-install -S python3 iproute2 iputils NetworkManager iw net-tools` |
| **Gentoo** | Gentoo Linux | `emerge dev-lang/python sys-apps/iproute2 net-misc/iputils net-misc/networkmanager net-wireless/iw` |
| **NixOS** | NixOS | Include `python3`, `iproute2`, `iputils`, `networkmanager`, `iw` in `environment.systemPackages` (or `nix-shell -p ...`) |

What each optional tool adds:
- `ip` (`iproute2`) and `ping` (`iputils`) find devices, gateway, subnet, and IPv4/IPv6 neighbors (`arp` from `net-tools` is an optional fallback for MAC addresses).
- `nmcli` (NetworkManager) reads Wi-Fi details and scans nearby networks (for lookalike Wi-Fi checks).
- `iw` measures Wi-Fi signal strength (dBm) for the room-by-room home map and checks for WPS.
- Minimal or server distros without NetworkManager still run full device, port, UPnP, IPv6, DNS, and internet-exposure checks.
- **Note on WSL:** Windows Subsystem for Linux uses a virtualized network adapter and cannot see your Wi-Fi or local LAN directly—on Windows, run `Homenet.exe` or `python homenet.py` natively instead.

Install steps on Linux:
1. Check `python3 --version` is 3.8 or newer, and optionally install the tools for your distro above.
2. `git clone https://github.com/TeebooTed/homenet.git && cd homenet`, then `sh install.sh --yes`.
3. Open a new terminal and run `homenet --version` (it should print `homenet 3.3.1`), then `homenet-gui` to open the browser window, or `homenet --household "Home"` in the terminal.

## The window (easiest)

```bash
homenet
```

With no options, it opens a window in the web browser. Without installing, run `python3 homenet.py`; on Windows, double-click the `.exe`. Everything the terminal version does is in the window:

- **Households:** every home you've checked, with its grade, what's still open, and when the next check-up is due (marked *due soon* or *overdue*).
- **New check-up:** the home's name, your name, how many floors it has, which internet checks to run, and a box to confirm you have permission. The scan's progress shows while it runs.
- **Seven short steps afterwards:**
  1. Name devices it couldn't identify. **Find it** helps with the ones nobody recognises (see below).
  2. Give the router's brand, if it couldn't tell.
  3. Run the guest Wi-Fi test. Switch Wi-Fi networks and the page keeps working.
  4. Walk around: type a room, tap where it is on the floor plan, then press **Measure here**.
  5. Say which room each device is in.
  6. Answer the yes / no / not sure questions, with last visit's answers filled in.
  7. Check the summary and press **Create the report**.
- **To-do list for each home:** grouped by urgency. **Mark done**, **Leave as is** (with a reason), **Reopen** or **Add note**; the report and fridge sheet update straight away. Items that have a fix guide link to it. It also has buttons for the full report, the fridge sheet, **Fix guides**, **Share…**, the calendar reminder, **Rooms & map** to measure more rooms later, and **Check again** for the next visit. **Devices not identified yet** lists what still has no name, each with **Find it**.

### Find this device

For a device nobody recognises. Press **Find it** and the window checks every second or two whether the device still answers on the network (a ping and a knock on a few ports; nothing is logged into or changed). Then unplug things, or switch them off, one at a time: when the status changes to **Not answering** (about 5 seconds later), the last thing you unplugged is the one. Plug it back in, give it a name and a room, and press **Save**: the report, map and to-do list update. Phones and laptops usually stop answering when their Wi-Fi is turned off.

It only watches devices the scan found on this network, and stops on its own when the pop-up closes, after 20 minutes, or if the window stops asking. It doesn't use Wi-Fi signal strength to locate things or sense anything through walls.

### Fix guides

`fix-guides.html` in each household folder has short, plain-language walkthroughs with pictures for the five most common fixes:

1. Change the router's admin password
2. Update the router's software
3. Put gadgets on a guest Wi-Fi
4. Lock down the cameras
5. Turn on two-step sign-in

They're written for the family to follow between visits. Guides that match items on this household's to-do list come first and say which item they fix. Where Homenet knows the router brand, the steps use its menu names, and the camera and gadget guides list this home's devices by name. The report's to-do items and the fridge sheet point to the right guide.

### Sharing the report with family

`share-report.html` is a copy of the report that's safe to send: a single file that opens in any browser, with the fix guides added at the end. Left out of it:

- device hardware (MAC) addresses
- the home's public internet address
- its IPv6 addresses
- neighbours' Wi-Fi names (lookalikes of this home's name stay in, since they're a finding)

In the window, **Share…** offers three buttons:

- **Download a copy to send:** saves the file as "Homenet report - *name*.html".
- **Save as PDF:** opens the print window. Choose *Save as PDF* (or *Microsoft Print to PDF*).
- **Preview.**

The full report, the data files and the tracker stay in the household folder and aren't sent anywhere.

The window only works on this computer. The program serves it at `127.0.0.1`, so other devices can't reach it, and every request has to carry a random key that's in the link it opens. Keep the terminal window open while you use it; the **Close** button (or Ctrl+C) stops it. If the browser doesn't open, copy the link printed in the terminal.

`homenet --gui` opens the window even with other options, for example `--offline` or `--network`, which then become its defaults. `homenet --text` asks everything in the terminal instead.

## Run it in the terminal

```bash
homenet --household "Aunt Jo" --auditor "Your Name"
```

Without installing, the same works as `python3 homenet.py …`. `homenet --version` shows which version is installed.

Takes about 1–3 minutes. Then it:

1. lists devices it couldn't identify, so the household can name them (e.g. "Wyze cam in garage"; that answer feeds back into identification)
2. asks the router's brand, if it couldn't tell, so the router steps are exact
3. offers to **test the guest/IoT Wi-Fi**: you switch the laptop to it, press Enter, and it checks whether main-network devices can be reached
4. offers a **Wi-Fi walk-around**: carry the laptop to each room, type its name and roughly where it is (e.g. `2 back left`); it measures signal and router round-trip there
5. offers to **place devices on the home map**: which room each one is in
6. asks up to 13 yes/no questions (the WPS question is skipped when the scan can see the answer)

Each household gets its own folder (see **Keeping track across visits** below). On a return visit the scan picks up where you left off: the household's answers and device names carry over, and the report shows progress since last time.

**Before your first visit, run it once at home.** That downloads the MAC-address vendor list (about 5 MB, from IEEE) and CISA's exploited-vulnerability list into `~/.homenet/`. The CISA list refreshes weekly when online.

**What leaves the house:**
- The internet-exposure check sends the home's **public IP address** to ipify.org (to learn it) and to Shodan InternetDB (to see what internet scanners have recorded). Turn it off with `--no-exposure-check`.
- The DNS check looks up seven popular site names (Google, Microsoft, PayPal, Amazon, Apple, Facebook) through Cloudflare's and Google's encrypted DNS, and opens an ordinary HTTPS connection to any address that differs. That's the same traffic as visiting those sites. Turn it off with `--no-dns-check`.
- Nothing else about the home or its devices is sent. `--offline` turns off all internet lookups; the DNS check then only asks the home's own DNS about names whose answers never change.

| Option | What it does |
|---|---|
| `--no-interview` | Skip device naming and questions |
| `--network 192.168.1.0/24` | Choose the subnet yourself |
| `--home-dir PATH` | Where household folders live (default `~/homenet-checkups`, or the `HOMENET_HOME` environment variable) |
| `--out FOLDER` | Save this scan in a specific folder instead of the household's folder |
| `--track "Aunt Jo"` | Update the to-do list without rescanning (mark items done, accept a risk, add notes) |
| `--list` | One line per household: grade, what's open, when the next visit is due |
| `--index` | Rebuild the all-households page |
| `--yes` | Skip the "do you have permission?" prompt |
| `--offline` | No internet lookups at all (uses cached lists) |
| `--no-exposure-check` | Skip the public-IP / Shodan lookup only |
| `--oui-file PATH` | Use your own copy of the MAC vendor list |
| `--compare OLD.json` / `--no-compare` | Compare with a specific earlier check / don't compare |
| `--guest-check SCAN.json` | Run only the guest-network isolation test later (connect to the guest Wi-Fi first) |
| `--rerender SCAN.json` | Rebuild a report from a saved scan without rescanning |
| `--rooms "Aunt Jo"` | Do the Wi-Fi walk-around and/or place devices on the home map later, then update the latest report |
| `--floors 2b` | Floors above ground for the home map (1–3), `b` for a basement; otherwise asked during the walk-around |
| `--no-rooms` | Don't offer the walk-around or the home map during a scan |
| `--no-dns-check` | Skip the DNS hijack check |
| `--router-brand Netgear` | Set the router brand for the settings guide, if it wasn't detected (remembered for next time) |
| `--recheck-months 12` | Change this household's routine re-check interval (default 6 months) |
| `--open` | Open the report in the browser when done |
| `--gui` | Use the browser window (the default with no options at all) |
| `--text` | On its own: the guided **easy mode** in the terminal. It asks for a name for the home, runs everything, then opens the report and fridge sheet |

Each scan writes into the household's folder:

```
~/homenet-checkups/
  index.html                       all households at a glance
  aunt-jo/
    latest-report.html             the current report: give this to them
    fridge-sheet.html              one printable page: the top three things to do
    fix-guides.html                step-by-step guides with pictures for the common fixes
    share-report.html              a copy to send to family, private details left out
    next-checkup.ics               calendar reminder for the next check-up (opens in any calendar app)
    tracker.json                   the to-do list and its history
    network-report-aunt-jo-<date>.html   snapshot of each visit's report
    network-data-aunt-jo-<date>.json     raw scan data
```

Keep these folders private: they list each home's devices and weaknesses. Give each family only their own report; `share-report.html` is the one made for sending.

## Keeping track across visits

Every to-do item gets a stable ID, so the same problem is recognised visit after visit. Each item has a status:

| Status | Meaning | On the to-do list? | Counts in the score? |
|---|---|---|---|
| **Open** | Found and not dealt with yet | Yes | Yes |
| **Done** | You marked it done; waiting for the next scan to confirm | No ("awaiting scan") | No |
| **Fixed** | A scan no longer sees it, or the household confirmed it | No ("Fixed so far") | No |
| **Reopened** | Marked done or fixed, but the next scan still found it | Yes, flagged red | Yes |
| **Accepted** | Left as it is on purpose, with a reason | No ("Accepted risks") | No |

**Every scan updates the list:**
- New problems are added.
- Problems the scan no longer finds become **fixed**, with how it knows, e.g. "no longer detected" or "device not seen on this scan".
- Items marked done but still found are **reopened**. If the work helped but something smaller remains on the same device, the item stays open with a "partly fixed" note. For example, a plug's password is now set, but its firmware is old.
- Items the scan couldn't check this time are left alone. For example, internet-exposure items aren't touched when run with `--offline`.

**Between scans** (e.g. you fixed things on the spot, or the family texts you "2FA is on now"):

```bash
python3 homenet.py --track "Aunt Jo"
```

It lists the open items by number. Commands:
- `d 3` (or `d 1 3 4`): mark items done
- `a 5`: accept item 5 (asks for a reason)
- `r 3`: reopen item 3
- `n 7`: add a note to item 7
- `all` / `open`: show every item / only open ones
- `q`: save and quit

Items based on the household's answers (e.g. "Email accounts lack two-factor authentication") count as **fixed** right away when marked done, because no scan can check them. The report and index are rebuilt when you quit.

**On the next visit,** run the normal scan command:
- Last visit's answers are shown in `[brackets]`; press Enter to keep each one.
- Device names the household gave are reapplied by MAC address. Phones with private (randomized) addresses are skipped, since those addresses change.

**The report gains:**
- a **History** section: a score chart and a table of every scan and work session
- **Reopened** and **open since …** labels on to-do items, and your notes under each item
- **Done (awaiting scan)**, **Accepted risks** and **Fixed so far** sections
- a **suggested next visit**: 2 weeks if urgent items are open, a month if "this week" items are, otherwise 6 months

**Reminders.** Every run writes `next-checkup.ics` into the household's folder: a calendar event on the suggested date, with an alert a week before. Open it to add it to your calendar, or send it to the family. It keeps the same ID, so opening a newer one moves the event instead of duplicating it. `--list` (or `index.html`) shows every household sorted by which is due next, flagged **due soon** (within 30 days) or **overdue**.

## How devices are identified

Each device is scored on every clue available; the strongest clues win:

| Clue | Typical result |
|---|---|
| Bonjour/mDNS announcements | "Kitchen speaker", Google Nest Mini; "Dana's iPhone", iPhone15,2; HomeKit accessory types; printer model |
| UPnP device descriptions | Router make/model, TVs, Sonos, NAS model |
| ONVIF / WS-Discovery | IP camera make and hardware model |
| Roku and Shelly status pages | Exact model, software version, whether login is on |
| MAC address vendor (IEEE list) | Ring, Wyze, Hikvision, ecobee, Espressif (cheap smart plugs) … |
| Hostnames, NetBIOS names, web page titles, server headers | "HS105", "DESKTOP-…", "NETSurveillance WEB" |
| Open ports | Kasa 9999, Tuya 6668, Roku 8060, ADB 5555, XMeye 34567 … |

Phones and laptops often use a **private (randomised) Wi-Fi address**, so their maker can't be read from the MAC. The report marks these.

## How smart devices are scored (0–100)

The score starts from the kind of device (a camera starts higher than a thermostat). Points are then added or taken away for what was found:

- **Adds risk:**
  - Telnet or Android debugging open
  - a UPnP port forward exposing the device to the internet
  - a camera stream that plays without a password
  - MQTT or a control page that accepts anyone
  - the old Kasa protocol, or an open proxy
  - a maker with a record of serious flaws (Hikvision, Dahua, Xiongmai)
  - an outdated embedded web server, or an unencrypted admin page
  - a no-name brand, or a device we couldn't identify
  - sharing the network with the household's computers
- **Lowers risk:** a large maker that ships automatic updates, Matter or HomeKit support, a password-protected stream or control page.

70 or more is Critical, 50 or more High, 30 or more Medium, anything below that Low.

## The newer checks, in more detail

**What the internet can see.** The home's public IP is looked up in Shodan InternetDB, a free record of what internet-wide scanners have seen. No scan is sent to the home. Open ports are matched to the router's UPnP forwards, so the report can say e.g. "554 forwarded to the Hikvision camera". It also notes when the provider uses carrier-grade NAT, which makes direct exposure impossible. Shodan's data can be days or weeks old.

**Actively exploited flaws.** Each device's maker and model is checked against CISA's Known Exploited Vulnerabilities list, the flaws attackers are using right now:
- **Model named in a CISA entry:** this raises the device's risk a lot.
- **Only the maker matches** (for that kind of device): this is flagged lightly. Big makers that auto-update aren't flagged on maker alone.
- **The router** is checked the same way.

**Firmware.** Versions are read where devices report them: Shelly (including "update waiting"), Roku, printers over IPP, Google Cast, and UPnP descriptions. A firmware build more than two years old is flagged.

**Guest/IoT isolation test.** This runs from the guest Wi-Fi. It tries to connect only to ports the main scan already found open on main-network devices, plus ping. It also checks whether the router's settings page is reachable from the guest network.

**Separating smart devices.** Every device is assigned to a network:
- **Move to the guest/IoT network,** with the app to use for each, e.g. "Kasa app", "Ring app", "on the TV: Settings → Network".
- **Keep on main:** phones, computers, printer, NAS.
- **Remove or replace.**
- **Identify first.**

Where possible the plan includes router-specific steps. It warns about casting/AirPlay devices, 2.4 GHz, and WPA3-only networks. When gadgets outnumber computers it recommends the **swap trick**: give the guest network the *current* Wi‑Fi name and password, so the gadgets follow by themselves, and give the main network a new one.

**Progress since last time.** The previous visit's scan is re-judged with today's rules, so the item lists compare fairly. The headline uses the grade the family was actually given that day. The report shows the score change, what's fixed, what's new, devices that appeared or disappeared, and devices whose risk changed. Accepted risks are left out of the comparison.

## Wi-Fi, IPv6, DNS and router checks

**Lookalike networks.** The laptop's own list of nearby Wi-Fi networks is compared with the home's:
- **Same name but no password** ("evil twin"): flagged high. Phones that remember the name can join it on their own.
- **Name one or two characters off** (e.g. `Sm1thHome`, or `rn` for `m`): flagged high if open, low if secured.
- The home's own variants (`…_5G`, `…-EXT`, `…-Guest`) are not flagged.

**Crowded channel.** Counts other networks loud enough to interfere on the home's channel (and the overlapping 2.4 GHz channels). It suggests the quietest of 1, 6 and 11 when one is clearly better. The report includes a per-channel chart.

**WPS.** On Linux the router's Wi-Fi beacon is read (`iw … scan dump`, no admin rights needed). On any system, a router that announces a Wi-Fi Protected Setup service over UPnP counts as "on". Otherwise the household question stays.

**Signal by room.** During a scan (or later with `--rooms`), carry the laptop around and type each room's name. It records signal strength (strong ≥ −60 dBm, good ≥ −67, fair ≥ −75, weak below) and the round-trip time and loss to the router. Weak rooms become a to-do item with placement and mesh advice. A later walk replaces readings for rooms with the same name.

**IPv6.** It checks three things:
- Does this laptop get a public IPv6 address?
- Which devices answer on IPv6 (an all-devices ping on the local link, then the neighbour table)?
- Does the router report its IPv6 firewall state over UPnP? This is the standard `WANIPv6FirewallControl` read; many routers don't offer it.

Firewall reported off: urgent. Not reported: a "check this setting" item, because a scan from inside the home can't test inbound IPv6.

**DNS hijack.** Each DNS server the laptop uses, plus the router, is asked:
- names whose answers never change (`one.one.one.one` → 1.1.1.1, `dns.google` → 8.8.8.8, `dns.quad9.net` → 9.9.9.9)
- a random made-up name, to catch typo redirection
- (online only) popular sites, compared with encrypted DNS. An address that differs is accepted only if the server there proves it is that site with a valid HTTPS certificate, because big sites legitimately use many addresses.

A wrong fixed answer, or a failed certificate check, is urgent.

**Router steps.** The router's brand is taken from its own announcements, or from the household's answer, which is remembered. Each fix done in the router (UPnP, WPS, firmware, admin password, remote management, guest network, IPv6 firewall, DNS, Wi-Fi security, channel, port forwards) gets a line like "On your Netgear: ADVANCED → Advanced Setup → UPnP → untick 'Turn UPnP On' → Apply". The report also gets a "Router settings guide" table. These are typical paths; menus move between models and firmware versions, so the report says so and links a manual search. Unknown brands get general directions.

**Fridge sheet.** `fridge-sheet.html` prints on one page. It shows the top three open items in plain words ("Turn on two-step login for everyone's email" / "Why: email can reset every other password"), with tick boxes and a few everyday habits. Router items add "Router setting: ask <your name> if you're unsure".

## Home map and network diagram

**Home map.** Each floor is drawn as a 3 × 3 grid seen from above, with the street side at the bottom.
- **Floors:** the walk-around first asks how many floors the home has above ground: 1, 2 or 3, with `b` added for a basement (e.g. `2b`). It's asked once and remembered; `--floors 2b` sets it from the command line. Every floor is drawn, even before any room is placed on it.
- **Where rooms go:** give each room a floor and a spot: `1 front left`, `3 back`, `B` (basement), `top right`. Floors are `1`–`3`, `B`, words like `ground`, `second` or `top`, or `upstairs` in a two-floor home. Front/back and left/right are as seen from the street; anything left out means the middle. A one-floor home only needs the spot (`back left`). A floor the home doesn't have is refused with a hint, and a room remembered on a floor the home no longer has is asked about again.
- **Room colours:** strong, good, fair or weak, from the signal measured there. Grey means not measured on this visit.
- **Devices:** each device appears in its room, with a dot for its risk. The router gets 📡.
- **Placing devices:** the tool lists the devices (router first, then riskiest) and asks for each one's room. Enter keeps the suggestion: last visit's room, or a room named in the device's label ("Wyze cam in garage" → Garage).
- **Remembered:** room positions and device rooms carry over between visits, so a return visit only asks about new rooms and devices. Devices are remembered by MAC address. Phones with private (changing) addresses are matched by IP for that visit only.
- **Leftovers:** rooms without a position are shown below the floors. Smart devices not yet placed are listed, with the `--rooms` command to place them.

**Network diagram.** Shows the network side by side:
- **Now:** everything on one Wi-Fi, how many gadgets share it with the phones and computers, and the guest network's state (isolated, leaky or missing).
- **After the plan:** the main network with only phones, computers and the family's files; the guest/IoT network with the gadgets; plus what to unplug and what to identify first.

It follows the separation plan, including the "swap trick" where the guest network takes over the current Wi-Fi name.

**About "seeing through walls" with Wi-Fi.** Research systems (e.g. "DensePose from WiFi") can detect people and their movements from detailed Wi-Fi signal measurements. They need special Wi-Fi hardware placed around the house and trained models, and they track people, not rooms. This tool deliberately doesn't do that. The map comes from what the household tells it, plus the signal the laptop measures.

## Giving it to a friend to run themselves

Run with **no options**, which is what double-clicking does, the tool opens the browser window. It guides them through the check-up step by step, then shows their to-do list with the report and fridge sheet. The terminal window that comes up alongside must stay open while they use it.

`homenet --text` is the terminal-only easy mode:
1. It asks what to call the home and confirms it's their network.
2. It runs everything.
3. It opens the report and the fridge sheet in the browser.
4. It waits for Enter before the window closes. If something goes wrong, it shows the error instead of vanishing.

**Building the hand-out versions:**

```bash
python3 packaging/build.py
```

That builds `dist/homenet.pyz`, one file for **Mac and Linux**, and copies `install.sh` next to it. To get a single program for the system you're building on (Windows `Homenet.exe`, Mac or Linux `Homenet`), use PyInstaller:

```bash
python3 -m pip install pyinstaller
```

```bash
python3 packaging/build.py --exe
```

PyInstaller can't build for another system. To get the Windows `.exe`, either run that on a Windows PC, or put this folder in a GitHub repository and run the **build** workflow (`.github/workflows/build.yml`, from the Actions tab). It builds Windows, Mac and Linux versions; download them from the run's Artifacts.

**Changing the window's page:** it's `gui/page.html`, styled with [Tailwind CSS](https://tailwindcss.com). After editing it, rebuild with:

```bash
python3 packaging/build_gui.py
```

That needs Node.js and installs the pinned Tailwind version from `gui/package.json` the first time. It compiles only the styles the page uses and builds the page into `homenet_gui.py`, so running the tool still needs only Python and no internet.

**What to send:**

| Their computer | Send | They do |
|---|---|---|
| Windows | `Homenet.exe` | Double-click. Windows SmartScreen will warn about an unknown publisher: **More info → Run anyway**. Allow the firewall prompt on private networks. |
| Mac | `homenet.pyz` and `install.sh` (both in `dist/`) | In Terminal: `sh ~/Downloads/install.sh`, then open a new window and run `homenet`. No-install alternative: send `run-mac.command` too and double-click it (first time: right-click → Open → Open). |
| Linux | `homenet.pyz` and `install.sh` | `sh install.sh`, then `homenet`. Or without installing: `python3 homenet.pyz` |

**Things to know:**
- The `.exe` isn't code-signed, so SmartScreen warns. Some antivirus products flag network scanners built with PyInstaller. Signing the `.exe` with a code-signing certificate is the real fix.
- On macOS 14 and later, the Terminal may ask for **Local Network** access: allow it, or the scan sees almost nothing. Without Location Services permission, macOS may hide nearby network names, so the lookalike check sees less.
- Windows command output is read in English; on Windows set to another language, some Wi-Fi details may show as unknown.
- If you hand out the Python files instead of the `.pyz`, send `homenet.py` and `homenet_gui.py` together; without `homenet_gui.py` it falls back to asking in the terminal.
- Results land in the friend's own `homenet-checkups` folder. Ask them to send you `latest-report.html` (or the whole household folder) if they want your help.

## Changes in 3.3.1 (edit the home layout)

- **Move rooms by drag and drop:** on the home layout grid, in step 4 of a check-up and in **Rooms & map** for a household, drag a room to another square. Dropping it on an empty square moves it; dropping it on another room swaps the two, so no room is lost. On a touch screen, press and hold a room briefly, then drag it. Clicking squares to choose where a room is still works as before.
- **Rename rooms:** each room square has a small pencil button. It turns the square into a text box; Enter or **Save** keeps the new name, Escape or **Cancel** leaves it. Empty names and names already used by another room are refused.
- A rename also renames the room in the device placements, including ones from earlier visits. Moves and renames are saved with the rest of the answers (when the report is created, or with **Save and update the report** in **Rooms & map**), and the report, fridge sheet, fix guides and shareable report are rebuilt. The server checks the edited layout: names can't be empty or repeated, and two rooms can't share a square.

## Changes in 3.3 (find, fix guides, sharing)

- **Find this device:** a live "is it still answering?" watcher for devices nobody can identify. Unplug things one at a time, and when it stops answering you've found it; name it and put it in a room in the same pop-up. It's in the window, both in the first step after a scan and on each household's page.
- **Fix guides:** `fix-guides.html`, with illustrated step-by-step guides for the top five fixes, tailored to the household (its router brand, its cameras, the gadgets to move to a guest network). They're linked from the report, the fridge sheet and the to-do list in the window.
- **Shareable report:** `share-report.html`, one file without private details, ready to email or save as a PDF. In the window, use **Share…**.
- **Review fixes:** Find this device now also checks that the chosen address is a private IPv4 address, starts and stops watchers one at a time so only one runs, and stops watching when the window is closed. The shareable report also removes hardware addresses of IPv6 neighbours and of nearby access points, hardware addresses written with dashes or without separators, and IPv6 addresses of every kind (link-local and unique-local too), not only public ones. The download name for the shareable report is reduced to plain ASCII, so quotes or line breaks in a household name can't break the download header, and the original name is kept in an encoded form. The sample report had a broken link (`<a <a href=…`), now fixed.
- The window shows the version in its header, and a household's score trend notes when today's score differs from the last scan's.

## Changes in 3.2.1 (fixes to the 3.1 security changes)

- **Device identification restored, still safely:** 3.1 stopped following *all* redirects from local devices. Many routers and cameras send `/` to a login page, and that page is often the only place they name themselves (for example "NETGEAR Router RAX50"), so those devices were being identified less well. Redirects are now followed only when they stay on the same device (same address; `http` to `https` is allowed), at most 3 in a row. A redirect to another host, the internet or a non-web address is still refused.
- **Tightening permissions no longer touches other files:** 3.1 made *every* file under the reports folder owner-only and removed the "can run" permission. If `--home-dir` or `HOMENET_HOME` pointed at a folder used for other things (Documents, Dropbox), even `homenet --list` changed those unrelated files and scripts in it stopped running. Now only household folders (those with a `tracker.json`), the files Homenet writes in them, and the households index are tightened. The reports folder itself is closed only when it holds nothing but Homenet's files. New files are still private from the start.
- Installer: the uninstall and clean-up `rm -rf` lines are guarded against an empty variable.

## Changes in 3.2 (browser window)

- **New point-and-click window** in the web browser (upstream addition): `homenet` with no options, `homenet --gui` or `homenet-gui` opens it; `homenet --text` keeps the terminal questions. The installer adds the `homenet-gui` command on macOS and Linux, and installs `homenet_gui.py` next to `homenet.py`.
- The window is branded **Homenet** with the nDessk square logo in its header and browser-tab icon, matching the reports.
- **Window security:** the server already listened only on `127.0.0.1` and checked the Host and Origin headers and a random per-run key. Added: household folders reached through a symlink that points outside the reports folder are refused; such folders are also left out of the household list, and tightening permissions no longer follows symlinks (which could have changed the permissions of whatever the link pointed to); the network range typed in the window must be a private IPv4 range; a malformed `Content-Length` gets a clear error; `/favicon.ico` serves the nDessk logo.
- The invalid-network check from 3.1 now lives in the shared scan code, so it applies to the window as well as the terminal.
- Reports, fridge sheet and index stay branded as in 3.1.

## Changes in 3.1 (Homenet rebrand and review)

- **Renamed to Homenet** and branded with the nDessk square logo (the blue tile with white expand arrows). The logo and "a project of nDessk" appear on the report, the fridge sheet and the all-households page, which also carry the logo as their browser-tab icon. The logo files are in `assets/`.
- The command is now `homenet` (was `homenet-checkup`), the program file is `homenet.py` (was `homenet_audit.py`), and the hand-out builds are `homenet.pyz` / `Homenet` / `Homenet.exe`. Report file names (`network-report-…`, `latest-report.html`) and the reports folder `~/homenet-checkups` are unchanged.
- The downloaded vendor and CISA lists now live in `~/.homenet`. If `~/.homenet_audit` from an older version exists and `~/.homenet` doesn't, the old folder is reused, so nothing is downloaded again.
- **Security:** requests to local devices no longer follow HTTP redirects, and the router's UPnP control address is only used when it points back at the same device. A device on the network can no longer steer these requests to another host or the internet.
- **Privacy:** new reports, raw scan data and caches are created readable only by the user who ran Homenet (folder `~/homenet-checkups` is set to owner-only, files to owner-only). Existing folders are tightened the next time Homenet runs.
- **Fix:** a mistyped `--network` value now stops with a clear message instead of a Python traceback.

## What it does and doesn't do

Non-intrusive by design:
- It reads the laptop's own settings (including its list of nearby Wi-Fi networks) and listens to discovery messages devices already broadcast.
- It checks about 50 ports per device and reads landing pages.
- A few devices are asked whether they require a password (camera RTSP, MQTT, Shelly).
- It sends a few ordinary DNS questions to the home's DNS servers, one ping to "all IPv6 devices" on the local network, and read-only UPnP queries to the router.
- It never guesses passwords, changes settings or exploits anything.
- It refuses to scan non-private address ranges.

It can't see:
- devices on a separate guest network (the isolation test checks the boundary, not what is on it)
- Zigbee/Z-Wave/Bluetooth gadgets behind a hub
- anything internet scanners have not recorded yet (Shodan data can lag by days or weeks)
- malware already on a device

## Tips

- Run it over **Wi-Fi**, not Ethernet, so the Wi-Fi security check works.
- On macOS, allow Terminal "Local Network" access if asked. On Windows, Location may need to be on for `netsh` to show Wi-Fi details, and the firewall may ask to allow Python. Allow it on private networks so discovery replies get through.
- Open the router's "connected devices" page alongside the report: it helps name anything left unidentified.
- After the household moves gadgets to a guest/IoT network, re-run the check. The main network should then show only phones and computers.
