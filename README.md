# FocusTime — Presence Stopwatch

FocusTime counts active time while its camera detects you. The timer pauses when you leave the camera view. Camera frames are processed on your computer and are not saved.

## Download and install

1. Open the [FocusTime download page](https://aaditya-quantum.github.io/focustime-download/).
2. Click **Download for Windows** and open `FocusTime-Setup.exe`.
3. Follow the installer, then launch FocusTime from the desktop shortcut.

The Windows installer includes the YOLO person-detection model, so the first launch does not need to download model weights.

## Run from source

```powershell
python -m pip install -r requirements.txt
python presence_stopwatch.py
```

## Features

- Presence-based timer with saved daily totals
- Hour/minute daily goal, four previewable hourly chimes, and break reminder
- Camera selection, manual pause/resume, and configurable absence delay
- Weekly progress chart, monthly goal calendar, goal-complete toast, labeled sessions, and CSV export
- Gotham, Crimson, Nightfall, and Emerald accent themes; local data backup/restore
- Camera setup guide and an update-available button when a newer release exists
- Mini timer, session history, and F6–F9 shortcuts

## License and attribution

FocusTime is released under GNU AGPL-3.0. It uses Ultralytics YOLO, which is also distributed under AGPL-3.0. See [LICENSE](LICENSE) and [Ultralytics' license information](https://www.ultralytics.com/license).

Created by **Aaditya Shriwash**, with AI-assisted coding support. The project creator is responsible for the project and its changes.
