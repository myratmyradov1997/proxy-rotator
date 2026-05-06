"""
Proxy Rotator — ротация IP через Shadowsocks прокси из Clash YML конфига.

Запускает отдельный mihomo на портах 17890 (HTTP) / 19090 (API),
не мешая основному ClashX VPN.

Использование:
    from proxy_rotator import ProxyRotator

    rotator = ProxyRotator("/path/to/proxies.yml")
    rotator.start()

    # Каждый вызов идёт через новый IP
    resp = rotator.get("https://httpbin.org/ip")
    resp = rotator.post("https://api.example.com/data", json={"key": "val"})

    rotator.stop()

    # Или как контекстный менеджер:
    with ProxyRotator("/path/to/proxies.yml") as r:
        r.get("https://httpbin.org/ip")
"""

import json
import os
import random
import signal
import subprocess
import tempfile
import time

import requests
import yaml


DEFAULT_MIHOMO_BIN = "/Applications/Clash Verge 2.app/Contents/MacOS/verge-mihomo"
PROXY_PORT = 17890
API_PORT = 19090
API_BASE = f"http://127.0.0.1:{API_PORT}"
PROXY_URL = f"http://127.0.0.1:{PROXY_PORT}"

ROTATION_GROUP = "rotate"


def _resolve_mihomo_bin(mihomo_bin: str | None) -> str:
    """Resolve mihomo binary path from parameter, env var, or default."""
    if mihomo_bin:
        return os.path.expanduser(mihomo_bin)
    env_bin = os.environ.get("MIHOMO_BIN")
    if env_bin:
        return os.path.expanduser(env_bin)
    return DEFAULT_MIHOMO_BIN


class ProxyRotator:
    def __init__(
        self,
        yml_path: str,
        proxy_port: int = PROXY_PORT,
        api_port: int = API_PORT,
        mihomo_bin: str | None = None,
    ):
        self.yml_path = os.path.expanduser(yml_path)
        self.proxy_port = proxy_port
        self.api_port = api_port
        self.mihomo_bin = _resolve_mihomo_bin(mihomo_bin)
        self.api_base = f"http://127.0.0.1:{api_port}"
        self.proxy_url = f"http://127.0.0.1:{proxy_port}"
        self._process = None
        self._config_dir = None
        self._proxy_names = []

    def _parse_proxies(self) -> list[dict]:
        """Парсит прокси из Clash YML."""
        with open(self.yml_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        proxies = [p for p in data.get("proxies", []) if p.get("type") != "direct"]
        return proxies

    def _generate_config(self, proxies: list[dict]) -> str:
        """Генерирует минимальный mihomo конфиг с round-robin."""
        self._proxy_names = [p["name"] for p in proxies]

        config = {
            "mixed-port": self.proxy_port,
            "external-controller": f"127.0.0.1:{self.api_port}",
            "mode": "rule",
            "log-level": "warning",
            "proxies": proxies,
            "proxy-groups": [
                {
                    "name": ROTATION_GROUP,
                    "type": "select",
                    "proxies": self._proxy_names,
                }
            ],
            "rules": [
                f"MATCH,{ROTATION_GROUP}",
            ],
        }

        self._config_dir = tempfile.mkdtemp(prefix="proxy-rotator-")
        config_path = os.path.join(self._config_dir, "config.yaml")
        with open(config_path, "w", encoding="utf-8") as f:
            yaml.dump(config, f, allow_unicode=True, default_flow_style=False)

        return config_path

    def start(self):
        """Парсит конфиг, запускает mihomo, ждёт готовности."""
        proxies = self._parse_proxies()
        if not proxies:
            raise RuntimeError("Не найдено прокси в YML файле")

        config_path = self._generate_config(proxies)
        print(f"Найдено {len(proxies)} прокси, запускаю mihomo...")
        print(f"  HTTP прокси: {self.proxy_url}")
        print(f"  API: {self.api_base}")

        self._process = subprocess.Popen(
            [self.mihomo_bin, "-f", config_path, "-d", self._config_dir],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )

        # Ждём готовности API (макс 10 сек)
        for i in range(20):
            try:
                r = requests.get(f"{self.api_base}/proxies", timeout=1)
                if r.status_code == 200:
                    print(f"Mihomo запущен (PID {self._process.pid})")
                    return
            except requests.ConnectionError:
                pass
            time.sleep(0.5)

        raise RuntimeError("Mihomo не запустился за 10 секунд")

    def stop(self):
        """Останавливает mihomo."""
        if self._process:
            self._process.send_signal(signal.SIGTERM)
            self._process.wait(timeout=5)
            self._process = None
            print("Mihomo остановлен")

    def rotate(self):
        """Переключает на случайный прокси через API."""
        if not self._proxy_names:
            return
        choice = random.choice(self._proxy_names)
        requests.put(
            f"{self.api_base}/proxies/{ROTATION_GROUP}",
            json={"name": choice},
            timeout=2,
        )
        return choice

    def get_current_ip(self) -> str:
        """Проверяет текущий внешний IP через прокси."""
        r = requests.get(
            "https://httpbin.org/ip",
            proxies={"http": self.proxy_url, "https": self.proxy_url},
            timeout=10,
        )
        return r.json().get("origin", "unknown")

    def get(self, url: str, **kwargs) -> requests.Response:
        """GET запрос через случайный прокси."""
        self.rotate()
        kwargs.setdefault("proxies", {"http": self.proxy_url, "https": self.proxy_url})
        return requests.get(url, **kwargs)

    def post(self, url: str, **kwargs) -> requests.Response:
        """POST запрос через случайный прокси."""
        self.rotate()
        kwargs.setdefault("proxies", {"http": self.proxy_url, "https": self.proxy_url})
        return requests.post(url, **kwargs)

    def session(self) -> requests.Session:
        """Возвращает requests.Session с прокси (без авто-ротации)."""
        s = requests.Session()
        s.proxies = {"http": self.proxy_url, "https": self.proxy_url}
        return s

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *args):
        self.stop()


# --- CLI: быстрая проверка ---
if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        yml = sys.argv[1]
    else:
        env_yml = os.environ.get("PROXIES_YML")
        if env_yml:
            yml = env_yml
        else:
            print("Usage: python proxy_rotator.py <path/to/proxies.yml>")
            print("   or: PROXIES_YML=/path/to/proxies.yml python proxy_rotator.py")
            sys.exit(1)

    with ProxyRotator(yml) as r:
        print("\nПроверяю ротацию IP (5 запросов):\n")
        for i in range(5):
            proxy_name = r.rotate()
            try:
                ip = r.get_current_ip()
                print(f"  [{i+1}] {proxy_name} → IP: {ip}")
            except Exception as e:
                print(f"  [{i+1}] {proxy_name} → Ошибка: {e}")
