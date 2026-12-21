from rest_framework import serializers

from apps.accounts.models import Role, User


class RoleRefSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)

    class Meta:
        model = Role
        fields = ["id", "name"]
        read_only_fields = fields


class RoleSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    permissions = serializers.ListField(child=serializers.CharField(max_length=100))
    user_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Role
        fields = ["id", "name", "description", "permissions", "user_count", "is_deleted"]
        read_only_fields = ["is_deleted"]


class UserSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    full_name = serializers.CharField(source="get_full_name", read_only=True)
    roles = RoleRefSerializer(many=True, read_only=True)
    role_ids = serializers.SlugRelatedField(
        slug_field="public_id",
        source="role_list",
        queryset=Role.objects.all(),
        many=True,
        write_only=True,
        required=False,
    )
    is_superadmin = serializers.BooleanField(read_only=True)
    is_locked = serializers.BooleanField(read_only=True)
    has_two_factor = serializers.BooleanField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "full_name",
            "phone",
            "language",
            "is_active",
            "roles",
            "role_ids",
            "is_superadmin",
            "is_locked",
            "has_two_factor",
            "must_change_password",
            "last_login",
            "created_at",
            "is_deleted",
        ]
        read_only_fields = ["must_change_password", "last_login", "created_at", "is_deleted"]


class UserCreateSerializer(UserSerializer):
    password = serializers.CharField(max_length=256, trim_whitespace=False, write_only=True)

    class Meta(UserSerializer.Meta):
        fields = [*UserSerializer.Meta.fields, "password"]


class ResetPasswordSerializer(serializers.Serializer):
    password = serializers.CharField(max_length=256, trim_whitespace=False)


class PermissionModuleSerializer(serializers.Serializer):
    module = serializers.CharField()
    permissions = serializers.ListField(child=serializers.CharField())
