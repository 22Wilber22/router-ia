import base64
import io
from PIL import Image, ImageOps, ImageTk


def prepare(source):
    image = source if isinstance(source, Image.Image) else Image.open(source)
    if image.width*image.height > 40000000:
        raise ValueError("La imagen supera 40 megapíxeles.")
    image = ImageOps.exif_transpose(image).convert("RGBA")
    image.thumbnail((2048,2048))
    output = io.BytesIO()
    image.save(output, format="PNG")
    if output.tell()>5_000_000:
        raise ValueError("La imagen supera 5 MB. Prueba con un recorte.")
    image.thumbnail((44,36))
    return base64.b64encode(output.getvalue()).decode(), ImageTk.PhotoImage(image)
