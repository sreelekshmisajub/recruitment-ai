from io import BytesIO
from pathlib import Path
import importlib

from PIL import Image, ImageOps, UnidentifiedImageError

cv2 = None
np = None
_CV_DEPENDENCIES_ATTEMPTED = False


_BASE_DIR = Path(__file__).resolve().parents[2]
_FACE_MODEL_DIR = _BASE_DIR / 'assets' / 'face_detector'
_FACE_MODEL_CONFIG = _FACE_MODEL_DIR / 'deploy.prototxt'
_FACE_MODEL_WEIGHTS = _FACE_MODEL_DIR / 'res10_300x300_ssd_iter_140000_fp16.caffemodel'
_FACE_DETECTOR = None


def _load_cv_dependencies():
    global cv2, np, _CV_DEPENDENCIES_ATTEMPTED

    if _CV_DEPENDENCIES_ATTEMPTED:
        return cv2 is not None and np is not None

    _CV_DEPENDENCIES_ATTEMPTED = True
    try:  # pragma: no cover - environment-specific dependency failure
        cv2 = importlib.import_module('cv2')
        np = importlib.import_module('numpy')
    except Exception:
        cv2 = None
        np = None

    return cv2 is not None and np is not None


def _get_face_detector():
    global _FACE_DETECTOR

    if not _load_cv_dependencies():
        raise RuntimeError('OpenCV face validation dependencies are unavailable.')

    if _FACE_DETECTOR is None:
        _FACE_DETECTOR = cv2.dnn.readNetFromCaffe(str(_FACE_MODEL_CONFIG), str(_FACE_MODEL_WEIGHTS))

    return _FACE_DETECTOR


def _detect_faces(image_bgr):
    height, width = image_bgr.shape[:2]
    blob = cv2.dnn.blobFromImage(
        cv2.resize(image_bgr, (300, 300)),
        1.0,
        (300, 300),
        (104.0, 177.0, 123.0),
    )

    detector = _get_face_detector()
    detector.setInput(blob)
    detections = detector.forward()

    faces = []
    for index in range(detections.shape[2]):
        confidence = float(detections[0, 0, index, 2])
        if confidence < 0.35:
            continue

        box = detections[0, 0, index, 3:7] * np.array([width, height, width, height])
        start_x, start_y, end_x, end_y = box.astype('int')
        start_x = max(0, start_x)
        start_y = max(0, start_y)
        end_x = min(width, end_x)
        end_y = min(height, end_y)

        face_width = end_x - start_x
        face_height = end_y - start_y
        if face_width <= 0 or face_height <= 0:
            continue

        faces.append((confidence, start_x, start_y, face_width, face_height))

    unique_faces = []
    for confidence, x, y, w, h in sorted(faces, key=lambda item: item[0], reverse=True):
        is_duplicate = False
        for _, ux, uy, uw, uh in unique_faces:
            overlap_x = max(0, min(x + w, ux + uw) - max(x, ux))
            overlap_y = max(0, min(y + h, uy + uh) - max(y, uy))
            overlap_area = overlap_x * overlap_y
            union_area = (w * h) + (uw * uh) - overlap_area
            if union_area and (overlap_area / union_area) > 0.45:
                is_duplicate = True
                break
        if not is_duplicate:
            unique_faces.append((confidence, x, y, w, h))

    return unique_faces


def validate_human_profile_photo(uploaded_file):
    if not uploaded_file:
        return False, 'Please upload a profile photo.'

    file_position = uploaded_file.tell() if hasattr(uploaded_file, 'tell') else None

    try:
        uploaded_file.seek(0)
        image_bytes = uploaded_file.read()
        image = ImageOps.exif_transpose(Image.open(BytesIO(image_bytes))).convert('RGB')
    except (UnidentifiedImageError, OSError, ValueError):
        if file_position is not None:
            uploaded_file.seek(file_position)
        return False, 'Profile photo must be a valid image file.'

    if file_position is not None:
        uploaded_file.seek(file_position)

    try:
        _get_face_detector()
    except Exception:
        return False, 'Profile photo validation is temporarily unavailable. Please try again.'

    rotations = [image]
    rotations.append(image.rotate(90, expand=True))
    rotations.append(image.rotate(270, expand=True))
    rotations.append(image.rotate(180, expand=True))

    best_result = None
    for rotated_image in rotations:
        image_bgr = cv2.cvtColor(np.array(rotated_image), cv2.COLOR_RGB2BGR)
        height, width = image_bgr.shape[:2]
        max_dimension = max(height, width)
        if max_dimension > 1400:
            scale = 1400 / max_dimension
            image_bgr = cv2.resize(image_bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            height, width = image_bgr.shape[:2]

        unique_faces = _detect_faces(image_bgr)
        if not unique_faces:
            continue

        if best_result is None:
            best_result = (image_bgr, unique_faces, width, height)
            continue

        _, existing_faces, _, _ = best_result
        if len(unique_faces) < len(existing_faces):
            best_result = (image_bgr, unique_faces, width, height)
        elif len(unique_faces) == len(existing_faces):
            current_confidence = sum(face[0] for face in unique_faces)
            best_confidence = sum(face[0] for face in existing_faces)
            if current_confidence > best_confidence:
                best_result = (image_bgr, unique_faces, width, height)

    if best_result is None:
        return False, 'Upload a clear human profile photo with one visible face.'

    image_bgr, unique_faces, width, height = best_result

    if len(unique_faces) > 1:
        return False, 'Upload a single-person profile photo. Multiple faces were detected.'

    confidence, x, y, w, h = unique_faces[0]
    image_area = width * height
    face_area = w * h

    if face_area < image_area * 0.004 or w < width * 0.05 or h < height * 0.05:
        return False, 'Upload a close, front-facing human profile photo with a clearly visible face.'

    face_region = image_bgr[y:y + h, x:x + w]
    if face_region.size == 0:
        return False, 'Upload a clear human profile photo with one visible face.'

    return True, ''
