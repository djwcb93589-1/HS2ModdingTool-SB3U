"""Inventory explicitly supplied texture directories; never infer channel semantics."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image


def inventory(directories):
    rows = []
    for root_index, directory in enumerate(directories):
        root = Path(directory).resolve(strict=True)
        if not root.is_dir():
            raise ValueError("Input must be a directory")
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            path.resolve(strict=True).relative_to(root)
            try:
                with Image.open(path) as image:
                    image.load()
                    rgba = np.asarray(image.convert("RGBA"))
                    bands = image.getbands()
                    native = np.asarray(image)
                    if native.ndim == 2:
                        native = native[:, :, None]
                    row = {
                        "root_index": root_index,
                        "path": path.relative_to(root).as_posix(),
                        "size": list(image.size),
                        "mode": image.mode,
                        "native_bands": list(bands),
                        "has_native_alpha": "A" in bands or "transparency" in image.info,
                        "file_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                        "rgba_pixel_sha256": hashlib.sha256(rgba.tobytes()).hexdigest(),
                        "native_channel_stats": {
                            band: {
                                "minimum": float(native[:, :, i].min()),
                                "maximum": float(native[:, :, i].max()),
                                "mean": float(native[:, :, i].mean()),
                                "std": float(native[:, :, i].std()),
                            }
                            for i, band in enumerate(bands)
                        },
                        "decision": "unreviewed",
                    }
                    rows.append(row)
            except (OSError, ValueError) as error:
                rows.append({"root_index": root_index, "path": path.relative_to(root).as_posix(),
                             "decision": "not_readable_as_image", "error_type": type(error).__name__})
    groups = {}
    for index, row in enumerate(rows):
        if "rgba_pixel_sha256" in row:
            key = (tuple(row["size"]), row["rgba_pixel_sha256"])
            groups.setdefault(key, []).append(index)
    return {"files": rows, "identical_pixels": [ids for ids in groups.values() if len(ids) > 1],
            "note": "Equal pixels do not prove equal intended use. Semantics require active material, UV and shader evidence."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directories", type=Path, nargs="+")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = inventory(args.directories)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(f"Inventoried {len(result['files'])} files; duplicate pixel groups: {len(result['identical_pixels'])}")


if __name__ == "__main__":
    main()
