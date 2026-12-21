import { api, type CurrentUser, type Schemas, unwrap } from "../api/client";
import { isNotAuthenticated } from "../api/errors";

export type Credentials = Schemas["LoginRequest"];
export type TwoFactorState = Schemas["TwoFactorState"];
export type TwoFactorSetup = Schemas["TwoFactorSetup"];
export type PasswordAndCode = Schemas["PasswordAndCodeRequest"];

/** The logged-in user, or null for a visitor. */
export async function fetchCurrentUser(): Promise<CurrentUser | null> {
  try {
    return await unwrap(api.GET("/api/v1/auth/me/"));
  } catch (error) {
    if (isNotAuthenticated(error)) return null;
    throw error;
  }
}

export function login(credentials: Credentials): Promise<CurrentUser> {
  return unwrap(api.POST("/api/v1/auth/login/", { body: credentials }));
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

// Login with a code from the phone
export const fetchTwoFactor = () => unwrap(api.GET("/api/v1/auth/two-factor/"));

export const startTwoFactor = (password: string) =>
  unwrap(api.POST("/api/v1/auth/two-factor/setup/", { body: { password } }));

/** Returns the recovery codes: the server shows them only now. */
export const confirmTwoFactor = async (code: string) =>
  (await unwrap(api.POST("/api/v1/auth/two-factor/confirm/", { body: { code } }))).recovery_codes;

export const renewRecoveryCodes = async (body: PasswordAndCode) =>
  (await unwrap(api.POST("/api/v1/auth/two-factor/recovery-codes/", { body }))).recovery_codes;

export const turnOffTwoFactor = (body: PasswordAndCode) =>
  unwrap(api.POST("/api/v1/auth/two-factor/turn-off/", { body }));
