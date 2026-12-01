"""
Saving and deleting product images.

Locally the files go to app/static/uploads/products/ and the database stores
a URL like /static/uploads/products/<random>.jpg
(On the deployed site this file will upload to Cloudinary instead.)
"""
import os
import uuid

from flask import current_app

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
MAX_IMAGES_PER_PRODUCT = 5
UPLOAD_SUBFOLDER = "uploads/products"   # inside app/static


def has_allowed_extension(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def looks_like_image(file_storage):
    """
    Check the first bytes of the file (its "magic number"), not just the name,
    so a renamed .exe or .html file cannot be uploaded as product.jpg.
    """
    head = file_storage.stream.read(12)
    file_storage.stream.seek(0)          # rewind so the file can still be saved
    is_jpeg = head[:3] == b"\xff\xd8\xff"
    is_png = head[:8] == b"\x89PNG\r\n\x1a\n"
    is_webp = head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    return is_jpeg or is_png or is_webp


def save_product_image(file_storage):
    """Save one uploaded image and return the URL to store in product_images.url."""
    ext = file_storage.filename.rsplit(".", 1)[1].lower()
    filename = f"{uuid.uuid4().hex}.{ext}"      # random name: no clashes, no user-controlled paths
    folder = os.path.join(current_app.static_folder, UPLOAD_SUBFOLDER)
    os.makedirs(folder, exist_ok=True)
    file_storage.save(os.path.join(folder, filename))
    return f"/static/{UPLOAD_SUBFOLDER}/{filename}"


def delete_product_image(url):
    """Delete the file behind a URL that save_product_image() returned."""
    prefix = f"/static/{UPLOAD_SUBFOLDER}/"
    if not url.startswith(prefix):
        return
    filename = os.path.basename(url)            # never trust a path from the database blindly
    path = os.path.join(current_app.static_folder, UPLOAD_SUBFOLDER, filename)
    if os.path.isfile(path):
        os.remove(path)
