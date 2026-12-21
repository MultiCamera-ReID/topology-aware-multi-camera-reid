import csv
import hashlib

import pytest
from app.datasets.scout import ScoutDevelopment


def test_adapter(tmp_path):
    rows = [
        ("train", 41, 0),
        ("validation", 78, 0),
        ("validation", 78, 0),
        ("validation", 78, 1),
        ("validation", 78, 1),
    ]
    with (tmp_path / "development.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["split", "pid", "camera", "frame", "path", "sha256"])
        for i, row in enumerate(rows):
            path = tmp_path / str(i)
            path.write_bytes(bytes([i]))
            writer.writerow(
                [*row, i, path.name, hashlib.sha256(path.read_bytes()).hexdigest()]
            )
    data = ScoutDevelopment(tmp_path)
    assert data.label_map == {41: 0}
    assert len(data.gallery) == len(data.query) == 2
    assert {r[0] for r in data.query}.isdisjoint(r[0] for r in data.gallery)
    (tmp_path / "1").write_bytes(b"changed")
    with pytest.raises(ValueError, match="corrupt"):
        ScoutDevelopment(tmp_path)


@pytest.mark.parametrize("split", ["test", "faculty"])
def test_sealed_partition_rejected(tmp_path, split):
    (tmp_path / "development.csv").write_text(f"split,pid,camera\n{split},12,0\n")
    with pytest.raises(ValueError, match="Unexpected partition"):
        ScoutDevelopment(tmp_path)
