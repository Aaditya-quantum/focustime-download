# FocusTime — Presence Stopwatch

FocusTime counts active time while its camera detects you. The timer pauses when you leave the camera view. Camera frames are processed on your computer and are not saved.

## Download and install

1. Open the [FocusTime download page](https://aaditya-quantum.github.io/focustime-download/).
2. Click **Download for Windows** and open `FocusTime-Setup.exe`.
3. Follow the installer, then launch FocusTime from the desktop shortcut.

The first launch may download the YOLO model if it is not already available. An internet connection is needed for that first download.

## Run from source

```powershell
python -m pip install -r requirements.txt
python presence_stopwatch.py
```

## Features

- Presence-based timer with saved daily totals
- Hour/minute daily goal, hourly chime, and break reminder
- Camera selection, manual pause/resume, and configurable absence delay
- Mini timer, session history, CSV export, and F6–F9 shortcuts

## License and attribution

FocusTime is released under GNU AGPL-3.0. It uses Ultralytics YOLO, which is also distributed under AGPL-3.0. See [LICENSE](LICENSE) and [Ultralytics' license information](https://www.ultralytics.com/license).

Created by **Aaditya Shriwash**, with AI-assisted coding support. The project creator is responsible for the project and its changes.
