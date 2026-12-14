import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { CurrentUser } from "../api/client";
import { applyProfileLanguage } from "../i18n";
import * as authApi from "./api";

export const currentUserKey = ["auth", "me"] as const;

export function useCurrentUser() {
  return useQuery({
    queryKey: currentUserKey,
    queryFn: authApi.fetchCurrentUser,
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}

export function useLogin() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ email, password }: { email: string; password: string }) => authApi.login(email, password),
    onSuccess: (user) => {
      queryClient.clear(); // nothing cached from a previous user may survive
      queryClient.setQueryData<CurrentUser | null>(currentUserKey, user);
      applyProfileLanguage(user.language);
    },
  });
}

export function useLogout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: authApi.logout,
    onSettled: () => {
      queryClient.clear();
      queryClient.setQueryData<CurrentUser | null>(currentUserKey, null);
    },
  });
}

export function useChangePassword() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ current, next }: { current: string; next: string }) =>
      authApi.changePassword(current, next),
    onSuccess: () => {
      queryClient.setQueryData<CurrentUser | null>(currentUserKey, (user) =>
        user ? { ...user, must_change_password: false } : user,
      );
    },
  });
}

export function useSuperadminRecovery() {
  return useMutation({
    mutationFn: ({ code, password }: { code: string; password: string }) =>
      authApi.recoverSuperadmin(code, password),
  });
}
