import type { RouteObject } from "react-router";

import { CHANGE_PASSWORD_PATH, GuestOnly, RequireAuth, RequirePermission } from "../auth/guards";
import { AppLayout } from "../layout/AppLayout";
import { AuditPage } from "../modules/audit/AuditPage";
import { RolesPage } from "../modules/roles/RolesPage";
import { UsersPage } from "../modules/users/UsersPage";
import { ChangePasswordPage } from "../pages/ChangePasswordPage";
import { DashboardPage } from "../pages/DashboardPage";
import { LoginPage } from "../pages/LoginPage";
import { NotFoundPage } from "../pages/NotFoundPage";
import { SuperadminRecoveryPage } from "../pages/SuperadminRecoveryPage";

export const routes: RouteObject[] = [
  {
    element: <GuestOnly />,
    children: [{ path: "/login", element: <LoginPage /> }],
  },
  // Not linked anywhere: used only together with a code from the DBA (docs/recovery/).
  { path: "/recovery", element: <SuperadminRecoveryPage /> },
  {
    element: <RequireAuth />,
    children: [
      {
        element: <AppLayout />,
        children: [
          { index: true, element: <DashboardPage /> },
          { path: CHANGE_PASSWORD_PATH, element: <ChangePasswordPage /> },
          {
            element: <RequirePermission code="users.view" />,
            children: [{ path: "/users", element: <UsersPage /> }],
          },
          {
            element: <RequirePermission code="roles.view" />,
            children: [{ path: "/roles", element: <RolesPage /> }],
          },
          {
            element: <RequirePermission code="audit.view" />,
            children: [{ path: "/audit", element: <AuditPage /> }],
          },
        ],
      },
    ],
  },
  { path: "*", element: <NotFoundPage /> },
];
