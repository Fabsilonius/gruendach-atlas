"""Baselines without own training: NDVI threshold and SAM 3."""

from pathlib import Path

import numpy as np
import rasterio
from rasterio.features import rasterize
from rasterio.windows import Window
from scipy.ndimage import binary_closing, binary_fill_holes, binary_opening

from .geo import list_images, merge, polygonize, read_vector, write_vector


def ndvi_vegetation(image, cfg):
    """Vegetation on roofs from an NDVI threshold with a light clean-up."""
    options, crs = cfg["baselines"]["ndvi"], cfg["crs"]
    with rasterio.open(image) as src:
        red = src.read(options["red_band"]).astype("float32")
        nir = src.read(options["nir_band"]).astype("float32")
        transform, bounds = src.transform, tuple(src.bounds)

    roofs = read_vector(cfg["paths"]["roofs"], crs, bbox=bounds)
    if roofs.empty:
        return roofs[["geometry"]]
    on_roof = rasterize(roofs.geometry, out_shape=red.shape, transform=transform,
                        all_touched=True).astype(bool)

    ndvi = (nir - red) / (nir + red + 1e-6)
    mask = (ndvi >= options["threshold"]) & on_roof
    kernel = np.ones((2, 2))
    mask = binary_fill_holes(binary_closing(binary_opening(mask, kernel), kernel))

    vegetation = polygonize(mask, transform, crs).clip(roofs.union_all())
    vegetation = vegetation.explode(ignore_index=True)
    return vegetation[vegetation.area >= cfg["inference"]["min_area"]]


def windows(height, width, size, overlap):
    for row in range(0, height, size - overlap):
        for col in range(0, width, size - overlap):
            yield Window(col, row, min(size, width - col), min(size, height - row))


class Sam3:
    """Text-prompted segmentation with SAM 3 in overlapping windows."""

    def __init__(self, cfg):
        import torch
        from transformers import Sam3Model, Sam3Processor

        self.options, self.crs = cfg["baselines"]["sam3"], cfg["crs"]
        self.min_area = cfg["inference"]["min_area"]
        self.torch = torch
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.processor = Sam3Processor.from_pretrained(self.options["checkpoint"])
        self.model = Sam3Model.from_pretrained(self.options["checkpoint"]).to(self.device).eval()

    def segment(self, rgb):
        """Combined mask of all instances found in one RGB window."""
        from PIL import Image

        image = Image.fromarray(np.moveaxis(rgb, 0, -1))
        inputs = self.processor(images=image, text=self.options["prompt"],
                                return_tensors="pt").to(self.device)
        with self.torch.inference_mode():
            outputs = self.model(**inputs)
        masks = self.processor.post_process_instance_segmentation(
            outputs, threshold=self.options["score"],
            target_sizes=[(image.height, image.width)])[0]["masks"]
        if not len(masks):
            return np.zeros(rgb.shape[1:], dtype=bool)
        return masks.bool().any(dim=0).cpu().numpy()

    def __call__(self, image, cfg):
        with rasterio.open(image) as src:
            mask = np.zeros(src.shape, dtype=bool)
            for window in windows(*src.shape, self.options["window_size"],
                                  self.options["overlap"]):
                mask[window.toslices()] |= self.segment(src.read((1, 2, 3), window=window))
            return polygonize(mask, src.transform, src.crs or self.crs, self.min_area)


def run(cfg, method, image_set):
    detect = ndvi_vegetation if method == "ndvi" else Sam3(cfg)
    images = list_images(Path(cfg["paths"]["images"]) / image_set)
    layer = merge([detect(image, cfg) for image in images], cfg["crs"])
    write_vector(layer, Path(cfg["paths"]["output"]) / method / f"{image_set}.geojson")
