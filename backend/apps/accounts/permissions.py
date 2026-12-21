from rest_framework.permissions import BasePermission


class AccountReady(BasePermission):
    """Blocks the API while the user must change their password or set up the two-step login.

    Views that must stay reachable (me, change password, logout) set
    ``allow_when_password_change_required = True``; those that set up the second step set
    ``allow_when_two_factor_missing = True``.
    """

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return True  # IsAuthenticated decides about anonymous users
        if getattr(view, "allow_when_password_change_required", False):
            return True
        if user.must_change_password:
            self.message = "You must change your password before continuing."
            self.code = "password_change_required"
            return False
        if user.must_set_up_two_factor and not getattr(view, "allow_when_two_factor_missing", False):
            self.message = "You must set up the two-step login before continuing."
            self.code = "two_factor_setup_required"
            return False
        return True
