from django.core.exceptions import ValidationError


def validate_image_size(f):
    if f.size > 3 * 1024 * 1024:
        raise ValidationError("Image is too big. Maximum size is 3 MB.")
