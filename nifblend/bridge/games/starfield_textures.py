"""Blender image compatibility for signed Starfield normal textures."""

from pathlib import Path

from ...format.dds import normal_pixels, read_bc5_snorm


def load_signed_normal(path, *, bpy):
    """Return a packed float normal image, or None when native decoding should be used."""
    if not path or Path(path).suffix.lower() != ".dds":
        return None
    with Path(path).open("rb") as stream:
        signed = read_bc5_snorm(stream)
    if signed is None:
        return None
    pixels = normal_pixels(signed)
    image = bpy.data.images.new(
        name=Path(path).stem + "_OpenGL",
        width=pixels.shape[1],
        height=pixels.shape[0],
        alpha=True,
        float_buffer=True,
    )
    try:
        image.colorspace_settings.name = "Non-Color"
        image.pixels.foreach_set(pixels.reshape(-1))
        image.update()
        image["nifblend_source_dds"] = str(path)
        image.pack()
    except Exception:
        bpy.data.images.remove(image)
        raise
    return image
