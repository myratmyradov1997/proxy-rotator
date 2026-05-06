# Proxy Rotator

Automatic IP rotation for Python HTTP requests through Shadowsocks/Clash proxies. Each request goes out via a different IP — perfect for bypassing rate limits, IP-based throttling, or geo-restrictions.

> **Real-world example:** The included `tts_api.py` demonstrates how to generate speech via [ttsmp3.com](https://ttsmp3.com) without hitting their per-IP request limits. By rotating IPs between requests, the limit effectively disappears.

---

## Table of Contents

- [Features](#features)
- [How It Works](#how-it-works)
- [Requirements](#requirements)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [Usage](#usage)
  - [Method 1: Context Manager (Recommended)](#method-1-context-manager-recommended)
  - [Method 2: Manual Control](#method-2-manual-control)
  - [Method 3: CLI Wrapper (No Code Changes)](#method-3-cli-wrapper-no-code-changes)
  - [Method 4: Lazy Initialization](#method-4-lazy-initialization)
- [API Reference](#api-reference)
- [Proxy Configuration](#proxy-configuration)
- [Ports](#ports)
- [Environment Variables](#environment-variables)
- [Troubleshooting](#troubleshooting)
- [License](#license)

---

## Features

- **Per-request IP rotation** — every `get()` / `post()` call uses a random proxy
- **Shadowsocks / Clash / Mihomo compatible** — supports `ss`, `vmess`, `trojan`, `vless`, and more
- **Context manager support** — automatic start/stop lifecycle
- **CLI wrapper** — run any Python script through rotating proxies without code changes
- **Non-intrusive** — runs on separate ports, works alongside your main VPN client
- **Pure Python** — no external proxy client required (uses embedded mihomo binary)

---

## How It Works

1. You provide a Clash-compatible YAML file with a list of proxies.
2. `ProxyRotator` spins up a local [mihomo](https://github.com/MetaCubeX/mihomo) instance on custom ports.
3. Before each HTTP request, it switches mihomo to a random proxy from your list.
4. Your request goes through the local HTTP proxy, which tunnels it through the selected Shadowsocks node.

---

## Requirements

- **macOS** with **Clash Verge 2** installed (provides the `verge-mihomo` binary)
  - Alternatively, provide your own `mihomo` binary via `--mihomo` or `MIHOMO_BIN` env var
- **Python 3.10+**
- Dependencies: `pyyaml`, `requests`

Install dependencies:

```bash
pip install pyyaml requests
```

---

## Installation

```bash
git clone https://github.com/myratmyradov1997/proxy-rotator.git
cd proxy-rotator
```

Copy the example proxy config and fill in your real proxies:

```bash
cp example_proxies.yml proxies.yml
# Edit proxies.yml with your proxy list
```

> **⚠️ Security warning:** `proxies.yml` contains credentials. It is listed in `.gitignore` and must **never** be committed to GitHub.

---

## Quick Start

### 1. Test rotation

```bash
# Pass the proxy file as an argument
python proxy_rotator.py proxies.yml

# Or use an environment variable
PROXIES_YML=proxies.yml python proxy_rotator.py
```

Expected output:

```
Найдено 50 прокси, запускаю mihomo...
  HTTP прокси: http://127.0.0.1:17890
  API: http://127.0.0.1:19090
Mihomo запущен (PID 12345)

Проверяю ротацию IP (5 запросов):

  [1] proxy-1 → IP: 104.28.155.181
  [2] proxy-2 → IP: 185.94.29.156
  ...
```

### 2. Run the TTS example

```bash
PROXIES_YML=proxies.yml python tts_api.py
```

---

## Usage

### Method 1: Context Manager (Recommended)

Guarantees a new IP for every request and clean shutdown.

```python
from proxy_rotator import ProxyRotator

with ProxyRotator("/path/to/proxies.yml") as r:
    # GET request — new IP
    resp1 = r.get("https://httpbin.org/ip")
    print(resp1.json())

    # POST request — another new IP
    resp2 = r.post("https://api.example.com/data", json={"key": "value"})

    # Check current external IP
    print(r.get_current_ip())
```

### Method 2: Manual Control

When you need full lifecycle control.

```python
from proxy_rotator import ProxyRotator

r = ProxyRotator("/path/to/proxies.yml")
r.start()

try:
    for i in range(100):
        resp = r.get("https://httpbin.org/ip")
        print(f"Request {i+1}: {resp.json()['origin']}")
finally:
    r.stop()
```

### Method 3: CLI Wrapper (No Code Changes)

Runs any Python script with proxy environment variables set. Note: this sets the proxy **once** at startup; per-request rotation requires Method 1 or 2.

```bash
python run_with_proxy.py --yml /path/to/proxies.yml /path/to/your_script.py arg1 arg2

# Custom mihomo binary
python run_with_proxy.py --yml proxies.yml --mihomo /usr/local/bin/mihomo script.py
```

### Method 4: Lazy Initialization

Rotator is created on first request and lives until program exit.

```python
from proxy_rotator import ProxyRotator

_rotator = None

def get_rotator():
    global _rotator
    if _rotator is None:
        _rotator = ProxyRotator("/path/to/proxies.yml")
        _rotator.start()
    return _rotator

def my_api_call(data):
    r = get_rotator()
    return r.post("https://api.example.com/endpoint", json=data)

# At the end of your program:
if _rotator:
    _rotator.stop()
```

---

## API Reference

### `ProxyRotator(yml_path, proxy_port=17890, api_port=19090, mihomo_bin=None)`

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `yml_path` | `str` | — | Path to Clash/Mihomo YAML proxy list |
| `proxy_port` | `int` | `17890` | Local HTTP proxy port |
| `api_port` | `int` | `19090` | Local Mihomo API port |
| `mihomo_bin` | `str \| None` | `None` | Path to mihomo binary. Falls back to `MIHOMO_BIN` env var, then default macOS path |

| Method | Returns | Description |
|--------|---------|-------------|
| `start()` | `None` | Parses config, launches mihomo, waits for readiness |
| `stop()` | `None` | Terminates mihomo process |
| `rotate()` | `str \| None` | Switches to a random proxy, returns its name |
| `get(url, **kwargs)` | `Response` | `requests.get()` with auto-rotation |
| `post(url, **kwargs)` | `Response` | `requests.post()` with auto-rotation |
| `get_current_ip()` | `str` | Returns current external IP via httpbin.org |
| `session()` | `Session` | Returns a `requests.Session` with proxy set (no auto-rotation) |

All `**kwargs` are passed directly to `requests.get()` / `requests.post()`:

```python
r.post(url, json={...}, headers={...}, timeout=30)
r.get(url, params={"q": "test"})
```

---

## Proxy Configuration

Your `proxies.yml` must be a valid Clash/Mihomo configuration with a `proxies:` list:

```yaml
proxies:
  - name: "proxy-1"
    type: ss
    server: 1.2.3.4
    port: 8388
    cipher: aes-256-gcm
    password: "your-password"

  - name: "proxy-2"
    type: ss
    server: 5.6.7.8
    port: 8388
    cipher: aes-256-gcm
    password: "your-password"
```

Supported proxy types: `ss`, `vmess`, `trojan`, `vless`, and any other type supported by [mihomo](https://github.com/MetaCubeX/mihomo).

See `example_proxies.yml` for a full template.

---

## Ports

| Port | Purpose | Note |
|------|---------|------|
| 7890 | Main ClashX VPN | **Do not touch** |
| 9090 | Main ClashX API | **Do not touch** |
| **17890** | Proxy Rotator HTTP proxy | Configurable |
| **19090** | Proxy Rotator API | Configurable |

The rotator runs in parallel with your main VPN and does not interfere with it.

---

## Environment Variables

| Variable | Purpose | Example |
|----------|---------|---------|
| `PROXIES_YML` | Default path to proxy list | `/Users/me/proxies.yml` |
| `MIHOMO_BIN` | Path to mihomo binary | `/Applications/Clash Verge 2.app/Contents/MacOS/verge-mihomo` |

---

## Troubleshooting

### "Mihomo failed to start within 10 seconds"

- Check that port 17890 is free: `lsof -i :17890`
- Verify mihomo binary exists at the expected path
- Provide the correct path via `--mihomo` or `MIHOMO_BIN`

### Proxy timeout / request fails

- Some proxies may be offline — the rotator will pick another one on the next request
- Add `timeout=10` and wrap requests in `try/except`

### Need different ports

```python
r = ProxyRotator("proxies.yml", proxy_port=18890, api_port=19190)
```

---

## License

MIT
