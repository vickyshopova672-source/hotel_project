from rest_framework.permissions import SAFE_METHODS, BasePermission

# For ``action_permissions``: any logged-in user.
ANY_USER = "*"


class ModulePermission(BasePermission):
    """Checks the user's role permissions: ``<module>.view`` to read, ``<module>.manage`` to write.

    The view declares ``permission_module``. Exceptions per action go in
    ``action_permissions = {"action": "module.code"}``.
    A view without ``permission_module`` is refused, so it cannot be left open by mistake.
    """

    def has_permission(self, request, view) -> bool:
        code = getattr(view, "action_permissions", {}).get(getattr(view, "action", None))
        if code is None:
            module = getattr(view, "permission_module", None)
            if not module:
                return False
            code = f"{module}.{'view' if request.method in SAFE_METHODS else 'manage'}"
        return code == ANY_USER or request.user.has_permission(code)
