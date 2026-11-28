"""Central settings - tune everything from here."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ALERTS_DIR = BASE_DIR / "alerts"
SCREENSHOT_DIR = ALERTS_DIR / "screenshots"
DB_PATH = ALERTS_DIR / "alerts.db"
ASSETS_DIR = BASE_DIR / "assets"

# ---------------- Models ----------------
POSE_MODEL = "yolov8m-pose.pt"      # persons + keypoints (used for tracking + head pose). Try yolov8s-pose.pt for accuracy
OBJECT_MODEL = "yolov8m.pt"         # phone / book detection (COCO). Replace with your own trained model if you have one
TRACKER = "bytetrack.yaml"          # or "botsort.yaml"
IMGSZ = 960                         # larger = better for small/far students, but slower
PERSON_CONF = 0.30
OBJECT_CONF = 0.30
OBJECT_MIN_CONF = {67: 0.40, 73: 0.35}
OBJECT_MIN_ASPECT = 0.38
MIN_PERSON_HEIGHT = 40              # ignore tiny detections (px)
FRAME_STRIDE = 2                    # process every N-th frame (2 or 3 = faster on slow PCs)

# ---------------- Behavior rules ----------------
# COCO class id -> (behavior name, seconds the object must be seen before alerting)
PROHIBITED_OBJECTS = {
    67: ("Phone detected", 0.5),
    73: ("Book / notes detected", 1.0),
}
HEAD_TURN_BEHAVIOR = "Looking away / head turned"
HEAD_TURN_THRESHOLD = 0.25          # |yaw| needed. Lower = more sensitive (see yaw=... on screen)
HEAD_TURN_SECONDS = 1.0             # must keep head turned this long
NEIGHBOR_REQUIRED = True           # only flag if turned TOWARD another student (ignores looking down/writing)
DEBUG_OVERLAY = False                # show yaw value under each student (set False when done tuning)

# Head MOVEMENT detection: compares each student with himself over the last few seconds
MOVE_ENABLED = True
MOVE_BEHAVIOR = "Head movement / looking around"
MOVE_WINDOW = 3.0                   # seconds of history
MOVE_YAW_DELTA = 0.5               # change in yaw (from eyes) that counts as movement. Lower = more sensitive
MOVE_OFFSET_DELTA = 0.35            # change in nose-vs-shoulders position. Lower = more sensitive

GRACE_SECONDS = 0.7                 # tolerate detection flicker
RED_HOLD_SECONDS = 4.0              # how long the box stays red after cheating
COOLDOWN_SECONDS = 15.0             # min gap between two alerts of same student+behavior

# ---------------- Firebase (optional) ----------------
FIREBASE_ENABLED = False            # set True after adding the key file
FIREBASE_CRED = BASE_DIR / "firebase_key.json"
FIREBASE_BUCKET = "your-project-id.appspot.com"
FIREBASE_COLLECTION = "alerts"