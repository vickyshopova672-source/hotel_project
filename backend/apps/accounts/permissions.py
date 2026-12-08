from rest_framework.permissions import BasePermission


class PasswordChangeNotPending(BasePermission):
    """Blocks the API while the user must change their password.

    Views that must stay reachable (me, change password, logout) set
    ``allow_when_password_change_required = True``.
    """

    message = "You must change your password before continuing."
    code = "password_change_required"

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return True  # IsAuthenticated decides about anonymous users
        if getattr(view, "allow_when_password_change_required", False):
            return True
        return not getattr(user, "must_change_password", False)
