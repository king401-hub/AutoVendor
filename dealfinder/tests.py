import io
import zipfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import Deal, Search

AD = "2014 Toyota Camry LE tokunbo 6.9m location Lekki accident free"
CHAT = (f"12/03/2026, 10:00 - Bola: {AD}\n12/03/2026, 10:05 - Tunde: {AD}\n"
        "12/03/2026, 10:06 - Ade: good morning everyone\n")


class DealFinderTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("a@example.com", "a@example.com", "pw-Long-1234")
        self.client.force_login(self.user)

    def add(self, **data):
        return self.client.post(reverse("deals"), {"action": "advert", **data}, follow=True)

    def test_sign_in_is_required_and_next_returns_here(self):
        self.client.logout()
        r = self.client.get("/deals/")
        self.assertRedirects(r, "/login/?next=/deals/")
        r = self.client.post("/login/", {"email": "a@example.com", "password1": "pw-Long-1234", "next": "/deals/"})
        self.assertEqual(r["Location"], "/deals/")

    def test_next_cannot_leave_the_site(self):
        self.client.logout()
        r = self.client.post("/login/", {"email": "a@example.com", "password1": "pw-Long-1234", "next": "https://evil.example/"})
        self.assertEqual(r["Location"], "/")

    def test_pasted_advert_is_matched_once(self):
        self.client.post("/deals/", {"action": "search", "name": "Camry", "models_wanted": "Camry", "budget_max": 10000000})
        r = self.add(text=AD)
        self.assertContains(r, "2014 Toyota Camry")
        self.assertContains(r, "₦6,900,000")
        self.assertTrue(Deal.objects.get().is_match)
        self.assertContains(self.add(text=AD), "Nothing new")
        self.assertEqual(Deal.objects.count(), 1)

    def test_search_added_later_scores_existing_deals(self):
        self.add(text=AD)
        self.assertIsNone(Deal.objects.get().score)
        self.client.post("/deals/", {"action": "search", "name": "Camry", "models_wanted": "Camry"})
        self.assertIsNotNone(Deal.objects.get().score)

    def test_chat_upload_flags_a_second_sender_and_ignores_chatter(self):
        r = self.add(chat=SimpleUploadedFile("WhatsApp Chat with Cars Lagos.txt", CHAT.encode()))
        self.assertContains(r, "May be the same car")
        self.assertEqual(Deal.objects.count(), 2)
        self.assertEqual(Deal.objects.first().group, "Cars Lagos")

    def test_zip_upload(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("_chat.txt", CHAT)
        self.add(chat=SimpleUploadedFile("chat.zip", buf.getvalue()))
        self.assertEqual(Deal.objects.count(), 2)

    def test_bad_inputs_are_explained(self):
        self.assertContains(self.add(chat=SimpleUploadedFile("x.zip", b"not a zip")), "could not be opened")
        self.assertContains(self.add(text=""), "Paste an advert")
        r = self.client.post("/deals/", {"action": "search", "name": "x", "budget_min": 5, "budget_max": 1})
        self.assertContains(r, "greater than maximum")

    def test_users_cannot_touch_each_others_deals(self):
        self.add(text=AD)
        deal = Deal.objects.get()
        other = get_user_model().objects.create_user("b@example.com", "b@example.com", "pw-Long-1234")
        self.client.force_login(other)
        self.assertNotContains(self.client.get("/deals/"), "6,900,000")
        self.assertEqual(self.client.post(f"/deals/{deal.pk}/delete/").status_code, 404)
        self.assertEqual(Deal.objects.count(), 1)
        self.assertFalse(Search.objects.exists())

    def test_advert_text_is_escaped(self):
        r = self.add(text=AD + " <script>alert(1)</script>")
        self.assertNotContains(r, "<script>alert(1)</script>")
