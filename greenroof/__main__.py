"""Command line entry point: python -m greenroof <step> [--config FILE]"""

import argparse
from pathlib import Path

import yaml


def main():
    parser = argparse.ArgumentParser(prog="greenroof", description=__doc__)
    parser.add_argument("--config", default="config/config.yaml", type=Path)
    steps = parser.add_subparsers(dest="step", required=True)

    for name, text in [("prepare", "create draft labels and training patches"),
                       ("train", "train a segmentation model"),
                       ("predict", "run a trained model on an image set")]:
        step = steps.add_parser(name, help=text)
        step.add_argument("model", help="model name from the configuration")
        if name == "predict":
            step.add_argument("image_set", help="subfolder of paths.images")

    step = steps.add_parser("baseline", help="run a baseline without training")
    step.add_argument("method", choices=["ndvi", "sam3"])
    step.add_argument("image_set", help="subfolder of paths.images")

    steps.add_parser("evaluate", help="compare predictions with the reference")
    steps.add_parser("inventory", help="derive green roofs per building")

    args = parser.parse_args()
    cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))

    # Imported on demand, so that light steps do not load the deep learning stack.
    if args.step == "prepare":
        from .prepare import prepare
        prepare(cfg, args.model)
    elif args.step == "train":
        from .model import train
        train(cfg, args.model)
    elif args.step == "predict":
        from .model import predict
        predict(cfg, args.model, args.image_set)
    elif args.step == "baseline":
        from .baselines import run
        run(cfg, args.method, args.image_set)
    elif args.step == "evaluate":
        from .evaluate import evaluate
        evaluate(cfg)
    else:
        from .inventory import build
        build(cfg)


if __name__ == "__main__":
    main()
