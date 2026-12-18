<div align="center">

# @shelly/sdk

**Everything a Shelly project can do — in TypeScript or Python.**

HTTP routes and WebSockets, a SQLite database, background jobs, settings, files on your volumes, devices, live updates and notifications — for apps that run on your [Shelly](https://github.com/ShellyStudio/shelly) home server.

[![License: MIT](https://img.shields.io/badge/license-MIT-22c55e)](LICENSE)
[![Shelly](https://img.shields.io/badge/runs%20on-Shelly-ff3b3b)](https://github.com/ShellyStudio/shelly)

</div>

## Two languages, one SDK

The server part of a project is written in TypeScript or Python. Both get the same abilities, the same permissions and the same database, so a project can even switch languages and keep its data. The page in `ui/` is plain HTML, React or Vue either way.

| | TypeScript | Python |
| --- | --- | --- |
| Entry | `src/main.ts` | `src/main.py` |
| Runs on | Node.js 22, no build step | Python 3.13 |
| Packages | `package.json` from npm, install scripts never run | `requirements.txt` from PyPI, ready-made wheels only |
| SDK | [`typescript/`](typescript) — `import { http } from "@shelly/sdk"` | [`python/`](python) — `from shelly import http` |

Projects on a Shelly server get the SDK automatically — there is nothing to install there.

## A project

```
my-project/
├── shelly.toml        what the project is and what it asks for
├── src/main.ts        or src/main.py — the server
├── package.json       or requirements.txt — packages, if any
└── ui/index.html      the page, optional
```

`shelly.toml` describes the project. The core reads it without starting your code, and every permission stays off until the owner allows it:

```toml
id = "photo-inbox"
language = "python"
name = { en = "Photo inbox", ru = "Входящие фото" }
icon = "assets/icon.svg"

[permissions]
volumes = ["tank/photos"]
network = ["api.telegram.org"]
jobs = true
notifications = true

[settings]
keepDays = { type = "number", min = 1, max = 365, default = 30 }
folder = { type = "choice", options = ["inbox", "camera"] }
token = { type = "secret" }

[ui]
framework = "react"
window = { width = 1100, height = 720 }
```

`window` lets the owner open the project in its own window of the Shelly app, with the project's icon and name and its own taskbar button, and make a shortcut to it: on the desktop and in Start on Windows, in Applications on a Mac, in the app menu on Linux. A public site of such a project is also an installable web app: Chrome and Edge offer to install it on a computer or a phone with the same name and icon. `window = true` takes 1100 × 720; sides are 320–3840 pixels.

A typo never passes silently: an unknown key or a wrong value stops the deploy with the line of the problem. Settings types are `number`, `choice`, `toggle`, `volume`, `folders` and `secret`. Projects made before `shelly.toml` describe themselves in `shelly.config.ts`; the core still reads it, and the app moves it to `shelly.toml` in one click.

## The server in TypeScript

`src/main.ts` runs on Node.js without a build step, so local imports end in `.ts` and types come in with `import type`:

```ts
import { database, http, jobs, live, notifications, settings, storage } from "@shelly/sdk";

const photos = storage.volume("tank/photos");

await database.migrate("migrations");

http.get("/photos", async () => photos.list(String(settings.folder)));

http.post("/photos/:name/seen", async request => {
	await database.run("INSERT OR REPLACE INTO seen (path, at) VALUES (?, ?)", request.params.name, Date.now());
	live.send("seen", { name: request.params.name });
	return { ok: true }
});

jobs.every("count-new", "1h", async () => {
	const files = await photos.list(String(settings.folder));
	if (files.length > 100) await notifications.send(`${files.length} photos are waiting`);
	return { count: files.length }
});
```

## The server in Python

`src/main.py` uses decorators. A handler is a plain function — it runs in a thread pool, so blocking calls are fine — or an `async def`:

```python
import time

from shelly import database, http, jobs, live, notifications, settings, storage

photos = storage.volume("tank/photos")

database.migrate("migrations")


@http.get("/photos")
def list_photos(request):
    return photos.list(settings["folder"])


@http.post("/photos/:name/seen")
def seen(request):
    database.run("INSERT OR REPLACE INTO seen (path, at) VALUES (?, ?)", request.params["name"], time.time())
    live.send("seen", {"name": request.params["name"]})
    return {"ok": True}


@jobs.every("count-new", "1h")
def count_new():
    files = photos.list(settings["folder"])
    if len(files) > 100:
        notifications.send(f"{len(files)} photos are waiting")
    return {"count": len(files)}
```

Names follow each language: `request.is_owner` and `request.raw_body` in Python, `request.isOwner` and `request.rawBody` in TypeScript. `database.transaction()` is a `with` block in Python and takes a function in TypeScript. The Python SDK uses only the standard library, so it never clashes with your packages.

## The page

The page talks to the server through `@shelly/sdk/ui`. It works the same whichever language the server uses:

```html
<script type="module">
	import { api, app, live } from "@shelly/sdk/ui";

	const photos = await api.get("/photos");
	live.on("seen", ({ name }) => app.toast(`${name} is seen`));
	document.documentElement.dataset.theme = app.theme;
</script>
```

`@shelly/sdk/react` and `@shelly/sdk/vue` add `useApi`, `useLive`, `useSocket`, `useMedia`, `useComputer` and `useAppTheme`.

## Now playing

A page that plays something tells Shelly with `app.playing`, and the island in the taskbar (Windows) or the menu bar (macOS) shows the cover, the name and the time. The player buttons in the island come back as `app.on("media")`. While a project plays, the island shows it instead of what plays on the computer.

```js
import { app } from "@shelly/sdk/ui";

const report = () => app.playing({ title: "Interstellar", subtitle: "Cinema", isPlaying: !video.paused, position: video.currentTime, duration: video.duration });
video.onplay = video.onpause = video.onseeked = report;
app.on("media", action => (action === "toggle" ? (video.paused ? video.play() : video.pause()) : undefined));
addEventListener("pagehide", () => app.playing(null));
```

## Widgets

A project can put small pages on the desktop. Each `[[widgets]]` entry in `shelly.toml` is a page from `ui/` that the owner adds in the Shelly app, drags to any place and any monitor, and resizes:

```toml
[[widgets]]
id = "now-playing"
name = { en = "Now playing", ru = "Сейчас играет" }
page = "widgets/now-playing.html"
size = { width = 320, height = 160 }
min = { width = 240, height = 120 }
max = { width = 640, height = 320 }
resizable = true
glass = { opacity = 0.4 }
```

The page is drawn by the project itself on a transparent background (keep `html` and `body` transparent and do not set `color-scheme` on the page, or the browser paints a solid backdrop behind it; follow `app.theme` instead), and talks to the server through `@shelly/sdk/ui` like any page: `api`, `live`, `app.theme`. Sides are 80–1600 pixels. Without `min` and `max` a widget shrinks to half and grows to double its size; `resizable = false` keeps it fixed. `glass = true` puts the widget on frosted glass: Shelly blurs whatever is behind the window and tints it with the app theme, half transparent by default; `glass = { opacity = 0.4 }` sets how much of the tint covers the blur, from 0 (only blur) to 1 (solid). With glass the page keeps its own background transparent and draws only its content. Windows and macOS blur natively; on Linux the tint is solid. A project can have up to ten widgets. With `[ui] framework`, every widget page is built next to `index.html`.

## Own window and its title bar

`[ui] window` lets the owner open the project in its own window of the Shelly app. With `titlebar = false` the window has no system title bar, and the page draws its own:

```toml
[ui]
window = { width = 1100, height = 720, titlebar = false }
```

```html
<header data-shelly-drag class="titlebar">
	<span>Notes</span>
	<button onclick="app.window.minimize()">–</button>
	<button onclick="app.window.toggleMaximize()">□</button>
	<button onclick="app.window.close()">×</button>
</header>
```

Any element with `data-shelly-drag` moves the window, and a double click on it maximizes the window; buttons, links, fields and anything inside `data-shelly-no-drag` stay clickable. `app.window.titlebar` is `false` only in such a window, so the same page can hide its title bar in a browser or in Shelly. On macOS the system buttons stay at the top left over the page, so on Windows and Linux the page draws minimize, maximize and close itself, and on macOS it leaves `app.window.inset` pixels free at the left of its bar (also in the CSS variable `--shelly-titlebar-inset`) and hides its own buttons. `app.window.isMaximized` and `app.on("maximize")` follow the window state.

## This computer

A page opened in the Shelly app — a widget, the project's own window or the Interface tab — can see the computer it is open on. The project asks for the parts it needs, and the owner allows each one on the Permissions tab:

```toml
[permissions]
computer = ["system", "cpu", "memory", "disks", "network", "battery", "media"]
```

```js
import { app } from "@shelly/sdk/ui";

app.on("computer", ({ cpu, memory, network }) => {
	load.textContent = `${Math.round(cpu.usage)}%`;
	used.value = memory.used / memory.total;
	speed.textContent = `${Math.round(network.received / 1024)} KB/s`;
});
```

While at least one handler listens and the window is visible, the app reads the computer every 1.5 seconds and passes only the allowed parts; `app.computer.cpu` and the others keep the last data, and `app.computer.parts` lists the allowed parts. `system` is `{ name, os, uptime }`; `cpu` is `{ usage, cores, frequency, brand }` with the load in percent overall and per core; `memory` is `{ total, used, swapTotal, swapUsed }` and `disks` is `[{ name, mount, total, free, isRemovable }]` in bytes; `network` is `{ received, sent }` in bytes per second; `battery` is `{ level, isCharging, secondsLeft }` or `null` without a battery; `media` is `{ playing, volume }` with what plays on the computer and the volume `{ level, isMuted }` — on Windows for now. The data stays on that computer and reaches the server only if the page sends it. In a browser outside Shelly nothing comes.

## What is inside

| Module | What it does | In `[permissions]` |
| --- | --- | --- |
| `settings`, `project` | The current settings and the project id, version and address | — |
| `http` | `get` / `post` / `put` / `delete` routes, `socket`, `error`, `file` and `respond` with cookies | — |
| `database` | The project's own SQLite: `all`, `get`, `run`, `transaction`, `migrate` | — |
| `store` | A small key-value store for flags and counters | — |
| `password` | Hash and check passwords (scrypt) | — |
| `storage.volume` | List, read, write, move, remove and watch files on a ZFS volume | `volumes = [name]` |
| `storage.remote` | The same for an S3-compatible storage connected to the server | `remotes = [name]` |
| `jobs` | Run code `every` 15m, 1h or 1d, or on a `cron` schedule | `jobs = true` |
| `notifications` | Send a notification to the Shelly app | `notifications = true` |
| `devices` | Play, pause, seek and set the volume on a TV, Chromecast or speaker | `devices = [name]` |
| `gpu` | The server's graphics cards: `cards`, `upscale` a photo or a video 2 to 4 times, a video in pieces over several cards, `transcode` a video to H.264, HEVC or AV1, `transcribe` speech to text and SRT or VTT subtitles (Whisper), `embed` texts and pictures into vectors for search by meaning (SigLIP 2, many languages) and `similarity` to compare them, `chat` with a language model the owner installed (Ollama, word by word through `onToken`) and `models` to list them, `run` any tool from a Docker image in its own container with the card and the volumes it names (no network, output line by line through `onOutput`), with a queue per card and progress | `gpu = true` |
| `live` | Push fresh data to every open page of the project | — |
| `app.computer` (page) | The processor, memory, disks, network, battery and what plays on the computer the page is open on | `computer = [part]` |
| `server` | React to disk and pool events | — |
| `log` | Lines in the project's log | — |
| outside requests | Any HTTP client in either language; every other address stays closed | `network = [host]` |

The full TypeScript signatures are in [`typescript/index.d.ts`](typescript/index.d.ts). The Shelly editor shows the same documentation next to your code, with Python signatures and examples in Python projects, checks Python with Ruff and formats both languages.

## In your own editor

For TypeScript completions and type checks outside Shelly:

```sh
npm install --save-dev github:ShellyStudio/shelly-sdk
```

For Python, point your editor at the `python/` folder of this repository, for example `"python.analysis.extraPaths": ["path/to/shelly-sdk/python"]` in VS Code.

## License

[MIT](LICENSE)