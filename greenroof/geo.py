"""Shared helpers for reading, vectorising and writing geodata."""

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import shapes
from shapely.geometry import shape


def list_images(folder):
    images = sorted(Path(folder).glob("*.tif"))
    if not images:
        raise FileNotFoundError(f"No GeoTIFF found in {folder}")
    return images


def read_vector(path, crs, bbox=None):
    """Read a layer, repair its geometries and return it in the project CRS.

    Some official GeoJSON files hold metric coordinates but are tagged as
    EPSG:4326. Those are relabelled instead of reprojected.
    """
    gdf = gpd.read_file(path, bbox=bbox)
    mislabelled = (len(gdf) and gdf.crs is not None and gdf.crs.is_geographic
                   and np.abs(gdf.total_bounds).max() > 360)
    if gdf.crs is None or mislabelled:
        gdf = gdf.set_crs(crs, allow_override=True)
    gdf = gdf.to_crs(crs)
    gdf["geometry"] = gdf.geometry.buffer(0)
    return gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty].reset_index(drop=True)


def write_vector(gdf, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    gdf.to_file(path, driver="GeoJSON")
    print(f"{path}: {len(gdf)} features, {gdf.area.sum():,.0f} m²")


def polygonize(mask, transform, crs, min_area=0.0):
    """Turn a boolean raster mask into polygons."""
    mask = np.asarray(mask, dtype="uint8")
    geometries = [shape(g) for g, _ in shapes(mask, mask=mask == 1, transform=transform)]
    gdf = gpd.GeoDataFrame(geometry=geometries, crs=crs)
    return gdf[gdf.area >= min_area].reset_index(drop=True)


def polygonize_file(path, crs, min_area=0.0, instances=False):
    """Vectorise a prediction: class 1, or every object of an instance raster."""
    with rasterio.open(path) as src:
        values = src.read(1)
        mask = values > 0 if instances else values == 1
        return polygonize(mask, src.transform, src.crs or crs, min_area)


def merge(parts, crs):
    """Concatenate the results of several images into one layer."""
    parts = [p.to_crs(crs) for p in parts if len(p)]
    if not parts:
        return gpd.GeoDataFrame(geometry=[], crs=crs)
    return gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=crs)
