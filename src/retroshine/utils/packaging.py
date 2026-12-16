import sys
from pathlib import Path

def resource_path(relative_path):
    """
    Get absolute path to resource, works for dev and for PyInstaller/MSIX.

    Returns Path or None
    """
    if hasattr(sys, '_MEIPASS'):
        # _MEIPASS contains the binary and _internal folder
        base_path = Path(sys._MEIPASS).parent
    else:
        # Normal development
        base_path = Path(__file__).resolve().parent.parent.parent.parent
        relative_path = relative_path.replace('_internal/', '').replace('locale', 'translations/mo')
        if 'exiftool' in relative_path:
            # Match "latest" exiftool subfolder. Warning: lexical sorting might fail!
            path = base_path / relative_path
            executables = path.parent.glob(f'*/{path.name}')
            return sorted(executables)[-1] if executables else None
    return base_path / relative_path
