import { Alert, Center, Loader } from "@mantine/core";
import { useTranslation } from "react-i18next";
import { Navigate, Outlet, useLocation } from "react-router";

import type { CurrentUser } from "../api/client";
import { useCurrentUser } from "./hooks";
import { usePermissions } from "./permissions";

export const CHANGE_PASSWORD_PATH = "/change-password";
export const TWO_FACTOR_PATH = "/two-step-login";

/** The only page the user may open until they do what it asks for. */
export function requiredPage(user: CurrentUser): string | null {
  if (user.must_change_password) return CHANGE_PASSWORD_PATH;
  return user.must_set_up_two_factor ? TWO_FACTOR_PATH : null;
}

function FullPageLoader() {
  return (
    <Center h="100vh">
      <Loader />
    </Center>
  );
}

/** Only for logged-in users; sends them to a required page first. */
export function RequireAuth() {
  const { data: user, isPending } = useCurrentUser();
  const location = useLocation();

  if (isPending) return <FullPageLoader />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  const required = requiredPage(user);
  if (required && location.pathname !== required) return <Navigate to={required} replace />;
  return <Outlet />;
}

/** For the pages of a module; used inside RequireAuth. */
export function RequirePermission({ code }: { code: string }) {
  const { t } = useTranslation();
  const can = usePermissions();
  if (!can(code)) {
    return (
      <Alert color="yellow" role="alert">
        {t("errors.permission_denied")}
      </Alert>
    );
  }
  return <Outlet />;
}

/** Only for visitors (the login page); logged-in users go to the start page. */
export function GuestOnly() {
  const { data: user, isPending } = useCurrentUser();
  if (isPending) return <FullPageLoader />;
  if (user) return <Navigate to="/" replace />;
  return <Outlet />;
}
