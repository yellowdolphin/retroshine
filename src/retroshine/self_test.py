"""Noninteractive inference check for the packaged application."""

import os
import sys
import tempfile
import traceback
from pathlib import Path


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def check():
    import numpy as np
    from PIL import Image
    from autolevels.inference import get_model, free_curve_map_image
    from retroshine.utils.packaging import resource_path

    require(
        getattr(sys, "frozen", False),
        "Run this check through the packaged RetroShine executable.",
    )

    model_path = resource_path("models/free_xcittiny_wa14.onnx")
    require(model_path.is_file(), f"Bundled model missing: {model_path}")

    # A small RGB image containing horizontal and vertical gradients.
    y, x = np.mgrid[0:48, 0:64]
    original = np.stack(
        [
            x * 255 // 63,
            y * 255 // 47,
            (x + y) * 255 // 110,
        ],
        axis=-1,
    ).astype(np.uint8)

    previous_directory = Path.cwd()

    with tempfile.TemporaryDirectory(prefix="retroshine-self-test-") as tmp:
        try:
            # Isolate any relative files used by autolevels.
            os.chdir(tmp)

            Image.fromarray(original).save("input.png")
            with Image.open("input.png") as source:
                image = source.convert("RGB")

            model = get_model(str(model_path))
            height, width = model.input_size

            resized = image.resize(
                (width, height), Image.Resampling.BILINEAR
            )
            curves = np.asarray(model(np.asarray(resized)))

            require(curves.size == 768, f"Unexpected curves: {curves.shape}")
            require(np.isfinite(curves).all(), "Nonfinite model output")
            require(
                ((curves >= 0) & (curves <= 1)).all(),
                "Curves outside [0, 1]",
            )

            corrected = free_curve_map_image(
                np.asarray(image).copy(), curves
            )

            require(
                corrected.shape == original.shape,
                f"Unexpected image shape: {corrected.shape}",
            )
            require(np.isfinite(corrected).all(), "Nonfinite image pixels")
            require(
                ((corrected >= 0) & (corrected <= 1)).all(),
                "Corrected pixels outside [0, 1]",
            )

            pixels = np.rint(corrected * 255).astype(np.uint8)
            Image.fromarray(pixels).save("output.png")

            with Image.open("output.png") as output:
                output.load()
                require(output.size == (64, 48), "Incorrect PNG dimensions")
                require(
                    np.array_equal(np.asarray(output.convert("RGB")), pixels),
                    "PNG round trip changed the pixels",
                )
        finally:
            os.chdir(previous_directory)


def run():
    try:
        check()
    except Exception:
        traceback.print_exc()
        return 1

    print("RETROSHINE_SELF_TEST_OK", flush=True)
    return 0