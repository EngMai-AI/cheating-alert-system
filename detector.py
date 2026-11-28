"""Tracking + cheating-behavior detection.

Pipeline per frame:
  1. YOLOv8-pose + ByteTrack  -> persistent student IDs, boxes, face keypoints
  2. YOLOv8 (COCO)            -> phone / book detection
  3. Rules + temporal logic   -> head turned too long, phone/book near a student
  4. Draw boxes: green = normal, red = cheating
"""
from dataclasses import dataclass, field
import cv2
import numpy as np
import config

GREEN, RED, YELLOW = (0, 200, 0), (0, 0, 255), (0, 215, 255)


@dataclass
class StudentState:
    start: dict = field(default_factory=dict)
    last_seen: dict = field(default_factory=dict)
    max_conf: dict = field(default_factory=dict)
    last_alert: dict = field(default_factory=dict)
    red_until: float = -1.0
    current: str = ""
    yaw_hist: list = field(default_factory=list)
    off_hist: list = field(default_factory=list)


@dataclass
class CheatingEvent:
    student_id: int
    behavior: str
    confidence: float
    video_time: float
    bbox: tuple
    frame: np.ndarray = None


def head_turn_ratio(kp, min_kp_conf=0.4):
    """Return how much the head is turned (0 = frontal). None if face not visible.
    kp: (17,3) COCO keypoints: 0 nose, 1 L-eye, 2 R-eye, 3 L-ear, 4 R-ear."""
    if kp is None:
        return None
    nose, le, re = kp[0], kp[1], kp[2]
    if nose[2] < min_kp_conf:
        return None
    le_ok, re_ok = le[2] >= min_kp_conf, re[2] >= min_kp_conf
    if le_ok and re_ok:
        eye_dist = abs(le[0] - re[0])
        if eye_dist < 4:
            return None
        return abs(nose[0] - (le[0] + re[0]) / 2) / eye_dist
    if le_ok != re_ok:          # only one eye visible -> profile view
        return 1.0
    return None


def head_yaw(kp, c=0.25, allow_profile=True):
    """Signed head turn. >0 = face points to image-right, <0 = image-left. None if face not visible.
    Based on the nose offset between the eyes (one visible eye = weaker profile cue)."""
    if kp is None:
        return None
    nose, le, re, lear, rear = kp[0], kp[1], kp[2], kp[3], kp[4]
    if nose[2] < c:
        return None
    cands = []
    le_ok, re_ok = le[2] >= c, re[2] >= c
    if le_ok and re_ok:
        d = abs(le[0] - re[0])
        if d >= 4:
            cands.append(float((nose[0] - (le[0] + re[0]) / 2) / d))
    elif (le_ok or re_ok) and allow_profile:   # profile: only one eye visible
        eye = le if le_ok else re
        cands.append(0.6 if nose[0] >= eye[0] else -0.6)
    if not cands:
        return None
    return max(cands, key=abs)


def head_offset(kp, c=0.3):
    """Nose position relative to the shoulders, normalized by shoulder width."""
    if kp is None:
        return None
    nose, ls, rs = kp[0], kp[5], kp[6]
    if nose[2] < c or ls[2] < c or rs[2] < c:
        return None
    sw = abs(ls[0] - rs[0])
    if sw < 10:
        return None
    return float((nose[0] - (ls[0] + rs[0]) / 2) / sw)


class CheatingDetector:
    def __init__(self):
        from ultralytics import YOLO
        self.pose_model = YOLO(config.POSE_MODEL)
        self.obj_model = YOLO(config.OBJECT_MODEL)
        self.reset()

    def reset(self):
        self.states = {}
        self._first = True      # persist=False on first frame resets the tracker

    # ------------------------------------------------------------------
    def _track_students(self, frame):
        res = self.pose_model.track(frame, persist=not self._first, tracker=config.TRACKER,
                                    conf=config.PERSON_CONF, classes=[0], imgsz=config.IMGSZ,
                                    verbose=False)[0]
        self._first = False
        out = {}
        if res.boxes is None or res.boxes.id is None:
            return out
        ids = res.boxes.id.int().cpu().tolist()
        boxes = res.boxes.xyxy.cpu().numpy()
        kpts = res.keypoints.data.cpu().numpy() if res.keypoints is not None else None
        for i, sid in enumerate(ids):
            x1, y1, x2, y2 = boxes[i]
            if y2 - y1 < config.MIN_PERSON_HEIGHT:
                continue
            out[int(sid)] = {"box": (int(x1), int(y1), int(x2), int(y2)),
                             "kpts": kpts[i] if kpts is not None else None}
        return out

    def _detect_objects(self, frame):
        res = self.obj_model.predict(frame, classes=list(config.PROHIBITED_OBJECTS), conf=config.OBJECT_CONF,
                                     imgsz=config.IMGSZ, verbose=False)[0]
        objs = []
        min_conf = getattr(config, "OBJECT_MIN_CONF", {})
        min_aspect = getattr(config, "OBJECT_MIN_ASPECT", 0.0)
        for b in res.boxes:
            x1, y1, x2, y2 = b.xyxy[0].tolist()
            cls, conf = int(b.cls[0]), float(b.conf[0])
            w, h = x2 - x1, y2 - y1
            if conf < min_conf.get(cls, 0.0):
                continue                     # not confident enough for this class
            if min(w, h) / max(w, h, 1.0) < min_aspect:
                continue                     # too thin -> probably a pen / ruler, not a phone
            objs.append({"cls": cls, "conf": conf,
                         "box": (int(x1), int(y1), int(x2), int(y2))})
        return objs

    @staticmethod
    def _owner(obj_box, students):
        """Who holds/owns this object? 1) closest wrist  2) real box overlap  3) desk area below a student."""
        ox1, oy1, ox2, oy2 = obj_box
        ocx, ocy = (ox1 + ox2) / 2, (oy1 + oy2) / 2
        oarea = max(1, (ox2 - ox1) * (oy2 - oy1))

        best, bd = None, 1e18
        for sid, s in students.items():
            k = s["kpts"]
            if k is None:
                continue
            h = max(1, s["box"][3] - s["box"][1])
            for j in (9, 10):               # wrists
                if k[j][2] >= 0.3:
                    d = float(np.hypot(k[j][0] - ocx, k[j][1] - ocy)) / h
                    if d < bd:
                        best, bd = sid, d
        if best is not None and bd < 0.20:
            return best

        best, bo = None, 0.0
        for sid, s in students.items():
            x1, y1, x2, y2 = s["box"]
            iw, ih = min(x2, ox2) - max(x1, ox1), min(y2, oy2) - max(y1, oy1)
            if iw > 0 and ih > 0:
                ov = iw * ih / oarea
                if ov > bo:
                    best, bo = sid, ov
        if best is not None and bo >= 0.3:
            return best

        best, bd = None, 1e18
        for sid, s in students.items():
            x1, y1, x2, y2 = s["box"]
            h = y2 - y1
            if x1 <= ocx <= x2 and y2 - 0.1 * h <= ocy <= y2 + 0.3 * h:
                d = abs(ocx - (x1 + x2) / 2)
                if d < bd:
                    best, bd = sid, d
        return best

    @staticmethod
    def _neighbor_on_side(sid, direction, students):
        x1, y1, x2, y2 = students[sid]["box"]
        cx, w = (x1 + x2) / 2, max(1, x2 - x1)
        for oid, o in students.items():
            if oid == sid:
                continue
            ox = (o["box"][0] + o["box"][2]) / 2
            if 0 < (ox - cx) * direction < 3 * w:
                return True
        return False

    @staticmethod
    def _movement(st):
        """Head moved a lot during the last MOVE_WINDOW seconds? -> confidence or None."""
        score = 0.0
        for hist, delta in ((st.yaw_hist, config.MOVE_YAW_DELTA), (st.off_hist, config.MOVE_OFFSET_DELTA)):
            if len(hist) >= 4 and hist[-1][0] - hist[0][0] >= 0.5:
                vals = [v for _, v in hist]
                score = max(score, (max(vals) - min(vals)) / delta)
        return float(min(0.99, 0.4 + 0.3 * score)) if score >= 1.0 else None

    @staticmethod
    def _update(st, name, conf, t, required):
        """Temporal filter. Returns confidence if a NEW alert should fire."""
        if conf is not None:
            if st.start.get(name) is None:
                st.start[name], st.max_conf[name] = t, conf
            st.last_seen[name] = t
            st.max_conf[name] = max(st.max_conf[name], conf)
            if t - st.start[name] >= required:
                st.red_until = t + config.RED_HOLD_SECONDS
                st.current = name
                if t - st.last_alert.get(name, -1e9) >= config.COOLDOWN_SECONDS:
                    st.last_alert[name] = t
                    return st.max_conf[name]
        elif st.start.get(name) is not None and t - st.last_seen[name] > config.GRACE_SECONDS:
            st.start[name] = None
        return None

    # ------------------------------------------------------------------
    def process(self, frame, t):
        """frame: BGR image, t: video time in seconds -> (annotated, events, stats)"""
        students = self._track_students(frame)
        objects = self._detect_objects(frame)
        found = {sid: {} for sid in students}   # sid -> {behavior: (conf, required_seconds)}

        for sid, s in students.items():
            st = self.states.setdefault(sid, StudentState())
            y = head_yaw(s["kpts"])
            off = head_offset(s["kpts"])
            s["yaw"], s["off"] = y, off
            if config.MOVE_ENABLED:
                yy = head_yaw(s["kpts"], allow_profile=False)
                if yy is not None:
                    st.yaw_hist.append((t, yy))
                if off is not None:
                    st.off_hist.append((t, off))
                st.yaw_hist = [p for p in st.yaw_hist if t - p[0] <= config.MOVE_WINDOW]
                st.off_hist = [p for p in st.off_hist if t - p[0] <= config.MOVE_WINDOW]
                m = self._movement(st)
                if m is not None:
                    found[sid][config.MOVE_BEHAVIOR] = (m, 0.0)
            if y is None or abs(y) < config.HEAD_TURN_THRESHOLD:
                continue
            if config.NEIGHBOR_REQUIRED and not self._neighbor_on_side(sid, 1 if y > 0 else -1, students):
                continue
            conf = float(np.clip(0.5 + (abs(y) - config.HEAD_TURN_THRESHOLD), 0.5, 0.99))
            found[sid][config.HEAD_TURN_BEHAVIOR] = (conf, config.HEAD_TURN_SECONDS)

        for o in objects:
            sid = self._owner(o["box"], students)
            if sid is None:
                continue
            name, req = config.PROHIBITED_OBJECTS[o["cls"]]
            if name not in found[sid] or o["conf"] > found[sid][name][0]:
                found[sid][name] = (o["conf"], req)

        events = []
        for sid in students:
            st = self.states.setdefault(sid, StudentState())
            for name in set(found[sid]) | set(st.start):
                info = found[sid].get(name)
                conf = self._update(st, name, info[0] if info else None, t, info[1] if info else 0)
                if conf is not None:
                    events.append(CheatingEvent(sid, name, conf, t, students[sid]["box"]))

        # ---- drawing ----
        out = frame.copy()
        th = max(2, out.shape[1] // 600)
        fs = max(0.5, out.shape[1] / 1800)
        for o in objects:
            x1, y1, x2, y2 = o["box"]
            cv2.rectangle(out, (x1, y1), (x2, y2), YELLOW, th)
            cv2.putText(out, config.PROHIBITED_OBJECTS[o["cls"]][0].split()[0], (x1, max(15, y1 - 5)),
                        cv2.FONT_HERSHEY_SIMPLEX, fs, YELLOW, th)
        flagged = 0
        for sid, s in students.items():
            st = self.states[sid]
            red = t < st.red_until
            flagged += red
            x1, y1, x2, y2 = s["box"]
            color = RED if red else GREEN
            cv2.rectangle(out, (x1, y1), (x2, y2), color, th + (1 if red else 0))
            label = f"ID {sid}" + (f": {st.current}" if red else "")
            (tw, tht), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, fs, th)
            cv2.rectangle(out, (x1, y1 - tht - 8), (x1 + tw + 6, y1), color, -1)
            cv2.putText(out, label, (x1 + 3, y1 - 5), cv2.FONT_HERSHEY_SIMPLEX, fs, (255, 255, 255), th)
            if config.DEBUG_OVERLAY:
                parts = []
                if s.get("yaw") is not None:
                    parts.append(f"yaw={s['yaw']:+.2f}")
                if s.get("off") is not None:
                    parts.append(f"off={s['off']:+.2f}")
                if parts:
                    cv2.putText(out, " ".join(parts), (x1 + 4, y2 - 8), cv2.FONT_HERSHEY_SIMPLEX, fs, YELLOW, th)
        cv2.putText(out, f"t={t:6.1f}s", (10, 25), cv2.FONT_HERSHEY_SIMPLEX, fs, (255, 255, 255), th)

        for ev in events:
            ev.frame = out
        return out, events, {"students": len(students), "flagged": flagged}