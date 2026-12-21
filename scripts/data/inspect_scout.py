"""Inventory SCOUT MOT annotations without extracting the archive."""

import argparse
import json
import re
import tarfile
from pathlib import Path


def inventory(path: Path) -> dict:
    sequences = {}
    with tarfile.open(path, "r|gz") as archive:
        for member in archive:
            match = re.search(
                r"(?:^|/)mot_format/(sequence_\d+)/(cam_\d+)\.txt$", member.name
            )
            if not match or not member.isfile():
                continue
            sequence, camera = match.groups()
            cameras = sequences.setdefault(sequence, {})
            if camera in cameras:
                raise ValueError(f"Duplicate annotation for {sequence}/{camera}")
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError(member.name)
            with stream:
                first = stream.readline(4096).decode("utf-8-sig").strip()
            cameras[camera] = {"bytes": member.size, "first_row": first}
    if not sequences:
        raise ValueError("No SCOUT MOT annotations found")
    return sequences


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    print(json.dumps(inventory(parser.parse_args().archive), indent=2, sort_keys=True))
