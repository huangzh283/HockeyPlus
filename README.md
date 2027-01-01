# HOCKEY+ — Orbital Air Hockey

**Version:** `1.0.0` · **Git tag:** [`v1.0.0`](https://github.com/huangzh283/HockeyPlus/tree/v1.0.0) · [Release notes](RELEASE_NOTES.md)

An outer-space, two-player air hockey game with **two editions**:

- **Browser edition** — zero-install HTML5 Canvas game with an optional perspective Three.js view, served by a tiny bundled Python room server. Includes online rooms, a CPU rival, local 2-player and on-screen touch controls.
- **Desktop edition** — the original Python/pygame game with LAN host/join launchers, a solo CPU mode (Easy / Normal / Hard) and local 2-player.

Both editions share gameplay rules, arena geometry and buffs; each has its own renderer.

## Demo

[![HOCKEY+ demo](web/assets/hockeyplus_demo_poster.jpg)](web/assets/hockeyplus_demo.mp4)

▶ [Watch the HOCKEY+ demo](web/assets/hockeyplus_demo.mp4)

- Black space background with twinkling yellow stars.
- Metal side barriers on the left and right, with blue bolts.
- A yellow puck, and **red and blue UFO deflectors** (flying saucers with rotating rim lights and glass cockpit domes).
- **Online POV:** each player sees their own UFO and goal at the **bottom** of the screen, with their opponent at the top.
- **Black bombs:** skull squares that appear on each player's side every **40 seconds**; touching one with your own UFO triggers a sudden explosion, covers the UFO in a gray cloud that clears over 2 seconds to reveal it blackened, then after a 1-second buffer gives the opponent the round. **Fog** also rolls over the rink every **50 seconds** for **5 seconds**, making play harder to see.
- **Buffs:** nine collectible squares that surface on each player's bottom side — **Fast (green)**, **Tiny (purple)**, **Big (orange)**, **Field (blue)**, **Disarm (red)**, **Long (yellow)**, **Slow (pink)**, **Stick (brown)** and **Antidote (teal)**. Collect them with your UFO or strike them with the puck; the last player to touch the puck gets puck-collected buffs, and the arc around the puck switches to their colour. Buffs are **Stored** until you click/tap the STORED row (or press **Q**) to move them to the **Using** slot and activate them. Your UFO **blinks** when its active buff has less than **3 seconds** remaining.
- Core gameplay visuals and audio are generated in code. Packaged app icons and the optional demo media are in `web/assets/`.

## Browser edition

Requirements: Python 3.10+ (standard library only; no pip install needed for the browser server).

```bash
python web_server.py
```

Open `http://127.0.0.1:8080/` (or the printed **Network** URL from another device on the same Wi-Fi / LAN). Useful options:

```bash
python web_server.py --port 8080      # change port
python web_server.py --open           # also open the local URL in your default browser
python web_server.py --verbose        # log HTTP / WebSocket activity
```

### Browser modes

- **Host Online Game** — creates a room, shows a 4-character code and a share link, and starts when a challenger joins. Before the challenger arrives, the host picks **YOUR DEVICE** (keyboard or a connected controller) and the match rules: **FIRST TO 3 / 5 / 7 / 10 points** or **TIMED 1:00 / 2:00 / 3:00 / 5:00** (default **5:00**). In a timed match the higher score when the clock reaches zero wins; a tie is a **DRAW**, and the live remaining time appears as **TIME m:ss.mmm** (with milliseconds) in the top-right game status line. You play **RED** and see RED at the bottom.
- **Join Online Game** — open the host's shared link (it prefills the room code) or type the code. Pick **YOUR DEVICE** (keyboard or a connected controller) on the Join screen. You play **BLUE** and see BLUE at the bottom.
- **Play vs CPU** — choose **Easy**, **Normal** or **Hard**, **YOUR DEVICE** (keyboard or a connected controller), plus **First-To** (default 7; options 3/5/7/10) or **Timed** (default 5:00; options 1:00–5:00), then play BLUE at the bottom against a computer rival.
- **Local 2 Players** — shared screen / shared touchscreen: RED at top, BLUE at bottom. Opens the device-link screen (shared keyboard + connected controllers via Gamepad API).
- **How to Play** — in-game controls, buffs, POV, CPU/local and touch guide.
- **Demo video** — open `/demo.html` for a fullscreen-capable ~57 s gameplay trailer with every buff (including Antidote), the black bomb, Fog and a title ending, plus synthesised gameplay sound effects and an original music bed (`assets/hockeyplus_demo.mp4`). Press **F**, double-click the video, or use the **FULLSCREEN** button.

### CPU difficulty levels (browser and desktop)

Choosing **Play vs CPU** opens a difficulty chooser in both editions (browser cards are clickable/tappable; desktop uses mouse or ↑/↓ + Enter). Keyboard shortcuts **1**, **2**, **3** pick Easy, Normal, Hard, and **Esc** goes back. The same screen has a **MATCH RULES** selector: **FIRST TO 3 / 5 / 7 / 10 points** (default **7**) or **TIMED 1:00 / 2:00 / 3:00 / 5:00** (default **5:00**). Timed CPU matches end at 0:00.000; a tie is a draw, and the live remaining time appears as **TIME m:ss.mmm** in the top-right game status line. The chosen rules apply to that CPU match and its rematches. The chosen level is shown in the match header (`SOLO · EASY`, `SOLO · NORMAL`, `SOLO · HARD`), the CPU help card and the status line; the help card footer shows the rule (`FIRST TO 7` or `TIMED 5:00`). You play BLUE at the bottom and the CPU plays RED at the top.

| Difficulty | CPU behaviour |
| --- | --- |
| **Easy** | 0.31–0.557 s reaction time, wide aim noise (±70 px), little prediction, frequent hesitation, rare short pulses and almost no buff collecting. Good for learning. |
| **Normal** | 0.135–0.225 s reactions, ±10 px aim noise, moderate prediction, occasional charged pulses and some buff detours. |
| **Hard** | 0.111–0.146 s reactions, ±6 px aim noise, strong prediction, frequent charged pulses and it actively seeks out its own buffs. |

All three levels use the same physics and buff effects as a human player; only the CPU's decisions (reaction time, accuracy, prediction, pulse frequency and buff-seeking) change.

Balance check (run from the project folder, or `npm run test:ai` from `web/`):

```bash
node web/tests/ai_balance.mjs
```

It replays **14 seeded matches per difficulty** (first to 5) with the CPU as RED against a fixed moderate scripted opponent as BLUE, including the UFO/buff rules, puck-collected buffs and Long goal width. The tuned results are **Easy 3/14, Normal 7/14, Hard 12/14** wins, and the test fails if those results drift. The desktop `hockey.py` CPU uses the exact same difficulty presets.

### Engine tests

The rules-engine regression tests need no browser and no extra packages (desktop needs `pygame-ce`, browser needs Node 18+). Run everything from the project folder:

```bash
python tests/run_tests.py          # desktop + browser engine tests
python tests/run_tests.py --py     # desktop engine tests only
python tests/run_tests.py --js     # browser engine tests + CPU balance only
python tests/run_tests.py antidote # only test files matching a name filter
```

The desktop suite in `tests/` loads `hockey.py` headless and covers the base physics/serve/scoring, all nine buffs, Antidote and debuff blocking, the black bomb, Long goal width and last-toucher puck claims, Stick/Fog and saved-buff/timed-match rules. The browser suite in `web/tests/` covers the same rules against `web/js/engine.js`; its files can also be run one at a time (`node web/tests/test_antidote_engine.mjs`) or all together with `npm test` from `web/`.

Online rooms work on the local network because `web_server.py` relays WebSocket messages between the two browsers. Browsers cannot open raw LAN sockets, so this replaces the desktop edition's direct TCP/UDP transport. The server also serves the static files and `/api/info` (used to build the host's LAN share link).

### Browser touchscreen controls

On touch devices (coarse pointer, tablet or phone), touch controls appear automatically during a match. The rink is nudged up to leave a 92 px control strip at the bottom, so the controls never cover your UFO or the bottom goal.

There are **two input styles, and the game auto-detects whichever one you use on the fly** — both stay available, so you can switch at any moment:

- **Slide mode** — touch/drag anywhere outside the buttons (the rink, side bars or control strip). Your UFO follows the horizontal slide. To charge, **press hard**: hold your finger still for about 0.24 s (or press measurably harder on a pressure-sensitive screen) until charge starts, then lift to fire the gravity pulse. While sliding, the D-pad dims and the hint turns yellow (`SLIDE MODE · DRAG TO MOVE · PRESS HARD (HOLD) TO CHARGE`).
- **D-pad mode** — a **3-button pad at the bottom-middle**: the **yellow ◀ and ▶ buttons move** left/right, and the **red middle button charges**; release it to blast. The button shows **CHARGING…** while held and **RELEASE!** at full charge. Pressing any pad button switches back to D-pad mode and brightens the pad (`D-PAD MODE · YELLOW = MOVE · RED = CHARGE`).

Details:

- The hint line above the pad always shows the detected mode (or `SLIDE TO MOVE · PRESS HARD (HOLD) TO CHARGE · OR USE THE PAD` before your first touch).
- Online and CPU matches show one pad for your UFO. **Local 2P** shows two pads — RED on the left, BLUE on the right — and uses two-player button controls (slide is disabled there).
- Multi-touch works: you can hold a move button and the red charge button (or slide) with separate fingers.
- Tap **Ⅱ PAUSE** in the top-left corner to pause (the pause card has Resume and Leave Match buttons).
- A **SOUND ON/OFF** button sits in the top-right corner.
- The browser edition synthesises the same 12 cues as the desktop edition at 44.1 kHz: **hit, wall, pulse, explosion, goal, win, countdown tick, GO, buff, spawn, click** and **menu hover**, with matching volumes and envelopes.

Force touch controls on or off with URL options: `?touch=1` (great for testing on a desktop) or `?touch=0`. A first real touch also enables them on hybrid devices. Landscape orientation gives the largest rink; portrait shows a rotate hint.

## Desktop edition

Requires Python 3.10+ and pygame:

```bash
python -m pip install -r requirements.txt
python hockey.py
```

`requirements.txt` installs `pygame-ce`, which is imported as `pygame`.

The desktop menu has **Host LAN Game**, **Join LAN Game**, **Play vs CPU**, **Local 2 Players**, **How to Play** and **Quit**. In **Play vs CPU** you choose Easy, Normal or Hard (mouse or ↑/↓ + Enter; number keys 1/2/3 also work) and then play BLUE at the bottom with A/D or ←/→ to move and Space to charge. **Local 2 Players** opens the keyboard/controller-link screen described below. Pause with Esc/P, rematch with Enter, and return to the menu with Esc. The CPU uses the same difficulty presets as the browser edition.

### Local 2P keyboard & controller linking (desktop and browser)

Choosing **Local 2 Players** opens a **LINK KEYBOARDS OR CONTROLLERS TO BLUE AND RED** setup screen before the match in both editions. The full per-side link screen belongs to Local 2P; in the browser, the CPU, Host and Join screens each have a **YOUR DEVICE** picker to choose the keyboard or a connected controller for that mode (desktop CPU/LAN modes use the keyboard).

**Browser YOUR DEVICE picker (CPU / Host / Join)**

### 3D Mode

The browser edition offers an optional perspective 3D view. It changes presentation only: the existing 2D simulation still controls physics, AI, buffs, hazards and online state.

**Browser (Three.js):**
- Press **V** or click the top **2D VIEW / 3D VIEW** button during a match. The choice is saved in browser local storage as `hockeyplus-render`.
- The camera follows the local UFO from behind, with the player kept in the foreground and the opponent's goal ahead. Host view reverses the camera direction so RED is at the bottom; normal, CPU and client views keep BLUE at the bottom.
- The scene is built with vendored Three.js v0.188.0 and includes a raised rink, metallic rails and bolts, netted goals, sculpted saucers, a rolling sphere puck, buff/hazard markers, force fields, drifting fog, smoke explosions, puck trail and gameplay particles.
- Charge, active/stored buffs, puck ownership and Stick's puck tether have visible 3D indicators. LONG widens the rendered goal; BIG/TINY resize the UFO.
- The existing 2D HUD and phase overlays remain on top of the 3D rink. If WebGL or Three.js is unavailable, the game falls back to 2D.

**Desktop (PyOpenGL, experimental):**
- Press **V** (or click the top-right **3D EXP** chip) to toggle the optional OpenGL renderer. The preference is saved with the desktop settings in `settings.json` under the HOCKEY+ config directory.
- The desktop renderer is labelled **experimental** in the UI: it draws a perspective follow camera with the same state-driven presentation (rink, rails and widened LONG goals, saucers resized by BIG/TINY, puck and trail, buff/debuff pickups, FIELD shields, fog, explosions) plus charge arcs, active/debuff rings, stored-buff badges and Stick's tether. The 2D HUD and overlays are composited on top, matching the browser edition's information.
- Desktop OpenGL support is platform-dependent and not at visual parity with the browser's Three.js scene (no textured icons or shadows). If OpenGL is unavailable, the game uses 2D rendering; if the 3D draw fails during a match, it automatically switches back to 2D with a toast.

### Local 2P keyboard & controller linking (desktop and browser)

Choosing **Local 2 Players** opens a **LINK KEYBOARDS OR CONTROLLERS TO BLUE AND RED** setup screen before the match in both editions. The full per-side link screen belongs to Local 2P; in the browser, the CPU, Host and Join screens each have a **YOUR DEVICE** picker to choose the keyboard or a connected controller for that mode (desktop CPU/LAN modes use the keyboard).

**Browser YOUR DEVICE picker (CPU / Host / Join)**
- Each screen remembers its own choice. **KEYBOARD** is the default; every controller exposed by the **Gamepad API** appears as its own button, followed by **REFRESH** to rescan after pressing a button on a controller.
- Controllers require a secure page: open `http://127.0.0.1:<port>/` or `http://localhost:<port>/` on the computer with the controller (or serve over HTTPS). On a plain `http://LAN-IP` address the picker explains that controllers are unavailable and keeps keyboard + touch controls.
- If a selected controller disconnects, that mode falls back to **KEYBOARD**. Keyboard and touch controls still work alongside the selected controller in solo/online modes.
- Controller mapping is the same in every mode: **left stick / D-pad** move, **A / B / X** or a trigger charges/launches, **Y** (or **LB**) quick-activates the Stored buff. The host uses the Host-screen choice (RED); the joiner uses the Join-screen choice (BLUE).

**Detection tags**
- **Desktop keyboards:** Linux `/proc/bus/input/devices` entries with a keyboard handler are tagged **KEYBOARD** (built-in or USB) or **BLUETOOTH** (Bluetooth bus `0005`). Junk devices such as power buttons, video buses and WMI hotkeys are filtered out.
- **Desktop controllers:** SDL/pygame joysticks are detected and tagged **CONTROLLER** or **BT CONTROLLER** (when the matching Linux input device is on the Bluetooth bus).
- **Browser:** one **SHARED** keyboard entry is always available (browsers merge all physical keyboards), plus every controller exposed by the **Gamepad API**. Press a button on a controller, then **REFRESH** if it does not appear yet. Bluetooth vs wired is shown only when the gamepad id reports it (`BT CONTROLLER`), otherwise `CONTROLLER`.

**Defaults**
- Desktop, two or more controllers: first two controllers → Blue and Red.
- Desktop, one controller + a direct keyboard: direct keyboard → Blue, controller → Red. Without a direct keyboard: controller → Blue, next device → Red.
- Desktop, keyboards only: first direct keyboard → Blue, next keyboard → Red (same as before).
- Browser: two controllers → Blue/Red; one controller → Blue controller, Red shared keyboard; no controllers → shared keyboard for both.
- With only one device available, both sides share it.

**Picking / mix-and-match**
- Each device row has **BLUE** and **RED** picker buttons. Any combination works: controller + controller, keyboard + keyboard, keyboard + controller, controller + keyboard (including Bluetooth variants). With two or more devices, picking the other side's device swaps the two assignments so Blue and Red stay distinct.
- **Refresh** rescans devices. **Start Match** starts Local 2P with the chosen links; the links stay for rematches.

**Controls**
- **Controller:** Left stick or D-pad moves, **A / B / X** or either trigger charges/launches, **Y** (or **LB**) quick-activates the Stored buff. Touch controls also remain available in Local 2P.
- **Keyboard (desktop live capture):** RED's keyboard uses **A/D + Space + Q**; BLUE's keyboard uses **←/→ + Right Shift/Enter + E**.
- **Shared keyboard fallback/browser:** Red uses A/D + Space + Q, Blue uses arrows + Right Shift/Enter + E; both keyboards can be used at once.
- **Keyboard + controller (Local 2P):** device-aware input keeps the two players separate. When the other side is on a controller, the keyboard player gets the regular controls on whichever side they are linked to: **A/D or arrows** move, **Space or Right Shift/Enter** charge, and **Q or E** quick-activate their own Stored buff. Two shared-fallback keyboards still use the split Red/Blue layouts above; two separately captured desktop keyboards can each use the regular controls independently. Controllers keep the left stick / D-pad, A / B / X / trigger and Y (or LB) mapping.

**Desktop Linux permissions / fallback**
- Readable `/dev/input/eventN` nodes are read directly for per-device keyboard capture (`LIVE · PER-DEVICE INPUT`). If they are not readable, keyboard rows show `SHARED` and fall back to the two key layouts on the shared keyboard stream; controllers still work live.
- Inside a Toolbox/container the `/dev/input` nodes are idmapped and cannot be chowned even with `sudo`. On an Endless OS host, grant access on the host or run the game on the host (`flatpak-spawn --host python3 .../hockey.py`) after adding your host user to the `input` group.
- Virtual keyboards are offered when no keyboard device can be detected (for example on non-Linux systems), so Blue and Red can still each be linked.

Dedicated LAN launchers:

```bash
# Open the hosting lobby immediately (you play RED)
python lan_host.py
python lan_host.py --port 50007

# Join a host directly (you play BLUE)
python lan_join.py 192.168.1.42
python lan_join.py 192.168.1.42:50007

# No address: opens the in-game Join screen and scans the LAN
python lan_join.py
```

Both launchers also accept `--mute`. `hockey.py` accepts `--host`, `--join HOST[:PORT]`, `--open-join`, `--local`, `--port PORT`, `--mute`.

### Desktop LAN match

1. Both computers join the same Wi-Fi / LAN.
2. Host runs `python lan_host.py` (or picks **Host LAN Game** in the menu) and waits in the lobby.
3. The host lobby displays an address such as `192.168.1.42:50007`. Press **C** or **Copy Address** to copy it. The host also picks **FIRST TO** (3 / 5 / 7 / 10 points) or **TIMED** (1:00 / 2:00 / 3:00 / 5:00; default **5:00**); the joiner receives the rules with the match state.
4. The other player runs `python lan_join.py 192.168.1.42:50007`, or opens **Join LAN Game**, clicks the discovered rink, or types the address and presses **Connect** / Enter.
5. The match starts. The host is **RED**, the joiner is **BLUE**. Each player's screen puts their own UFO and goal at the bottom.

Desktop networking notes:

- Game traffic uses TCP port **50007** (change it with `--port`). The host must allow Python through the firewall on private networks.
- Auto-discovery uses UDP broadcast on port **50008**. If a host does not appear in the Join list, typing the address still works.
- Only one challenger is accepted per host. The host chooses **first to N** (3 / 5 / 7 / 10) or **timed** (default 5:00); a timed tie ends in a draw.
- Both players can pause with **Esc** / **P**; resume with **Esc**, **P**, or **Enter**. Both players must press Rematch (or click it) after a match.
- Test two copies on one computer with `python lan_host.py` and `python lan_join.py 127.0.0.1`.

## Controls

| Action | Online / LAN (each player) | CPU mode (browser or desktop) | Local 2P (desktop or browser) |
| --- | --- | --- | --- |
| Move UFO | **A / D** or **← / →** | **A / D** or **← / →** | RED: **A / D** · BLUE: **← / →** |
| Charge gravity pulse | Hold **Space** | Hold **Space** | RED: hold **Space** · BLUE: hold **Right Shift** (or **Enter**) |
| Fire pulse | Release the charge key | Release the charge key | Release the charge key |
| Collect a buff | Touch the square with your UFO on your side, or hit it with the puck (goes to the puck's last toucher) | Same | Same |
| Touchscreen | **Slide:** drag anywhere, press hard (hold) to charge · **D-pad:** yellow ◀ ▶ move, red CHARGE (browser) | Same | Two 3-button pads: red left, blue right |
| Activate Stored buff | Click/tap your **STORED** row, or **Q** (E also works) | Click/tap your **STORED** row, or **Q** / **E** | Click/tap a **STORED** row, or **Q** (RED) / **E** (BLUE) |
| Pause / resume | **Esc** or **P** | **Esc** or **P** | **Esc** or **P** |
| Rematch / leave | **Enter** / **Esc** on the result screen | **Enter** / **Esc** | **Enter** / **Esc** |
| Mute / fullscreen | **M** / **F** (browser; also the top-right **FULLSCREEN** button or double-click the rink), **M** / **F11** (desktop) | **M** / **F** | **M** / **F** (browser), **M** / **F11** (desktop) |
| Controller (browser) | Pick under **YOUR DEVICE** on the Join/Host screen: left stick / D-pad move · **A / B / X** or trigger charge/launch · **Y** quick Stored buff (**LB** also works) | Pick under **YOUR DEVICE** on the CPU screen; same controls | — |
| Controller (Local 2P) | — | — | Left stick / D-pad move · **A / B / X** or trigger charge/launch · **Y** quick Stored buff (**LB** also works) |
| Menu navigation | Keyboard: **arrows / WASD** move, **Enter / Space** select, **Esc / Backspace** back. Controller: **D-pad / left stick** move, **A / Start** select, **B** back. | Same | Same (gamepad **Start** pauses a live match; **A** and **B** stay gameplay buttons) |

Menus work with the mouse, touch, keyboard or controller in both editions. Browser menus use standard clickable buttons with spatial focus navigation; keyboard and controller navigation give the focused button the same glow, highlight and arrow effect as mouse hover, and desktop menus highlight the selected button and support mouse hover/click. In paused/result/notice modals the same controls work (controller **A** confirms the focused button, **B** resumes/closes; **Start** pauses a live match).

In a match, the **CONTROLS** panel, the pulse-charge status line, the STORED buff prompt and the face-off overlay automatically show the controls for the current device: keyboard keys for **KEYBOARD** (or a shared keyboard in Local 2P), and **STICK / D-PAD**, **A / B / X / RT** charge/launch, a **QUICK STORED BUFF** row showing **Y** (or **LB**) and **START** pause for a controller. The controls panel's Quick Stored Buff row shows **Q** for a regular keyboard, **Q / E** for a standalone/shared-solo keyboard, and **E** for Blue's shared-keyboard slot. In browser Local 2P each side follows its own linked device; in desktop Local 2P the HUD follows whichever side has a live linked controller.

## Buffs

Buffs are small glowing **squares** that surface randomly on each player's own bottom side (near that player's goal — below their UFO in their own online point of view). At most one waiting square sits on each player's side. A waiting square stays solid for **3 seconds**, then **blinks for its last 2 seconds** before vanishing; another appears later at a random position and time.

Each player has **two buff slots**:
- **STORED** — holds one saved buff, waiting to be activated.
- **USING** — holds one active buff and its remaining time.

You can have one buff in **each** slot at the same time. Collecting a buff saves it into **STORED**; if STORED is already full (or you are disarmed), new squares are not consumed by that player, even if USING is active. **Click/tap the STORED row** on your side card, or press **Q** to quick-activate it. In every mode **Q** activates your own Stored buff; **E** also works (in Local 2P, **Q** is RED's buff and **E** is BLUE's buff). Activating moves the buff from STORED to USING, starts its **Time** from the table below, and replaces any buff already in USING. Both slots reset at the next face-off. On a controller, **Y** is the Quick Stored-buff button (**LB** also works). In Local 2P when one side is on a controller, the keyboard player owns the keyboard: **Q** and **E** both quick-activate their own Stored buff.

There are **two ways to collect a square**:

1. **With your UFO** — touch a square on your own bottom side with your deflector, as before.
2. **With the puck** — the puck can touch **any** waiting square (on either side). The buff goes to **the player who touched the puck most recently**: whoever's UFO hit the puck, or whose gravity pulse connected with it, last. For example, if Blue hits the puck, the puck's arc and claim are blue; as soon as Red hits it, they switch to red. A small red or blue arc around the puck always shows the current claim.
   - If nobody has touched the puck since the serve, the square goes to the player whose side it spawned on.
   - The claim resets on every serve/face-off. The square's side then starts its normal respawn delay for the next buff, even if the other player received the buff.
   - A puck-collected buff is **Stored** for the last toucher; it does not move to **Using** until that player clicks/taps the STORED row or presses Q/E.

| Buff | Colour & icon | Interval (spawn delay) | Time (effect) | Effect |
| --- | --- | --- | --- | --- |
| **Fast** | Green, lightning bolt | 10 s | 20 s | Your UFO deflector moves **1.55× faster**. Charging still slows you. |
| **Tiny** (Tini) | Purple, inward arrows / small cube | 20 s | 10 s | Your **opponent's** UFO deflector shrinks to **64%** size, reducing their blocking and hitting reach. |
| **Big** | Orange, plus sign | 15 s | 20 s | Your UFO deflector grows to **138%** size, increasing your blocking and hitting reach. |
| **Field** | Blue, shield | 30 s | 10 s | A glowing **force field** appears in front of **your own goal** and bounces the puck away for 10 seconds. It spans the current goal width (including a Long-widened goal). |
| **Disarm** | Red, bold X | 45 s | 10 s | The **opposing player cannot obtain buffs** — their UFO cannot pick up waiting squares, and puck-collected buffs claimed by them are blocked while Disarm is active. An active Antidote ignores Disarm. |
| **Long** | Yellow, goal posts with outward arrows | 35 s | 10 s | The **opposing player's goal** becomes **1.5× wider** — from 176 px to 264 px — making it much easier for you to score. The widened goal frame glows yellow and its posts move outward. |
| **Slow** | Pink, hourglass | 30 s | 10 s | The **opposing player moves 2× slower** (50% speed). Fast and Slow combine multiplicatively while both are active. |
| **Stick** | Brown, glue droplet | 60 s | 10 s | The **puck sticks anywhere on your UFO** (on contact) while active. Press **SPACE / A / B / X / RT** to launch it toward the opponent's goal; the aim follows the contact point on your UFO. If the effect expires (or you replace it), the puck is released. |
| **Antidote** | Teal, medical plus in a ring | 30 s | 15 s | **Blocks all debuffs for 15 s:** rival **Tini** does not shrink you, rival **Slow** does not slow you, rival **Disarm** does not stop you collecting buffs, rival **Long** does not widen your goal, and **Fog** is kept out of your view. It does **not** defuse black bombs. Because USING holds only one buff, activating Antidote replaces your current USING buff and ends when you activate another one. |

- **Spawning:** each side has at most one waiting square. When a square is collected or expires, the side picks its next buff kind at random (never the same kind twice in a row) and waits that kind's **Interval** before the next square appears. The very first square of each round also uses its kind's Interval. Stick uses a 60 s spawn delay and Antidote uses a 30 s spawn delay.
- **Long mapping:** if RED has Long active, the bottom (BLUE) goal is widened because that is the goal RED attacks; if BLUE has Long active, the top (RED) goal is widened. If both have Long active, both goals are widened. When Long expires, that goal returns to normal width. A defender holding **Antidote** ignores the rival's Long, so their goal stays at normal width.
- **Antidote mapping:** all rival debuffs are suppressed immediately while Antidote is in USING, and resume if the debuff is still active when Antidote ends. **Black bombs are not debuffs for Antidote** — touching your own skull square still explodes even with Antidote active.
- **Field mapping:** if RED has Field active, the top (RED) goal is protected; if BLUE has Field active, the bottom (BLUE) goal is protected. Both can be protected at once. The barrier bounces the puck back into play instead of letting it score.
- Big and a rival's Tini combine multiplicatively (for example, Big while shrunk is `1.38 × 0.64 ≈ 0.88×` normal size). Fast and Slow also combine multiplicatively.
- Waiting squares disappear when a goal is scored. Saved and active buffs stay through the goal pause and reset when the next face-off countdown starts; rematches reset them too.
- Your side card shows both slots: **USING** (colour badge, name and remaining seconds, or a rival-effect/empty label) and **STORED** (highlighted row with **CLICK / Q** when a buff is saved, otherwise **EMPTY**). Auras around the UFOs show what is active: green streaks (Fast), an orange ring (Big), purple orbit sparks (Tini active), blue shield rings (Field), a red X (Disarm), golden outward arrows (Long), pink hourglass rings on the holder, a pink dashed ring on a slowed rival, brown sticky blobs with a dashed ring for Stick (the puck is linked to the UFO by a brown dotted tether), and a teal dashed protective ring with orbiting plus signs for Antidote. When Antidote blocks a rival debuff, that debuff's aura is not drawn on you. **Your UFO blinks during the final 3 seconds of any active buff.** When your USING slot is empty, rival Tini or Slow shows as **SHRUNK BY RIVAL TINI** / **SLOWED BY RIVAL SLOW**, and Disarm shows as **DISARMED**.
- Goal posts, bumpers, pockets and scoring all use the current goal width, so a shot through the widened corner counts as a goal.
- In both online editions the host runs the physics, including buff/debuff spawns, pickups, saved-buff activation, black-bomb explosions, last-toucher tracking, goal width, match format and timers; the joiner receives the state in every snapshot, so both screens show the same squares, buffs, debuffs, black UFOs, clock and scores.

### Black bombs

Black bombs are hazards drawn as **black squares with a red rim and a white skull**. **Antidote does not defuse them** — they are bombs, not debuffs.

- Each player's side gets a black bomb square **every 40 seconds of play** (first at 40 s). The timers pause whenever the match is paused and carry across rounds within the same match; a rematch resets them to 40 s.
- A black bomb stays on the field for **5 seconds** (solid for 3 s, blinking for the last 2 s), then disappears.
- Only that side's own UFO can trigger its black bomb. The puck and the opponent's UFO do not set it off.
- Touching your black bomb plays a sudden **explosion** sound and triggers a short cinematic sequence:
  1. **Gray cloud reveal (2 s):** a dense gray smoke cloud covers your UFO and thins out over 2 seconds, revealing the **blackened** (charred, dimmed) saucer. Gameplay, buffs and the timed clock freeze during the sequence.
  2. **Buffer (1 s):** a cloud-free one-second pause with the blackened UFO visible and no score change yet.
  3. **Round result:** the opponent is awarded the point, the normal **GOAL!** overlay/sound and goal pause play, then the next face-off countdown starts.
- A blackened UFO stays black through the explosion cloud, buffer and goal pause, then returns to its normal colours at the **next face-off/countdown** for the new round (it still moves and charges normally while black). Rematch or a new match also starts with normal colours.
- Triggering a black bomb on match point gives the opponent the winning goal after the buffer and goal pause, ending the match.
- **Antidote does not protect against black bombs:** the explosion and lost round still happen while Antidote is active.
- In online play the host resolves debuff spawns, collisions and the 3-second explosion sequence, and syncs `debuffs_field`, `black_ufo`, `explode_team` (with `phase: "explode"` and `timer`) to the joiner.

### Fog debuff

A dark **fog bank** rolls over the arena every **50 seconds of play** (first at 50 s) and lasts **5 seconds**, drifting across the rink and making the puck and UFOs harder to see. The fog timer runs only during play, pauses with the match, carries across rounds within the same match, and resets to 50 s on a rematch. Online snapshots include `fog_time` so both screens show the same fog.

- **Antidote blocks Fog** for its holder (15 s): in single-player/online views the fog overlay is hidden while your Antidote is active; in Local 2P only the protected player's half stays clear. If Antidote ends while the 5-second fog is still active, the fog reappears.

## Rules and tips

- **Online POV (desktop LAN and browser rooms):** the host (RED) and joiner (BLUE) both see their own UFO and goal at the bottom of the screen, and their opponent at the top. In local 2-player mode on a shared screen, RED is at the top and BLUE is at the bottom. CPU mode in both editions puts you on BLUE at the bottom and the CPU on RED at the top.
- UFO deflectors slide horizontally along their lane, one in each half. They hit the puck like a normal air-hockey mallet.
- Hold the charge key (or touch **CHARGE**) to build energy. You move at about half speed while charging.
- Release to fire a **gravity pulse**: a nearby puck in front of your UFO is blasted toward your opponent. A longer hold gives more reach (`100` to `138` pixels) and a harder shot (`~760` to `1280` px/s). A quick tap still fires a weak pulse.
- Your UFO also lunges forward slightly when you release a pulse.
- The puck is served toward the player who conceded the last goal. In online play, both players attack the goal at the top of their own view.
- A puck that almost stops is relaunched automatically toward the centre, so rounds never stall.
- The charge ring around your UFO and the meter in your side card show the current charge. **FULL CHARGE · RELEASE!** means it is maxed.

## Files

| File | Purpose |
| --- | --- |
| `hockey.py` | Desktop game: simulation, rendering, menus, LAN transport, solo CPU rival (Easy/Normal/Hard) and pygame entry point. |
| `lan_host.py` / `lan_join.py` | Desktop LAN launchers (hosting lobby / direct join or Join screen). |
| `web_server.py` | Browser edition server: static files, `/api/info`, WebSocket room relay (standard library only). |
| `web/index.html`, `web/style.css` | Browser shell, menus, lobbies, modals and touch-control styling. |
| `web/js/engine.js` | Browser rules simulation (port of the desktop GameState, including UFOs and buffs). |
| `web/js/render.js`, `web/js/view.js` | Canvas 2D rink/HUD/UFO/buff rendering and match presentation effects. |
| `web/js/app.js`, `web/js/net.js`, `web/js/ai.js`, `web/js/audio.js` | Screens, keyboard/touch input (slide + D-pad auto-detect), rooms, CPU rival and Web Audio synthesis. |
| `tests/test_*.py`, `tests/run_tests.py` | Desktop engine regression tests (headless pygame) and runner for the desktop + browser suites. |
| `web/tests/test_*.mjs`, `web/tests/run_all.mjs` | Browser rules-engine regression tests (Node 18+, no dependencies). |
| `web/tests/ai_balance.mjs` | Deterministic 14-match CPU difficulty check (Easy 3/14, Normal 7/14, Hard 12/14). |
| `requirements.txt` | Desktop Python dependency (`pygame-ce`). The browser server needs no packages. |

## Troubleshooting

**Desktop**

- **"Connection refused"** — the host is not in the hosting lobby yet, or the address/port is wrong.
- **"Host unreachable" / timed out** — check that both devices are on the same network and that the host firewall allows Python (TCP 50007, plus UDP 50008 for discovery).
- **"Port 50007 is already in use"** — close the other host or start with `python lan_host.py --port 50008` (the join screen lists the actual port automatically).
- **No sound** — the game still runs; check your system output or press **M** to toggle mute.

**Browser**

- **"Could not reach the room server"** — run `python web_server.py` and open the game through `http://…:8080/`, not by opening `web/index.html` as a file.
- **Link on another device does not open** — both devices must be on the same Wi-Fi/LAN, the host firewall must allow Python on port 8080, and you should use the printed **Network** URL (not `127.0.0.1`) or the room code on the Join screen.
- **"No room with that code"** — room codes expire when the host cancels or leaves; generate a fresh room and code.
- **Clipboard copy is blocked** — on plain HTTP LAN addresses browsers may restrict the Clipboard API; the game falls back to selecting/copying the text. You can always read the room code and share link on screen.
- **No touch buttons visible** — touch controls appear automatically on coarse-pointer devices, or add `?touch=1` to the URL. Add `?touch=0` to hide them on a touch laptop.
- **No sound** — browsers only allow audio after the first click or tap; click once in the page, or press **M** / the SOUND button.
