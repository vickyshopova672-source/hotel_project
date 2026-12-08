from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

from .models import normalize_email


class EmailBackend(ModelBackend):
    """Login by e-mail (case-insensitive). Deleted and inactive users cannot log in."""

    def authenticate(self, request, username=None, password=None, email=None, **kwargs):
        login = normalize_email(email or username or kwargs.get(get_user_model().USERNAME_FIELD, ""))
        if not login or password is None:
            return None
        user = get_user_model().objects.filter(email=login).first()
        if user is None:
            # Run the hasher anyway so response time does not reveal whether the e-mail exists.
            get_user_model()().set_password(password)
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
