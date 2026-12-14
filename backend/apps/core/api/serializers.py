from rest_framework import serializers


class HistoryChangeSerializer(serializers.Serializer):
    field = serializers.CharField()
    old = serializers.JSONField(allow_null=True)
    new = serializers.JSONField(allow_null=True)


class HistoryEntrySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    type = serializers.ChoiceField(choices=["created", "changed", "deleted", "restored"])
    at = serializers.DateTimeField()
    user = serializers.CharField(allow_null=True)
    changes = HistoryChangeSerializer(many=True)
