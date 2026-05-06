#!/usr/bin/env python3
"""
Запускает любой Python-скрипт с автоматической ротацией прокси.

Устанавливает переменные окружения HTTP_PROXY/HTTPS_PROXY,
чтобы любой requests/urllib запрос шёл через mihomo с ротацией.

Использование:
    python run_with_proxy.py /path/to/your_script.py [args...]
    python run_with_proxy.py --yml /path/to/proxies.yml /path/to/script.py
"""

import os
import signal
import subprocess
import sys

from proxy_rotator import ProxyRotator


def main():
    args = sys.argv[1:]
    yml_path = os.environ.get("PROXIES_YML")
    mihomo_bin = os.environ.get("MIHOMO_BIN")

    # Парсим --yml и --mihomo флаги
    if "--yml" in args:
        idx = args.index("--yml")
        yml_path = args[idx + 1]
        args = args[:idx] + args[idx + 2:]

    if "--mihomo" in args:
        idx = args.index("--mihomo")
        mihomo_bin = args[idx + 1]
        args = args[:idx] + args[idx + 2:]

    if not yml_path:
        print("Error: path to proxies.yml is required.")
        print("Usage: python run_with_proxy.py --yml /path/to/proxies.yml script.py [args...]")
        print("   or: PROXIES_YML=/path/to/proxies.yml python run_with_proxy.py script.py [args...]")
        sys.exit(1)

    if not args:
        print("Usage: python run_with_proxy.py --yml /path/to/proxies.yml script.py [args...]")
        sys.exit(1)

    script_path = args[0]
    script_args = args[1:]

    rotator = ProxyRotator(yml_path, mihomo_bin=mihomo_bin)
    rotator.start()

    # Устанавливаем прокси в окружение для дочернего процесса
    env = os.environ.copy()
    env["HTTP_PROXY"] = rotator.proxy_url
    env["HTTPS_PROXY"] = rotator.proxy_url
    env["http_proxy"] = rotator.proxy_url
    env["https_proxy"] = rotator.proxy_url

    print(f"\nЗапускаю: {script_path} через прокси {rotator.proxy_url}\n")

    try:
        proc = subprocess.run(
            [sys.executable, script_path] + script_args,
            env=env,
        )
        sys.exit(proc.returncode)
    except KeyboardInterrupt:
        pass
    finally:
        rotator.stop()


if __name__ == "__main__":
    main()
