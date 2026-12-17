import gettext
from PyQt6.QtCore import QLocale
from retroshine.utils.packaging import resource_path

def init_gettext():
    locale = QLocale.system()
    language_code = locale.name()  # e.g., "de_DE"
    language = language_code.split('_')[0]

    locale_path = resource_path("_internal/locale")

    translation = gettext.translation(
        "retroshine",
        localedir=locale_path,
        languages=[language, language_code],
        fallback=True
    )

    # Optional: install to builtins, but explicit imports (Step 3) are safer.
    #translation.install()
    return translation.gettext

# Initialize immediately when this module is first imported
_ = init_gettext()