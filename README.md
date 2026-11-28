# 🚨 Cheating Tracking and Alert System

An AI-powered desktop application that tracks students in exam videos, detects suspicious behavior, and
instantly raises alerts with screenshots and a searchable history.

Built with **YOLOv8**, **ByteTrack**, **OpenCV** and **Tkinter**.

<!-- Add your own screenshot here (no watermarked / copyrighted footage):
<img width="768" alt="Demo screenshot of the cheating alert system" src="docs/demo.png">
-->

## ✨ Features

- **Student tracking** - every student gets a persistent ID (YOLOv8-pose + ByteTrack).
- **Cheating detection**
  - 📱 Phone detected
  - 📖 Book / notes detected
  - 👀 Looking away / head turned
  - 🔄 Head movement / looking around
- **Visual feedback** - normal students have a **green** box, suspicious ones turn **red**.
- **Automatic screenshots** saved to `alerts/screenshots/`.
- **Database** - every alert (date/time, behavior, confidence, screenshot path) is stored in SQLite,
  with optional **Firebase Firestore + Storage** sync.
- **Instant notification** pop-up with sound (and OS notification if `plyer` is installed):
  ```
  Cheating Alert Detected
  Behavior: Phone detected
  Time: 10:35 AM
  Screenshot saved successfully.
  ```
- **Alert history** tab with preview, screenshot viewer, CSV export and delete.
- Upload a video **or** use the webcam, pause / resume / stop.
- Custom app icon (generated automatically).

## 🧠 How it works

```
Video frame
   ├─► YOLOv8-pose + ByteTrack ─► student IDs, boxes, face/shoulder/wrist keypoints
   ├─► YOLOv8 (COCO)           ─► phone / book detections
   └─► Rules + temporal logic
          • object owner = closest wrist, then box overlap
          • head turn   = nose offset between the eyes (yaw), sustained for N seconds
          • head motion = how much yaw / nose-vs-shoulders changes over the last few seconds
          • cooldown per student + behavior to avoid alert spam
   ─► Draw boxes (green / red) ─► screenshot ─► SQLite (+ Firebase) ─► notification
```

## 🛠 Installation

Requires **Python 3.9+**.

```bash
git clone https://github.com/EngMai-AI/cheating-alert-system.git
cd cheating-alert-system
python -m pip install -r requirements.txt
python main.py
```

The YOLO weights (`yolov8*-pose.pt`, `yolov8*.pt`) are downloaded automatically on the first run
(internet needed once). A GPU is optional but makes processing much faster.

## ▶️ Usage

1. Click **Upload Video** (or **Webcam**).
2. Watch the live tracking in **Live Monitoring**. Alerts appear instantly as pop-ups and in the side list.
3. Open **Alert History** to browse every alert, preview or open its screenshot, export to CSV, or delete.

## ⚙️ Configuration (`config.py`)

| Setting | Purpose |
|---|---|
| `POSE_MODEL`, `OBJECT_MODEL` | Model size: `n` (fast) → `s` → `m` (accurate) |
| `IMGSZ`, `FRAME_STRIDE` | Speed vs. accuracy (use `FRAME_STRIDE = 2` on slow PCs) |
| `OBJECT_MIN_CONF`, `OBJECT_MIN_ASPECT` | Per-class confidence and shape filter (reduces pen-as-phone mistakes) |
| `HEAD_TURN_THRESHOLD`, `HEAD_TURN_SECONDS` | Sensitivity of the head-turn rule |
| `NEIGHBOR_REQUIRED` | Only flag head turns toward another student |
| `MOVE_*` | Sensitivity of head-movement detection |
| `RED_HOLD_SECONDS`, `COOLDOWN_SECONDS` | How long boxes stay red / minimum gap between repeated alerts |
| `DEBUG_OVERLAY` | Show `yaw` / `off` numbers on screen (set `False` for demos) |

## ☁️ Firebase (optional)

1. Create a Firebase project and enable **Firestore** and **Storage**.
2. Project settings → Service accounts → **Generate new private key** → save as `firebase_key.json`
   in the project folder (**never commit it** - it is in `.gitignore`).
3. In `config.py` set `FIREBASE_ENABLED = True` and `FIREBASE_BUCKET = "<project-id>.appspot.com"`.
4. Run the app and tick **Sync to Firebase**. Alerts are saved locally first, then uploaded in the background.

## 📁 Project structure

```
main.py            entry point
app.py             Tkinter GUI
detector.py        tracking + cheating rules
database.py        SQLite alert storage
firebase_sync.py   optional Firestore / Storage sync
notifier.py        pop-up and OS notifications
utils.py           icon generation and helpers
config.py          all tunable settings
alerts/            screenshots and database (created at runtime)
```

## ⚠️ Limitations

- Head direction is estimated from 2D keypoints, so it is **approximate**. Accuracy drops with small faces,
  heavy occlusion, or extreme camera angles. A fixed camera placed behind or above the rows works best.
- The general COCO model can confuse small objects (e.g. pens) with phones. For production use, train a
  custom YOLO model on exam-room data and point `OBJECT_MODEL` to it.
- Gaze (eyes only) is not detected - only head orientation and movement.
- This tool is meant to **assist human proctors**. Alerts are indicators, not proof of cheating.

## 🚀 Future work

- Train a custom YOLO model (phone, paper, looking-away classes).
- Pass-object / student-to-student interaction detection.
- Live multi-camera support and a web dashboard.

## 📄 License

Released under the MIT License (see [LICENSE](LICENSE)).
