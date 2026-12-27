"""Step 4: compare predictions with a reference by area, object and roof."""

from pathlib import Path

import pandas as pd

from .geo import read_vector
from .inventory import green_share


def area_metrics(prediction, reference):
    p, r = prediction.union_all(), reference.union_all()
    shared = p.intersection(r).area
    return {
        "iou": shared / p.union(r).area,
        "matched_area": shared / r.area,
        "false_area": 1 - shared / p.area if p.area else float("nan"),
    }


def object_metrics(prediction, reference):
    """An object counts as matched as soon as both layers touch."""
    found = reference.intersects(prediction.union_all())
    correct = prediction.intersects(reference.union_all())
    return {
        "objects": len(prediction),
        "matched_objects": found.mean(),
        "false_objects": 1 - correct.mean(),
    }


def roof_metrics(prediction, reference, roofs, min_share):
    """Precision, recall and F1 of the decision green or not green per roof."""
    predicted = green_share(roofs, prediction) >= min_share
    actual = green_share(roofs, reference) >= min_share
    tp = int((predicted & actual).sum())
    precision = tp / predicted.sum() if predicted.any() else 0.0
    recall = tp / actual.sum() if actual.any() else 0.0
    f1 = 2 * precision * recall / (precision + recall) if tp else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}


def evaluate(cfg):
    options, crs = cfg["evaluation"], cfg["crs"]
    reference = read_vector(options["reference"], crs)
    roofs = read_vector(options["roofs"], crs)
    roofs = roofs[roofs.area >= cfg["inventory"]["min_roof_area"]].reset_index(drop=True)

    rows = {}
    for method, path in options["predictions"].items():
        if not Path(path).exists():
            print(f"skipped, no prediction found: {path}")
            continue
        prediction = read_vector(path, crs)
        rows[method] = {
            **area_metrics(prediction, reference),
            **object_metrics(prediction, reference),
            **roof_metrics(prediction, reference, roofs,
                           cfg["inventory"]["min_green_share"]),
        }
    table = pd.DataFrame.from_dict(rows, orient="index").rename_axis("method")
    output = Path(cfg["paths"]["output"])
    output.mkdir(parents=True, exist_ok=True)
    table.to_csv(output / "evaluation.csv")
    print(table.round(3).to_string())
