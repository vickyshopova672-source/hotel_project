from rest_framework import serializers


class PublicIdRelatedField(serializers.SlugRelatedField):
    """A related record given by its public id.

    ``scope`` is ``function(user) -> queryset``: the records the user may refer to.
    A record outside it is reported as non-existing.
    """

    def __init__(self, *, scope=None, **kwargs):
        self.scope = scope
        super().__init__(slug_field="public_id", **kwargs)

    def get_queryset(self):
        request = self.context.get("request")
        if self.scope and request is not None and request.user.is_authenticated:
            return self.scope(request.user).alive()
        return super().get_queryset()


class CreateOnlyFieldsMixin:
    """Fields in ``Meta.create_only_fields`` cannot be changed later (e.g. the parent record)."""

    def get_fields(self):
        fields = super().get_fields()
        if self.instance is not None:
            for name in getattr(self.Meta, "create_only_fields", ()):
                fields[name].read_only = True
        return fields
