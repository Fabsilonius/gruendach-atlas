"""Step 1: draft labels from the official roof dataset and training patches."""

from pathlib import Path

import rasterio
from shapely.geometry import box

from .geo import list_images, read_vector, write_vector


def draft_roof_labels(image, cfg):
    """Flat roofs within the image extent, merged to one polygon per building."""
    roofs, crs = cfg["roofs"], cfg["crs"]
    with rasterio.open(image) as src:
        extent = src.bounds
    parts = read_vector(cfg["paths"]["roofs"], crs, bbox=tuple(extent))
    parts = parts[parts[roofs["slope_field"]] <= roofs["max_slope"]].clip(box(*extent))
    labels = parts.dissolve(by=roofs["id_field"]).reset_index()
    labels["class"] = 1
    return labels[["class", "geometry"]]


def keep_channels(folder, channels):
    """Reduce the exported patches to the leading channels the model uses."""
    for path in list_images(folder):
        with rasterio.open(path) as src:
            if src.count <= channels:
                continue
            data = src.read(list(range(1, channels + 1)))
            profile = {**src.profile, "count": channels}
        with rasterio.open(path, "w", **profile) as dst:
            dst.write(data)


def prepare(cfg, name):
    import geoai

    model, paths = cfg["models"][name], cfg["paths"]
    images = Path(paths["images"]) / "train"
    labels = Path(paths["labels"]) / model["labels"]

    # Drafts are corrected by hand afterwards; existing files are never replaced.
    if model["labels"] == "roofs":
        for image in list_images(images):
            target = labels / f"{image.stem}.geojson"
            if not target.exists():
                write_vector(draft_roof_labels(image, cfg), target)

    # geoai numbers classes by first appearance in each file, so the order must
    # be the same everywhere: 1 = target class first, 255 = ignore last.
    patches = Path(paths["patches"]) / name
    for path in sorted(labels.glob("*.geojson")):
        layer = read_vector(path, cfg["crs"])
        write_vector(layer.sort_values("class")[["class", "geometry"]],
                     patches / "sorted_labels" / path.name)

    stats = geoai.export_geotiff_tiles_batch(
        images_folder=str(images),
        masks_folder=str(patches / "sorted_labels"),
        output_folder=str(patches),
        tile_size=model["patch_size"],
        stride=model["stride"],
        class_value_field="class",
        skip_empty_tiles=True,
        match_by_name=True,
        metadata_format="COCO",
    )
    if stats["errors"] or stats["failed_files"]:
        raise RuntimeError(f"Patch export incomplete: {stats['failed_files']}")
    keep_channels(patches / "images", model["channels"])
    print(f"{patches}: {len(list_images(patches / 'images'))} patches")
