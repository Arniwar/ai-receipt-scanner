"""Local CPU recognition and spatial grouping of receipt columns."""

from functools import lru_cache

from .extraction import extract_total


@lru_cache(maxsize=1)
def engine():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR(intra_op_num_threads=4, inter_op_num_threads=1)


def join_rows(detections):
    boxes = []
    for points, text, _score in detections:
        xs, ys = zip(*points)
        boxes.append(((min(ys) + max(ys)) / 2, min(xs), max(ys) - min(ys), text))
    rows = []
    for y, x, height, text in sorted(boxes):
        if not rows or y - rows[-1][0] > 0.5 * min(height, rows[-1][1]):
            rows.append((y, height, []))
        rows[-1][2].append((x, text))
    return [" ".join(text for _, text in sorted(parts)) for _, _, parts in rows]


def scan(image):
    detections, _ = engine()(image)
    lines = join_rows(detections or [])
    result = extract_total(
        {"Blocks": [{"BlockType": "LINE", "Text": line} for line in lines]}
    )
    return result, lines
