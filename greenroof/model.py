"""Steps 2 and 3: train a segmentation model and apply it to an image set."""

from pathlib import Path

from .geo import list_images, merge, polygonize_file, write_vector


def train(cfg, name):
    import geoai

    model, paths = cfg["models"][name], cfg["paths"]
    patches = Path(paths["patches"]) / name
    options = dict(
        images_dir=str(patches / "images"),
        labels_dir=str(patches / "masks"),
        output_dir=str(Path(paths["models"]) / name),
        num_channels=model["channels"],
        num_classes=model["classes"],
        batch_size=model["batch_size"],
        num_epochs=model["epochs"],
        learning_rate=model["learning_rate"],
        val_split=0.2,
    )
    if model["task"] == "instance":
        geoai.train_instance_segmentation_model(**options)
    else:
        geoai.train_segmentation_model(
            **options,
            architecture=model["architecture"],
            encoder_name=model["encoder"],
            encoder_weights="imagenet",
            ignore_index=model.get("ignore_index", -100),
        )


def predict_image(image, mask, cfg, name):
    import geoai

    model, inference = cfg["models"][name], cfg["inference"]
    options = dict(
        input_path=str(image),
        output_path=str(mask),
        model_path=str(Path(cfg["paths"]["models"]) / name / "best_model.pth"),
        num_channels=model["channels"],
        num_classes=model["classes"],
        window_size=inference["window_size"],
        overlap=inference["overlap"],
        batch_size=inference["batch_size"],
    )
    if model["task"] == "instance":
        geoai.instance_segmentation(**options)
    else:
        geoai.semantic_segmentation(
            **options,
            architecture=model["architecture"],
            encoder_name=model["encoder"],
        )


def predict(cfg, name, image_set):
    """Predict all images of a set and merge them into one vector layer.

    Existing masks are reused, so an interrupted run can simply be restarted.
    """
    output = Path(cfg["paths"]["output"]) / name
    masks = output / image_set
    masks.mkdir(parents=True, exist_ok=True)

    parts = []
    for image in list_images(Path(cfg["paths"]["images"]) / image_set):
        mask = masks / image.name
        if not mask.exists():
            predict_image(image, mask, cfg, name)
        parts.append(polygonize_file(mask, cfg["crs"], cfg["inference"]["min_area"],
                                     instances=cfg["models"][name]["task"] == "instance"))
    write_vector(merge(parts, cfg["crs"]), output / f"{image_set}.geojson")
