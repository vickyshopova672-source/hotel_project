from rest_framework import serializers

from apps.accounts.models import User


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(max_length=256, trim_whitespace=False)
    code = serializers.CharField(
        max_length=20, required=False, allow_blank=True, help_text="Only after the error two_factor_required."
    )


class PasswordSerializer(serializers.Serializer):
    password = serializers.CharField(max_length=256, trim_whitespace=False)


class CodeSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=20)


class PasswordAndCodeSerializer(PasswordSerializer, CodeSerializer):
    pass


class TwoFactorStateSerializer(serializers.Serializer):
    enabled = serializers.BooleanField(help_text="The login asks for a code.")
    required = serializers.BooleanField(help_text="By the settings of the server; it cannot be turned off.")
    recovery_codes_left = serializers.IntegerField()


class TwoFactorSetupSerializer(serializers.Serializer):
    secret = serializers.CharField(help_text="For typing by hand.")
    qr_code = serializers.CharField(help_text="SVG")


class RecoveryCodesSerializer(serializers.Serializer):
    recovery_codes = serializers.ListField(child=serializers.CharField(), help_text="Shown only now.")


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(max_length=256, trim_whitespace=False)
    new_password = serializers.CharField(max_length=256, trim_whitespace=False)


class SuperadminRecoverySerializer(serializers.Serializer):
    code = serializers.CharField(max_length=200)
    new_password = serializers.CharField(max_length=256, trim_whitespace=False)


class CurrentUserSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    full_name = serializers.CharField(source="get_full_name", read_only=True)
    is_superadmin = serializers.BooleanField(read_only=True)
    has_two_factor = serializers.BooleanField(read_only=True)
    must_set_up_two_factor = serializers.BooleanField(read_only=True)
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "full_name",
            "language",
            "is_superadmin",
            "must_change_password",
            "has_two_factor",
            "must_set_up_two_factor",
            "permissions",
        ]
        read_only_fields = fields

    def get_permissions(self, user: User) -> list[str]:
        return sorted(user.permission_codes)
