"""API for managing users and roles. Business rules are in ``user_services``."""

from django.db.models import Count, Q
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts import user_services
from apps.accounts.models import Role, User
from apps.core.api.viewsets import BaseModelViewSet
from apps.core.models import ALIVE
from apps.core.permission_registry import permission_modules

from .management_serializers import (
    PermissionModuleSerializer,
    ResetPasswordSerializer,
    RoleRefSerializer,
    RoleSerializer,
    UserCreateSerializer,
    UserSerializer,
)


class UserViewSet(BaseModelViewSet):
    queryset = User.all_objects.select_related("two_factor").prefetch_related("roles")
    serializer_class = UserSerializer
    permission_module = "users"
    action_permissions = {"assignable_roles": "users.manage"}
    search_fields = ["email", "first_name", "last_name", "phone"]
    filterset_fields = {"is_active": ["exact"], "roles__public_id": ["exact"]}
    ordering_fields = ["email", "first_name", "last_name", "last_login", "created_at", "is_active"]
    ordering = ["last_name", "first_name", "id"]

    def get_serializer_class(self):
        return UserCreateSerializer if self.action == "create" else UserSerializer

    def perform_create(self, serializer) -> None:
        data = dict(serializer.validated_data)
        serializer.instance = user_services.create_user(
            actor=self.request.user, request=self.request, roles=data.pop("role_list", []), **data
        )

    def perform_update(self, serializer) -> None:
        data = dict(serializer.validated_data)
        user = user_services.update_user(
            serializer.instance,
            actor=self.request.user,
            request=self.request,
            roles=data.pop("role_list", None),
            **data,
        )
        serializer.instance = User.objects.prefetch_related("roles").get(pk=user.pk)

    def perform_soft_delete(self, instance) -> None:
        user_services.delete_user(instance, actor=self.request.user)

    def perform_restore(self, instance) -> None:
        user_services.restore_user(instance, actor=self.request.user)

    @extend_schema(request=ResetPasswordSerializer, responses={204: None})
    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request, *args, **kwargs):
        data = ResetPasswordSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user_services.reset_password(
            self.get_object(), actor=request.user, request=request, **data.validated_data
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses={204: None})
    @action(detail=True, methods=["post"])
    def unlock(self, request, *args, **kwargs):
        user_services.unlock_user(self.get_object(), actor=request.user, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses={204: None})
    @action(detail=True, methods=["post"], url_path="reset-two-factor")
    def reset_two_factor(self, request, *args, **kwargs):
        user_services.reset_two_factor(self.get_object(), actor=request.user, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(responses={200: RoleRefSerializer(many=True)}, filters=False)
    @action(
        detail=False, methods=["get"], url_path="assignable-roles", pagination_class=None, filter_backends=[]
    )
    def assignable_roles(self, request, *args, **kwargs):
        """Roles the current user may give to others."""
        roles = user_services.assignable_roles(request.user)
        return Response(RoleRefSerializer(roles, many=True).data)


class RoleViewSet(BaseModelViewSet):
    queryset = Role.all_objects.annotate(user_count=Count("users", filter=Q(users__deleted_marker=ALIVE)))
    serializer_class = RoleSerializer
    permission_module = "roles"
    search_fields = ["name", "description"]
    ordering_fields = ["name", "user_count"]
    ordering = ["name", "id"]

    def perform_create(self, serializer) -> None:
        serializer.instance = user_services.create_role(actor=self.request.user, **serializer.validated_data)

    def perform_update(self, serializer) -> None:
        role = user_services.update_role(
            serializer.instance, actor=self.request.user, request=self.request, **serializer.validated_data
        )
        serializer.instance = self.queryset.all().get(pk=role.pk)

    def perform_soft_delete(self, instance) -> None:
        user_services.delete_role(instance, actor=self.request.user)

    def perform_restore(self, instance) -> None:
        user_services.restore_role(instance, actor=self.request.user)

    @extend_schema(responses={200: PermissionModuleSerializer(many=True)}, filters=False)
    @action(detail=False, methods=["get"], pagination_class=None, filter_backends=[])
    def permissions(self, request, *args, **kwargs):
        """Catalogue of all permissions, grouped by module, for the role editor."""
        catalogue = [{"module": m, "permissions": codes} for m, codes in permission_modules().items()]
        return Response(PermissionModuleSerializer(catalogue, many=True).data)
