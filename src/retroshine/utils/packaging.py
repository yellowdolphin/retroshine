import sys
from pathlib import Path

def resource_path(relative_path):
    """
    Get absolute path to resource, works for dev and for PyInstaller/MSIX.

    Returns Path or None
    """
    relative_path = Path(relative_path)

    if hasattr(sys, '_MEIPASS'):
        # _MEIPASS contains the binary and _internal folder
        base_path = Path(sys._MEIPASS)
    else:
        # Normal development: before packaging, there is no _MEIPASS
        base_path = Path(__file__).resolve().parents[3]

        if relative_path.parts and relative_path.parts[0] == "locale":
            relative_path = (
                Path("translations") / "mo"
            ).joinpath(*relative_path.parts[1:])

    path = base_path / relative_path

    if (
        relative_path.parent == Path("exiftool")
        and relative_path.name in {"exiftool", "exiftool.exe"}
    ):
        # Support an executable directly inside exiftool/.
        if path.is_file():
            return path

        # Otherwise search extracted subfolders at any depth.
        return next(
            (
                candidate
                for candidate in sorted(
                    path.parent.rglob(path.name)
                )
                if candidate.is_file()
            ),
            None,
        )

    return path