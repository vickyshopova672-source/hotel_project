import { notifications } from "@mantine/notifications";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { ApiError } from "../api/errors";
import { useErrorMessage } from "../i18n/useErrorMessage";

interface Options {
  successMessage: string;
  onSuccess?: () => void;
  /** The caller shows the error itself (forms). */
  silentError?: boolean;
}

/** Run a change on the server, then refresh everything on screen.
 *  All active queries are refreshed, because records refer to each other
 *  (renaming a role changes the users list and may change the user's own rights). */
export function useAction<V>(action: (variables: V) => Promise<unknown>, options: Options) {
  const queryClient = useQueryClient();
  const errorMessage = useErrorMessage();
  return useMutation({
    mutationFn: action,
    onSuccess: () => {
      notifications.show({ color: "teal", message: options.successMessage });
      options.onSuccess?.();
      void queryClient.invalidateQueries();
    },
    onError: (error) => {
      if (options.silentError) return;
      const reasons = error instanceof ApiError && error.code === "validation_error" ? error.allMessages : [];
      notifications.show({ color: "red", message: reasons.join(" ") || errorMessage(error) });
    },
  });
}
