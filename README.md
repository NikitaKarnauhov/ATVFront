# ATVFront

Android TV and Yamaha MusicCast frontend — control your TV and receiver from a single window.

## Features

- **ADB over network** — discover Android TV devices, connect, and forward keyboard/gamepad input
- **Yamaha MusicCast** — discover receivers, switch HDMI inputs automatically when the window is maximized/fullscreen
- **Keyboard forwarding** — arrow keys, enter, back, home, volume, media controls
- **Gamepad forwarding** — Xbox/PS controllers via pygame, plug-and-play with hotplug support
- **Background image** — customizable via `background.png`
- **Log display** — scrolling log with configurable font, no scrollbars

## Requirements (Fedora 43)

```bash
dnf install python3-pyside6 python3-pyyaml python3-pygame python3-zeroconf python3-platformdirs
```

All remaining dependencies are vendored in `_vendor/`.

## Running

```bash
python3 main.py
```

### Command-line options

| Flag | Description |
|------|-------------|
| `--pair` | Reserved (not used in ADB mode) |

## Configuration

Config is stored at `~/.config/ATVFront/config.yaml`. Font family, size, and weight are configurable. Device hosts are saved automatically on first connection.

## How it works

1. **Discovery** — finds ADB devices via mDNS (`_adb._tcp`) and MusicCast receivers via SSDP
2. **Connecting** — ADB connection via `ppadb` (vendored), MusicCast via HTTP REST API
3. **Input forwarding** — keyboard events captured via Qt event filter, gamepad via pygame joystick events
4. **Input switching** — when the window is maximized or fullscreen, MusicCast switches to `hdmi2`; when restored, back to `hdmi1`

## License

MIT

---

*Generated with DeepSeek model*
