from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

from .context import acting_as


class CurrentUserMiddleware:
    """Expose ``request.user`` to the model layer (created_by / updated_by / deleted_by).

    ``request.user`` is a lazy object, so the user is only loaded when a model
    actually needs it.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        with acting_as(getattr(request, "user", None)):
            return self.get_response(request)
