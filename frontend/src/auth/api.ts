import { api, type CurrentUser, unwrap } from "../api/client";
import { isNotAuthenticated } from "../api/errors";

/** The logged-in user, or null for a visitor. */
export async function fetchCurrentUser(): Promise<CurrentUser | null> {
  try {
    return await unwrap(api.GET("/api/v1/auth/me/"));
  } catch (error) {
    if (isNotAuthenticated(error)) return null;
    throw error;
  }
}

export function login(email: string, password: string): Promise<CurrentUser> {
  return unwrap(api.POST("/api/v1/auth/login/", { body: { email, password } }));
}

export async function logout(): Promise<void> {
  await unwrap(api.POST("/api/v1/auth/logout/"));
}

export async function changePassword(currentPassword: string, newPassword: string): Promise<void> {
  await unwrap(
    api.POST("/api/v1/auth/change-password/", {
      body: { current_password: currentPassword, new_password: newPassword },
    }),
  );
}

export async function recoverSuperadmin(code: string, newPassword: string): Promise<void> {
  await unwrap(api.POST("/api/v1/auth/superadmin-recovery/", { body: { code, new_password: newPassword } }));
}
