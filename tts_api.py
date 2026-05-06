"""
TTS API — генерация речи через ttsmp3.com (AI голос alloy, скорость 1.25x)
С ротацией IP через Shadowsocks прокси.

Два режима:
  1. Генерация + воспроизведение
  2. Генерация + сохранение в файл
"""

import os
import subprocess
import sys
import tempfile

import requests

# Добавляем папку proxy-rotator в путь
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from proxy_rotator import ProxyRotator

API_URL = "https://ttsmp3.com/makemp3_ai.php"
VOICE = "alloy"
SPEED = "1.25"

# Путь к файлу прокси (через env var или рядом со скриптом)
PROXIES_YML = os.environ.get("PROXIES_YML") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "proxies.yml"
)

# Глобальный ротатор (инициализируется при первом вызове)
_rotator: ProxyRotator | None = None


def _get_rotator() -> ProxyRotator:
    """Ленивая инициализация ротатора прокси."""
    global _rotator
    if _rotator is None:
        if not os.path.exists(PROXIES_YML):
            raise FileNotFoundError(
                f"Proxies file not found: {PROXIES_YML}\n"
                "Set PROXIES_YML environment variable or create proxies.yml next to the script."
            )
        _rotator = ProxyRotator(PROXIES_YML)
        _rotator.start()
    return _rotator


def generate_speech(text: str) -> bytes | None:
    """Генерирует речь и возвращает MP3 данные. Каждый запрос — новый IP."""
    r = _get_rotator()

    resp = r.post(API_URL, data={
        "msg": text,
        "lang": VOICE,
        "speed": SPEED,
        "source": "ttsmp3",
        "instruction": "",
    })
    resp.raise_for_status()
    result = resp.json()

    if result.get("Error") != 0:
        print(f"Ошибка API: {result}")
        return None

    mp3_url = result["URL"]
    print(f"MP3: {mp3_url}")

    audio = r.get(mp3_url)
    audio.raise_for_status()
    return audio.content


def speak(text: str):
    """Генерирует речь и сразу воспроизводит через afplay (macOS)."""
    data = generate_speech(text)
    if not data:
        return

    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        f.write(data)
        tmp_path = f.name

    try:
        subprocess.run(["afplay", tmp_path], check=True)
    finally:
        os.unlink(tmp_path)


def save(text: str, output_path: str) -> str | None:
    """Генерирует речь и сохраняет в MP3 файл."""
    data = generate_speech(text)
    if not data:
        return None

    with open(output_path, "wb") as f:
        f.write(data)

    print(f"Сохранено: {output_path} ({len(data)} байт)")
    return output_path


def shutdown():
    """Останавливает ротатор прокси (вызывать при завершении)."""
    global _rotator
    if _rotator:
        _rotator.stop()
        _rotator = None


# --- Пример использования ---
if __name__ == "__main__":
    try:
        text = "Привет! Это тестовая генерация речи через ttsmp3 API."

        # Воспроизведение
        print("=== Воспроизведение ===")
        speak(text)

        # Сохранение в файл
        print("\n=== Сохранение в файл ===")
        save(text, "test_speech.mp3")
    finally:
        shutdown()
