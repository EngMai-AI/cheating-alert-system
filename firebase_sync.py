"""Optional Firebase sync: Firestore (records) + Storage (screenshots)."""
from datetime import timedelta
from pathlib import Path


class FirebaseSync:
    def __init__(self, cred_path, bucket_name, collection="alerts"):
        self.enabled = False
        self.collection = collection
        try:
            import firebase_admin
            from firebase_admin import credentials, firestore, storage
            if not Path(cred_path).exists():
                raise FileNotFoundError(f"Firebase key not found: {cred_path}")
            if not firebase_admin._apps:
                firebase_admin.initialize_app(credentials.Certificate(str(cred_path)),
                                              {"storageBucket": bucket_name})
            self.db = firestore.client()
            self.bucket = storage.bucket()
            self.enabled = True
            print("[Firebase] connected")
        except Exception as e:
            print("[Firebase] disabled ->", e)

    def upload_alert(self, rec: dict) -> str:
        """Upload screenshot + save document. Returns the screenshot URL."""
        path = Path(rec["screenshot_path"])
        blob = self.bucket.blob(f"screenshots/{path.name}")
        blob.upload_from_filename(str(path), content_type="image/jpeg")
        try:
            blob.make_public()
            url = blob.public_url
        except Exception:
            url = blob.generate_signed_url(timedelta(days=7))
        self.db.collection(self.collection).add({
            "created_at": rec["created_at"],
            "video_name": rec["video_name"],
            "student_id": rec["student_id"],
            "behavior": rec["behavior"],
            "confidence": rec["confidence"],
            "video_time": rec["video_time"],
            "screenshot_url": url,
            "local_path": str(path),
        })
        return url
