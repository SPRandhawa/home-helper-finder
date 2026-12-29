from pathlib import PurePosixPath
from urllib.request import urlopen

import cloudinary
import cloudinary.api
import cloudinary.uploader
from cloudinary.exceptions import NotFound
from cloudinary.utils import cloudinary_url
from django.core.files.base import ContentFile, File
from django.core.files.storage import Storage


class CloudinaryStorage(Storage):
    def _split_name(self, name):
        path = PurePosixPath(name)
        extension = path.suffix.lstrip('.')
        public_id = str(path.with_suffix(''))
        return public_id, extension

    def _save(self, name, content):
        content.seek(0)
        path = PurePosixPath(name)
        response = cloudinary.uploader.upload(
            content,
            folder=str(path.parent) if str(path.parent) != '.' else '',
            resource_type='image',
            use_filename=True,
            unique_filename=True,
            overwrite=False,
        )
        public_id = response['public_id']
        extension = response.get('format') or path.suffix.lstrip('.')
        return f'{public_id}.{extension}'

    def exists(self, name):
        public_id, _ = self._split_name(name)
        try:
            cloudinary.api.resource(public_id, resource_type='image')
            return True
        except NotFound:
            return False

    def open(self, name, mode='rb'):
        if mode != 'rb':
            raise ValueError('CloudinaryStorage only supports binary read mode.')
        public_id, extension = self._split_name(name)
        url, _ = cloudinary_url(
            public_id,
            secure=True,
            resource_type='image',
            format=extension or None,
        )
        with urlopen(url) as response:
            data = response.read()
        return File(ContentFile(data, name=name), name=name)

    def url(self, name):
        public_id, extension = self._split_name(name)
        url, _ = cloudinary_url(
            public_id,
            secure=True,
            resource_type='image',
            format=extension or None,
        )
        return url

    def delete(self, name):
        public_id, _ = self._split_name(name)
        cloudinary.uploader.destroy(public_id, resource_type='image')

    def size(self, name):
        public_id, _ = self._split_name(name)
        resource = cloudinary.api.resource(public_id, resource_type='image')
        return resource.get('bytes', 0)
