# Cheating Tracking and Alert System

Desktop (Tkinter) app: upload exam video -> YOLOv8 + ByteTrack track students -> cheating rules ->
red box + screenshot + database record + instant notification.

## Install
```
python -m venv venv && venv\Scripts\activate      # Linux/Mac: source venv/bin/activate
pip install -r requirements.txt
python main.py
```
Model weights (`yolov8n-pose.pt`, `yolov8n.pt`) download automatically on first run (needs internet once).

## How to use
1. **Upload Video** (or Webcam) -> processing starts. Green box = normal, red box = cheating.
2. On each alert: screenshot -> `alerts/screenshots/`, record -> `alerts/alerts.db` (SQLite), pop-up notification.
3. **Alert History** tab: date/time, behavior, confidence, screenshot path, Firebase URL, preview,
   open screenshot (double click), export CSV, delete.

## Detected behaviors
| Behavior | How |
|---|---|
| Phone detected | YOLO COCO class `cell phone` near/on the student's desk area |
| Book / notes detected | YOLO COCO class `book` near the student |
| Looking away / head turned | YOLOv8-pose face keypoints: nose offset vs eye distance, sustained >= 2 s |

Each behavior must persist for a few seconds (temporal filter), has a cooldown (15 s) so one student
doesn't spam alerts, and the box stays red for 4 s.

## Tuning (config.py)
- Too many false "head turned" alerts -> raise `HEAD_TURN_THRESHOLD` (0.6 -> 0.8) or `HEAD_TURN_SECONDS`.
- Missed small/far students -> bigger model (`yolov8s-pose.pt`, `yolov8m.pt`) and larger `IMGSZ`.
- Slow on CPU -> `FRAME_STRIDE = 2`, `IMGSZ = 640`, keep `n` models.
- Best accuracy: train your own YOLO model on cheating classes (phone, paper, looking-sideways...) and set
  `OBJECT_MODEL` + `PROHIBITED_OBJECTS` to its class ids.

## Firebase (optional)
1. Firebase Console -> create project -> enable **Firestore** and **Storage**.
2. Project settings -> Service accounts -> *Generate new private key* -> save as `firebase_key.json` in this folder.
3. In `config.py`: `FIREBASE_ENABLED = True` and `FIREBASE_BUCKET = "<project-id>.appspot.com"`
   (or `.firebasestorage.app`, as shown in the Storage page).
4. Run the app - tick **Sync to Firebase**. Alerts are saved locally first, then uploaded in the background.

## Files
`main.py` entry - `app.py` GUI - `detector.py` tracking+rules - `database.py` SQLite -
`firebase_sync.py` cloud - `notifier.py` notifications - `utils.py` icon/helpers - `config.py` settings.
