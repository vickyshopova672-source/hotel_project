from django.urls import path

from . import views

app_name = "auth"

urlpatterns = [
    path("csrf/", views.CsrfView.as_view(), name="csrf"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("me/", views.MeView.as_view(), name="me"),
    path("change-password/", views.ChangePasswordView.as_view(), name="change-password"),
    path("two-factor/", views.TwoFactorStateView.as_view(), name="two-factor"),
    path("two-factor/setup/", views.TwoFactorSetupView.as_view(), name="two-factor-setup"),
    path("two-factor/confirm/", views.TwoFactorConfirmView.as_view(), name="two-factor-confirm"),
    path(
        "two-factor/recovery-codes/",
        views.TwoFactorRecoveryCodesView.as_view(),
        name="two-factor-recovery-codes",
    ),
    path("two-factor/turn-off/", views.TwoFactorTurnOffView.as_view(), name="two-factor-turn-off"),
    path("superadmin-recovery/", views.SuperadminRecoveryView.as_view(), name="superadmin-recovery"),
]
