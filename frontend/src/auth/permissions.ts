import { useCurrentUser } from "./hooks";

/** Returns `can(code)`. It only decides what to show; the backend enforces the rights. */
export function usePermissions(): (code: string) => boolean {
  const { data: user } = useCurrentUser();
  const granted = user?.permissions ?? [];
  return (code) => granted.includes(code);
}
