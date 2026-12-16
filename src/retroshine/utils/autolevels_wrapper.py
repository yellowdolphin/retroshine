import os
from pathlib import Path
import autolevels as al
import gettext
from retroshine.utils.packaging import resource_path
from PyQt6.QtCore import QLocale

gettext.bindtextdomain("retroshine", resource_path("_internal/locale"))
gettext.textdomain("retroshine")
locale = QLocale.system()
language_code = locale.name()  # e.g. "de_DE"
language = language_code.split('_')[0]
locale_path = resource_path("_internal/locale")
translation = gettext.translation("retroshine", localedir=locale_path, languages=[language], fallback=True)
translation.install()
_ = translation.gettext


def process_image(input_path: str, input_folder: str, parameters: dict,
                  output_folder: str = None, output_suffix: str = None,
                  loaded_model = None,
                  callback: callable = None) -> tuple:
    """
    Process an image using autolevels with the given parameters.

    Args:
        input_path: Path(s) to input image(s) relative to input_folder
        input_folder: Input folder path
        parameters: Dictionary of parameters to pass to autolevels
        output_folder: Output folder path (optional)
        output_suffix: If passed, replaces Path(input_path).suffix
        callback: called to update batch processing of multiple files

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

    if "exiftool" in parameters:
        cmd.extend(["--exiftool", parameters["exiftool"]])

    # Saturation
    if "saturation" in parameters:
        cmd.extend(["--saturation", parameters["saturation"]])

    if "saturation_first" in parameters and parameters["saturation_first"]:
        cmd.append("--saturation-first")

    # Add outdir parameter (output or preview path)
    # If not specified, use input_folder (CLI otherwise uses ".", which does not make sense here)
    output_folder = output_folder or input_folder
    if Path(input_folder).is_absolute() and not Path(output_folder).is_absolute():
        output_folder = str(Path(input_folder) / output_folder)
    if output_folder:
        cmd.extend(["--outdir", output_folder])
        Path(output_folder).mkdir(parents=True, exist_ok=True)

    # Add suffix parameter
    if output_suffix:
        cmd.extend(["--outsuffix", output_suffix])

    # Add ICC profile parameter
    if "icc_profile" in parameters:
        cmd.extend(["--icc-profile", parameters["icc_profile"]])

    # Add input_path(s) as final argument
    cmd.append("--")
    if isinstance(input_path, list):
        cmd.extend(input_path)
    else:
        cmd.append(input_path)

    try:
        os.chdir(output_folder)  # export curves in temp_dir

        # print(f'  calling autolevels {" ".join(cmd)}')
        error = al.main(callback=callback, loaded_model=loaded_model, argv=cmd)
        return (False, error) if error else (True, _("AutoLevels processing complete"))
    except Exception as e:
        return False, _('AutoLevels error: {message}').format(message=str(e))
