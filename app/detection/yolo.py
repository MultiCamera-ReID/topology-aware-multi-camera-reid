"""YOLO returns person boxes in original image coordinates."""

from app.core.contracts import Detection


class PersonDetector:
    def __init__(self, path, cfg, device):
        if not path.is_file():
            raise FileNotFoundError(path)
        from ultralytics import YOLO

        self.model = YOLO(str(path))
        self.params = dict(
            classes=[0],
            device=device,
            conf=cfg["confidence"],
            imgsz=cfg["size"],
            iou=cfg["nms_iou"],
            verbose=False,
        )

    def __call__(self, frames):
        valid = [f.image for f in frames if f.image is not None]
        results = iter(self.model.predict(valid, **self.params) if valid else [])
        for frame in frames:
            if frame.image is None:
                yield []
                continue
            boxes = next(results).boxes.data.cpu().tolist()
            yield [
                Detection(tuple(row[:4]), row[4])
                for row in boxes
                if row[5] == 0 and row[0] < row[2] and row[1] < row[3]
            ]
