"""Keeps uploaded pictures in the database.

The host's disk is wiped on every restart and deploy, so a photo saved as a file would be lost
while its car stayed listed. Pictures saved here live wherever the data lives.
"""
import io
import mimetypes

from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.http import HttpResponse
from django.views.static import serve
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_SIDE = 1600  # pixels; larger photos are scaled down to save database space


def _stored(name):
    from .models import StoredImage  # the storage is built before the models are loaded
    return StoredImage.objects.filter(name=name)


def _shrink(data):
    """Re-encodes an upload, which also proves it is an image and drops its location metadata."""
    try:
        image = Image.open(io.BytesIO(data))
        kind = image.format
        image = ImageOps.exif_transpose(image)
        image.thumbnail((MAX_SIDE, MAX_SIDE))
        out = io.BytesIO()
        image.save(out, format=kind)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as error:
        raise SuspiciousFileOperation('The upload is not a picture that can be read.') from error
    return out.getvalue()


class DatabaseStorage(Storage):
    def _save(self, name, content):
        from .models import StoredImage
        name = name.replace('\\', '/')
        content.seek(0)
        StoredImage.objects.create(
            name=name,
            data=_shrink(content.read()),
            content_type=mimetypes.guess_type(name)[0] or 'application/octet-stream',
        )
        return name

    def _open(self, name, mode='rb'):
        image = _stored(name).first()
        if image is None:
            raise FileNotFoundError(name)
        return ContentFile(bytes(image.data), name=name)

    def exists(self, name):
        return _stored(name).exists()

    def delete(self, name):
        _stored(name).delete()

    def size(self, name):
        image = _stored(name).first()
        if image is None:
            raise FileNotFoundError(name)
        return len(image.data)

    def url(self, name):
        return settings.MEDIA_URL + name.replace('\\', '/')


def serve_upload(request, path):
    image = _stored(path).first()
    if image is None:  # pictures that are part of the code, such as the ones in profile_pics/
        return serve(request, path, document_root=settings.MEDIA_ROOT)
    response = HttpResponse(bytes(image.data), content_type=image.content_type)
    response['Cache-Control'] = 'public, max-age=86400'
    return response
