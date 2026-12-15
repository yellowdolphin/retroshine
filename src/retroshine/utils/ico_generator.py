from PIL import Image
import os
from pathlib import Path

def create_multi_resolution_ico(master_image_path, output_path):
    """
    Create a multi-resolution ICO file from a master PNG image.

    Args:
        master_image_path (str): Path to the master PNG image
        output_path (str): Path where to save the ICO file
    """
    # Define standard Windows icon sizes
    icon_sizes = [
        (16, 16),  # Small icons
        (24, 24),  # Taskbar icons
        (32, 32),  # Standard icons
        (48, 48),  # Large icons
        (64, 64),  # High DPI icons
        (128, 128),  # High DPI icons
        (256, 256)  # Very high DPI icons
    ]

    try:
        img = Image.open(master_image_path)
        img = img.convert('RGBA')  # Ensure it has alpha channel

        img.save(
            output_path,
            format='ICO',
            sizes=icon_sizes
        )

        print(f"Successfully created multi-resolution ICO file at {output_path}")
        return True

    except Exception as e:
        print(f"Error creating ICO file: {e}")
        return False

if __name__ == "__main__":
    icon_dir = Path('resources/icons')
    master_image = icon_dir / "icon256.png"
    output_ico = icon_dir / "retroshine.ico"

    if not os.path.exists(master_image):
        print(f"Error: Master image not found at {master_image}")
    else:
        create_multi_resolution_ico(master_image, output_ico)