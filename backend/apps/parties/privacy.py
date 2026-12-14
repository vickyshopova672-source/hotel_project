"""Personal data of clients kept by other modules.

A module that stores such data registers a handler in ``AppConfig.ready()``, so that
anonymizing and exporting a client reach it, and this module does not depend on it.
"""

from typing import Protocol

from .models import Client


class PersonalData(Protocol):
    name: str

    def check_can_erase(self, client: Client) -> None:
        """Raises ``ConflictError`` if the data is still needed."""

    def erase(self, client: Client) -> None: ...

    def export(self, client: Client) -> list[dict]:
        """Values must be ready for JSON."""


_handlers: list[PersonalData] = []


def register_personal_data(handler: PersonalData) -> None:
    _handlers.append(handler)


def check_can_erase(client: Client) -> None:
    for handler in _handlers:
        handler.check_can_erase(client)


def erase(client: Client) -> None:
    for handler in _handlers:
        handler.erase(client)


def export(client: Client) -> dict[str, list[dict]]:
    return {handler.name: handler.export(client) for handler in _handlers}
