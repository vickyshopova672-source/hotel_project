import { Alert, Center, Loader } from "@mantine/core";
import { useTranslation } from "react-i18next";
import { Navigate, Outlet, useLocation } from "react-router";

import { useCurrentUser } from "./hooks";
import { usePermissions } from "./permissions";

export const CHANGE_PASSWORD_PATH = "/change-password";

function FullPageLoader() {
  return (
    <Center h="100vh">
      <Loader />
    </Center>
  );
}

/** Only for logged-in users; forces the password change when required. */
export function RequireAuth() {
  const { data: user, isPending } = useCurrentUser();
  const location = useLocation();

  if (isPending) return <FullPageLoader />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (user.must_change_password && location.pathname !== CHANGE_PASSWORD_PATH) {
    return <Navigate to={CHANGE_PASSWORD_PATH} replace />;
  }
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
