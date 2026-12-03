"""Sprawdzanie stabilnych wydań Calacirya bez blokowania okna."""

import json
import re
import webbrowser
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
from tkinter import messagebox
from urllib.request import Request, urlopen


REPOSITORY = "jbhn/calacirya"


def version_tuple(text):
    match = re.fullmatch(r"v?([0-9]{1,5})\.([0-9]{1,5})\.([0-9]{1,5})", text)
    return tuple(map(int, match.groups())) if match else None


def check_for_update(root):
    version_file = Path(__file__).with_name("release-version.txt")
    try:
        current = version_tuple(version_file.read_text(encoding="ascii").strip())
    except (OSError, UnicodeError):
        return
    if current is None:
        return
    result = SimpleQueue()

    def fetch():
        newer = None
        try:
            request = Request(
                f"https://api.github.com/repos/{REPOSITORY}/releases/latest",
                headers={"Accept": "application/vnd.github+json", "User-Agent": "Calacirya"},
            )
            with urlopen(request, timeout=5) as response:
                release = json.loads(response.read(256 * 1024))
            tag = release["tag_name"]
            published = version_tuple(tag)
            if published and published > current:
                newer = tag
        except (OSError, ValueError, TypeError, KeyError):
            pass
        finally:
            result.put(newer)

    def show_result():
        try:
            tag = result.get_nowait()
        except Empty:
            root.after(300, show_result)
            return
        if tag and messagebox.askyesno(
            "Aktualizacja Calacirya",
            f"Dostępna jest wersja {tag}. Otworzyć jej stronę na GitHubie?",
            parent=root,
        ):
            webbrowser.open(f"https://github.com/{REPOSITORY}/releases/tag/{tag}")

    Thread(target=fetch, daemon=True).start()
    root.after(300, show_result)
