"""
notifications/sound.py - Continuous alarm sound player.

Plays an alarm that repeats until the user presses ENTER.
Uses a background thread so asyncio is not blocked.
"""
from __future__ import annotations

import asyncio
import os
import platform
import threading
import time
from pathlib import Path
from typing import Optional

from loguru import logger


class AlarmPlayer:
    """
    Plays a looping alarm sound in a background thread.

    The alarm continues until :py:meth:`stop` is called or the user
    presses ENTER (via :py:meth:`wait_for_enter`).

    Usage::

        alarm = AlarmPlayer()
        alarm.start()
        # ... in another coroutine ...
        await alarm.wait_for_enter_async()
        alarm.stop()
    """

    def __init__(self, sound_file: Optional[str] = None) -> None:
        self._sound_file = sound_file
        self._playing = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        """Begin playing the alarm in a background thread."""
        self._playing.set()
        self._thread = threading.Thread(
            target=self._play_loop, daemon=True, name="AlarmThread"
        )
        self._thread.start()
        logger.info("[Sound] Alarm started")

    def stop(self) -> None:
        """Stop the alarm playback."""
        self._playing.clear()
        if self._thread:
            self._thread.join(timeout=2.0)
        logger.info("[Sound] Alarm stopped")

    def _play_loop(self) -> None:
        """Internal loop that plays the sound repeatedly until stopped."""
        while self._playing.is_set():
            self._play_once()
            time.sleep(0.3)

    def _play_once(self) -> None:
        """Play the alarm sound once using the best available method."""
        # 1. Try playsound3 with a bundled sound file
        if self._sound_file and Path(self._sound_file).exists():
            try:
                from playsound3 import playsound  # type: ignore[import]
                playsound(self._sound_file, block=True)
                return
            except Exception:
                pass

        # 2. Try built-in beep (macOS/Linux)
        system = platform.system()
        if system == "Darwin":  # macOS
            try:
                os.system("afplay /System/Library/Sounds/Ping.aiff 2>/dev/null")
                return
            except Exception:
                pass
        elif system == "Linux":
            try:
                # paplay / aplay / speaker-test in order of preference
                for cmd in [
                    "paplay /usr/share/sounds/freedesktop/stereo/bell.oga 2>/dev/null",
                    "aplay /usr/share/sounds/alsa/Front_Center.wav 2>/dev/null",
                    "speaker-test -t sine -f 1000 -l 1 2>/dev/null",
                ]:
                    if os.system(cmd) == 0:
                        return
            except Exception:
                pass
        elif system == "Windows":
            try:
                import winsound  # type: ignore[import]
                winsound.Beep(1000, 500)
                return
            except Exception:
                pass

        # 3. Terminal bell fallback
        print("\a", end="", flush=True)
        time.sleep(0.5)

    async def wait_for_enter_async(self) -> None:
        """
        Await in a non-blocking way until the user presses ENTER.
        Runs the blocking input() in a thread pool executor.
        """
        print("\n🔔 PS5 IS IN STOCK! Press ENTER to silence the alarm...", flush=True)
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, input)
        self.stop()
