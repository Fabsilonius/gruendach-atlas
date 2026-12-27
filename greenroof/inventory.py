"""Step 5: from vegetation polygons to green roofs per building.

The decision is made per building, not per roof part: a green roof is often
split into several parts, some of which would miss the threshold on their own.

This is the basic form of the method. The calibrated roof selection, the visual
review and the updating rules behind the published atlas are not included.
"""

import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely

from .geo import read_vector, write_vector


def green_share(roofs, vegetation):
    """Share of each roof covered by vegetation (polygons must not overlap)."""
    pairs = gpd.sjoin(roofs[["geometry"]], vegetation[["geometry"]], predicate="intersects")
    overlap = shapely.area(shapely.intersection(
        pairs.geometry.to_numpy(),
        vegetation.geometry.loc[pairs["index_right"]].to_numpy()))
    green = pd.Series(overlap, index=pairs.index).groupby(level=0).sum()
    return green.reindex(roofs.index, fill_value=0.0) / roofs.area


def build(cfg):
    options, crs = cfg["inventory"], cfg["crs"]
    output = Path(cfg["paths"]["output"])
    id_field = cfg["roofs"]["id_field"]

    parts = read_vector(cfg["paths"]["roofs"], crs)
    buildings = parts.dissolve(by=id_field)[["geometry"]]
    buildings = buildings[buildings.area >= options["min_roof_area"]].reset_index()

    summary, green = {}, {}
    for campaign in options["campaigns"]:
        vegetation = read_vector(output / options["model"] / f"{campaign}.geojson", crs)
        layer = buildings.assign(share=green_share(buildings, vegetation).round(3),
                                 roof_m2=buildings.area.round(1))
        layer = layer[layer["share"] >= options["min_green_share"]]
        write_vector(layer, output / "inventory" / f"{campaign}.geojson")
        green[campaign] = set(layer[id_field])
        summary[campaign] = {
            "buildings": len(buildings),
            "green_roofs": len(layer),
            "green_ha": round(float((layer["share"] * layer.area).sum()) / 1e4, 2),
        }

    # Differences between campaigns are candidates for a visual check, not
    # changes: most of them stem from lighting, season and image processing.
    campaigns = options["campaigns"]
    for before, after in zip(campaigns, campaigns[1:]):
        summary[f"{before} -> {after}"] = {
            "gain_to_check": len(green[after] - green[before]),
            "loss_to_check": len(green[before] - green[after]),
        }
    text = json.dumps(summary, indent=2, ensure_ascii=False)
    (output / "inventory" / "summary.json").write_text(text, encoding="utf-8")
    print(text)
