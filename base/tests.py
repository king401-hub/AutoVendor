import io
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image

from .models import Car, StoredImage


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


class CarListTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="seller", password="a-long-test-password")

    def photo(self, size=(2400, 1200)):
        data = io.BytesIO()
        Image.new("RGB", size, "red").save(data, "JPEG")
        return SimpleUploadedFile("camry.jpg", data.getvalue(), content_type="image/jpeg")

    def post(self, **changes):
        fields = {"name": "Camry", "brand": "Toyota", "year": 2015, "price": 250000000,
                  "contact_phone": "08000000000", "description": "Clean", "image": self.photo()}
        return self.client.post("/car_list/upload/", {**fields, **changes})

    def test_only_signed_in_people_can_post(self):
        self.assertEqual(self.post().status_code, 302)
        self.assertFalse(Car.objects.exists())

    def test_a_posted_car_is_listed_and_its_photo_is_kept_in_the_database(self):
        self.client.force_login(self.user)
        self.assertRedirects(self.post(), "/car_list/")
        car = Car.objects.get()
        self.assertEqual(car.seller, self.user)
        self.assertEqual(StoredImage.objects.get().name, car.image.name)
        self.assertContains(self.client.get("/car_list/"), "250,000,000")
        self.assertContains(self.client.get(f"/car_list/{car.pk}/"), "08000000000")
        # Sign-up stores the email as the username, so it must not appear on the public page.
        self.client.logout()
        self.assertNotContains(self.client.get(f"/car_list/{car.pk}/"), self.user.username)
        self.client.force_login(self.user)
        photo = self.client.get(car.image.url)
        self.assertEqual(photo["Content-Type"], "image/jpeg")
        self.assertEqual(Image.open(io.BytesIO(photo.content)).size, (1600, 800))

    def test_two_photos_with_one_name_are_both_kept(self):
        self.client.force_login(self.user)
        self.post()
        self.post()
        self.assertEqual(StoredImage.objects.count(), 2)

    def test_a_file_that_is_not_a_picture_is_refused(self):
        self.client.force_login(self.user)
        response = self.post(image=SimpleUploadedFile("x.jpg", b"<script>", content_type="image/jpeg"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Car.objects.exists())

    def test_bad_search_values_do_not_break_the_page(self):
        self.assertEqual(self.client.get("/car_list/?year=abc&min_price=x&max_price=1e9").status_code, 200)

    def test_sell_page_links_to_the_form(self):
        self.assertContains(self.client.get("/sell_car/"), "/car_list/upload/")

    def test_a_seller_can_edit_a_post_and_keep_or_replace_the_photo(self):
        self.client.force_login(self.user)
        self.post()
        car = Car.objects.get()
        first = car.image.name
        fields = {"name": "Corolla", "brand": "Toyota", "year": 2016, "price": 9000000,
                  "contact_phone": "08000000000", "description": "Clean"}
        self.assertContains(self.client.get(f"/car_list/{car.pk}/edit/"), "Save changes")
        self.assertRedirects(self.client.post(f"/car_list/{car.pk}/edit/", fields), f"/car_list/{car.pk}/")
        car.refresh_from_db()
        self.assertEqual((car.name, car.image.name, car.seller), ("Corolla", first, self.user))
        self.client.post(f"/car_list/{car.pk}/edit/", {**fields, "image": self.photo()})
        car.refresh_from_db()
        self.assertNotEqual(car.image.name, first)
        self.assertEqual([i.name for i in StoredImage.objects.all()], [car.image.name])

    def test_removing_asks_first_then_deletes_the_car_and_photo(self):
        self.client.force_login(self.user)
        self.post()
        car = Car.objects.get()
        self.assertContains(self.client.get(f"/car_list/{car.pk}/delete/"), "cannot be undone")
        self.assertTrue(Car.objects.exists())
        self.assertRedirects(self.client.post(f"/car_list/{car.pk}/delete/"), "/car_list/")
        self.assertFalse(Car.objects.exists())
        self.assertFalse(StoredImage.objects.exists())

    def test_nobody_else_can_edit_or_remove_a_post(self):
        self.client.force_login(self.user)
        self.post()
        car = Car.objects.get()
        pages = [f"/car_list/{car.pk}/edit/", f"/car_list/{car.pk}/delete/"]
        self.client.logout()
        for page in pages:
            self.assertEqual(self.client.post(page).status_code, 302)  # sent to sign in
        self.client.force_login(get_user_model().objects.create_user(username="other", password="a-long-test-password"))
        for page in pages:
            self.assertEqual(self.client.post(page).status_code, 404)
        self.assertNotContains(self.client.get("/car_list/"), pages[0])
        self.assertNotContains(self.client.get(f"/car_list/{car.pk}/"), pages[1])
        self.assertTrue(Car.objects.exists())
