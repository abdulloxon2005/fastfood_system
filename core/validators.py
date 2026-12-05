from django.core.exceptions import ValidationError

MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB

# (kengaytma, fayl boshidagi "magic" baytlar)
_SIGNATURES = {
    'jpg': (b'\xff\xd8\xff',),
    'jpeg': (b'\xff\xd8\xff',),
    'png': (b'\x89PNG\r\n\x1a\n',),
    'gif': (b'GIF87a', b'GIF89a'),
    'webp': (b'RIFF',),
}


def validate_image_file(f):
    """Faqat haqiqiy rasm (jpg/png/gif/webp), 5 MB gacha. SVG/HTML va boshqa fayllar rad etiladi."""
    name = (getattr(f, 'name', '') or '').lower()
    ext = name.rsplit('.', 1)[-1] if '.' in name else ''
    if ext not in _SIGNATURES:
        raise ValidationError("Faqat rasm yuklash mumkin: JPG, PNG, GIF yoki WEBP.")
    if f.size > MAX_IMAGE_BYTES:
        raise ValidationError("Rasm hajmi 5 MB dan oshmasin.")
    pos = f.tell() if hasattr(f, 'tell') else 0
    f.seek(0)
    head = f.read(12)
    f.seek(pos)
    ok = any(head.startswith(sig) for sig in _SIGNATURES[ext])
    if ext == 'webp':
        ok = head[:4] == b'RIFF' and head[8:12] == b'WEBP'
    if not ok:
        raise ValidationError("Fayl mazmuni rasm emas yoki kengaytmaga mos kelmaydi.")
