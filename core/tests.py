import datetime

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from .models import Employee, LoginAttempt
from .validators import validate_image_file


class LoginThrottleTests(TestCase):
    def setUp(self):
        self.emp = Employee.objects.create(first_name='A', last_name='B', phone='+998 90 123 45 67', role='seller')
        self.emp.set_password('good1234'); self.emp.save()

    def bad(self, n):
        for _ in range(n):
            r = self.client.post('/login/', {'username': '998901234567', 'password': 'xato'})
        return r

    def test_nine_failures_still_allowed(self):
        self.bad(9)
        r = self.client.post('/login/', {'username': '998901234567', 'password': 'good1234'})
        self.assertEqual(r.status_code, 302)

    def test_tenth_failure_blocks_even_correct_password(self):
        r = self.bad(10)
        self.assertIn('5 daqiqa', r.content.decode())
        r = self.client.post('/login/', {'username': '998901234567', 'password': 'good1234'})
        self.assertEqual(r.status_code, 429)

    def test_block_expires_after_five_minutes(self):
        self.bad(10)
        LoginAttempt.objects.update(blocked_until=timezone.now() - datetime.timedelta(seconds=1))
        r = self.client.post('/login/', {'username': '998901234567', 'password': 'good1234'})
        self.assertEqual(r.status_code, 302)

    def test_block_is_per_ip_too(self):
        self.bad(10)
        r = self.client.post('/login/', {'username': '900000000', 'password': 'x'})  # boshqa raqam, o'sha IP
        self.assertEqual(r.status_code, 429)


class ImageValidatorTests(TestCase):
    def f(self, name, data):
        return SimpleUploadedFile(name, data)

    def test_accepts_real_images(self):
        validate_image_file(self.f('a.png', b'\x89PNG\r\n\x1a\n' + b'0' * 20))
        validate_image_file(self.f('a.JPG', b'\xff\xd8\xff\xe0' + b'0' * 20))
        validate_image_file(self.f('a.webp', b'RIFF\x00\x00\x00\x00WEBP' + b'0' * 20))

    def test_rejects_html_svg_and_fakes(self):
        for name, data in [('x.html', b'<script>alert(1)</script>'), ('x.svg', b'<svg onload=alert(1)>'),
                           ('x.png', b'<script>alert(1)</script>'), ('x.jpg.html', b'\xff\xd8\xff')]:
            with self.assertRaises(ValidationError):
                validate_image_file(self.f(name, data))

    def test_rejects_big_file(self):
        with self.assertRaises(ValidationError):
            validate_image_file(self.f('a.png', b'\x89PNG\r\n\x1a\n' + b'0' * (5 * 1024 * 1024)))
