"""Catalogue of everything a role can allow.

Permissions are defined in code, because code is what enforces them. Each app
registers its own in ``AppConfig.ready()``; roles store the chosen codes.
Codes have the form ``<module>.<action>``, usually ``.view`` and ``.manage``.
"""

_registry: dict[str, list[str]] = {}


def register_permissions(module: str, *actions: str) -> None:
    _registry[module] = [f"{module}.{action}" for action in actions]


def permission_modules() -> dict[str, list[str]]:
    """Module -> codes, in registration order (for the role editor)."""
    return {module: list(codes) for module, codes in _registry.items()}


def all_permissions() -> frozenset[str]:
    return frozenset(code for codes in _registry.values() for code in codes)
