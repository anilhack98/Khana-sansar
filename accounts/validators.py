import os
from django.core.exceptions import ValidationError


ALLOWED_IMAGE_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.webp')
MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB


def allow_only_images_validator(value):
    ext = os.path.splitext(value.name)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError(
            f'Unsupported file extension "{ext}". Allowed: {", ".join(ALLOWED_IMAGE_EXTENSIONS)}'
        )
    if value.size > MAX_IMAGE_SIZE_BYTES:
        raise ValidationError('Image file size cannot exceed 5 MB.')
