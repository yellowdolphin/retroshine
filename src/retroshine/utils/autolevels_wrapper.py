import os
from pathlib import Path
import autolevels as al
from retroshine.i18n import _
from retroshine.utils.packaging import resource_path


def process_image(input_paths: str, input_folder: str, parameters: dict,
                  output_folder: str = None, output_suffix: str = None,
                  loaded_model = None,
                  callback: callable = None,
                  viewport=None) -> tuple:
    """
    Process an image using autolevels with the given parameters.

    Args:
        input_path: Path(s) to input image(s) relative to input_folder
        input_folder: Input folder path
        parameters: Dictionary of parameters to pass to autolevels
        output_folder: Output folder path (optional)
        output_suffix: If passed, replaces Path(input_path).suffix
        callback: called to update batch processing of multiple files
        viewport: (height, width) of viewport

    Returns:
        tuple: (success, message) where success is bool and message contains command output
    """
    cmd = []

    # Add folder parameter (input path)
    if not Path(input_folder).exists():
        return False, _(f'Error: {input_folder} does not exist')
    cmd.extend(["--folder", input_folder])

    # Mode
    if "mode" in parameters:
        cmd.extend(["--mode", parameters["mode"]])

    # Region Of Interest
    if "roi" in parameters:
        cmd.extend(["--roi"] + [f"{p:.4f}" for p in parameters["roi"]])

    # Black/White points
    if "blackpoint" in parameters:
        cmd.extend(["--blackpoint", parameters["blackpoint"]])

    if "whitepoint" in parameters:
        cmd.extend(["--whitepoint", parameters["whitepoint"]])

    # Clip settings
    if "blackclip" in parameters:
        cmd.extend(["--blackclip", parameters["blackclip"]])

    if "whiteclip" in parameters:
        cmd.extend(["--whiteclip", parameters["whiteclip"]])

    # Shift limits
    if "max_blackshift" in parameters:
        cmd.extend(["--max-blackshift", parameters["max_blackshift"]])

    if "max_whiteshift" in parameters:
        cmd.extend(["--max-whiteshift", parameters["max_whiteshift"]])

    if "maxblack" in parameters:
        cmd.extend(["--maxblack", parameters["maxblack"]])

    if "minwhite" in parameters:
        cmd.extend(["--minwhite", parameters["minwhite"]])

    # Curve options
    if "gamma" in parameters:
        cmd.extend(["--gamma", *parameters["gamma"]])

    if "model" in parameters:
        cmd.extend(["--model", parameters["model"]])

    # Always add exiftool path
    exiftool_executable = "exiftool.exe" if os.name == "nt" else "exiftool"
    exiftool_path = resource_path(f"exiftool/{exiftool_executable}")
    if exiftool_path is None or not exiftool_path.is_file():
        print(f"Warning: Bundled ExifTool not found: {exiftool_path}")
    elif os.name != "nt" and not os.access(exiftool_path, os.X_OK):
        print(f"Bundled ExifTool is not executable: {exiftool_path}")
    else:
        cmd.extend(["--exiftool", str(exiftool_path)])

    if viewport:
        cmd.append("--skip-metadata")

    # Saturation
    if "saturation" in parameters:
        cmd.extend(["--saturation", parameters["saturation"]])

    # Add outdir parameter (output or preview path)
    # If not specified, use input_folder (CLI otherwise uses ".", which does not make sense here)
    output_folder = output_folder or input_folder
    if Path(input_folder).is_absolute() and not Path(output_folder).is_absolute():
        output_folder = str(Path(input_folder) / output_folder)
    if output_folder:
        cmd.extend(["--outdir", output_folder])
        Path(output_folder).mkdir(parents=True, exist_ok=True)

    # Add outsuffix and export parameters
    if output_suffix:
        cmd.extend(["--outsuffix", output_suffix])
    if "export" in parameters and not viewport:
        cmd.extend(["--export", parameters["export"]])

    # Add ICC profile parameters
    if "input_icc_profile" in parameters:
        cmd.extend(["--input-icc-profile", parameters["input_icc_profile"]])

    if viewport:
        cmd.extend(["--output-icc-profile", parameters.get("display_icc_profile", "sRGB")])
    elif "output_icc_profile" in parameters:
        cmd.extend(["--output-icc-profile", parameters["output_icc_profile"]])

    if "rendering_intent" in parameters:
        cmd.extend(["--rendering-intent", parameters["rendering_intent"]])

    if "model_space" in parameters:
        cmd.extend(["--model-space", parameters["model_space"]])

    # Use linear (default) interpolation for previews
    if "lut_interpolation" in parameters and not viewport:
        cmd.extend(["--lut-interpolation", parameters["lut_interpolation"]])

    # Add input_path(s) as final argument
    cmd.append("--")
    if isinstance(input_paths, list):
        cmd.extend(input_paths)
    else:
        cmd.append(input_paths)

    try:
        os.chdir(output_folder)  # export curves in temp_dir
        print(f'  calling autolevels {" ".join(cmd)}')
        error = al.main(callback=callback, loaded_model=loaded_model, argv=cmd, viewport=viewport)
        print(f'autolevels returned {error}')
        return (False, error) if error else (True, _("AutoLevels processing complete"))
    except Exception as e:
        return False, f'AutoLevels: "{e}"'
