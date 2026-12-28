"""Optional CPU detector, run only via the isolated detail-env interpreter."""

import sys
from pathlib import Path

import mediapipe as mp
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps


def detect(source, target, mode="both"):
    root = Path(__file__).resolve().parents[1] / "data/detail-env"
    vision = mp.tasks.vision
    with Image.open(source) as raw:
        frame = ImageOps.exif_transpose(raw).convert("RGB")
    original = frame.size
    frame.thumbnail((768, 768))
    w, h = frame.size
    mask = Image.new("L", frame.size)
    draw = ImageDraw.Draw(mask)
    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.array(frame))

    def options(name):
        return mp.tasks.BaseOptions(
            model_asset_path=str(root / name), delegate=mp.tasks.BaseOptions.Delegate.CPU
        )

    if mode in ("face", "both"):
        with vision.FaceDetector.create_from_options(
            vision.FaceDetectorOptions(base_options=options("blaze_face_short_range.tflite"))
        ) as faces:
            for face in faces.detect(image).detections[:3]:
                b = face.bounding_box
                x, y = b.origin_x, b.origin_y
                draw.ellipse((x, y - b.height * 0.08, x + b.width, y + b.height * 1.05), fill=255)
    if mode in ("hands", "both"):
        with vision.HandLandmarker.create_from_options(
            vision.HandLandmarkerOptions(base_options=options("hand_landmarker.task"), num_hands=4)
        ) as hands:
            for hand in hands.detect(image).hand_landmarks:
                xs = [p.x * w for p in hand]
                ys = [p.y * h for p in hand]
                draw.rounded_rectangle(
                    (min(xs) - 5, min(ys) - 5, max(xs) + 5, max(ys) + 5), radius=8, fill=255
                )
    if not mask.getbbox():
        return 2
    mask.filter(ImageFilter.GaussianBlur(2)).resize(original).save(target)
    return 0


if __name__ == "__main__":
    sys.exit(detect(*sys.argv[1:]))
