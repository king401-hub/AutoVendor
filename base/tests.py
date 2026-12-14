from pathlib import Path

from django.conf import settings
from django.test import TestCase


class PublicFilesTests(TestCase):
    def test_private_files_cannot_be_downloaded(self):
        for path in ("manage.py", "Autovendor/settings.py", "db.sqlite3", ".secret_key", ".git/config",
                     "cars/../db.sqlite3", "cars/../manage.py", "profile_pics/..%2F.secret_key"):
            self.assertEqual(self.client.get("/" + path).status_code, 404, path)

    def test_debug_is_off_and_key_is_not_the_old_public_one(self):
        self.assertFalse(settings.DEBUG)
        self.assertNotIn("django-insecure", settings.SECRET_KEY)

    def test_stylesheets_and_uploaded_images_are_served(self):
        for path in ("/static/css/style.css", "/static/showroom/login-scene.js", "/static/admin/css/base.css"):
            self.assertEqual(self.client.get(path).status_code, 200, path)
        image = next(Path(settings.MEDIA_ROOT, "profile_pics").glob("*.jpg"))
        self.assertEqual(self.client.get(f"/profile_pics/{image.name}").status_code, 200)
