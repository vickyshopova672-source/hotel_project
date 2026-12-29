import { MutationCache, QueryCache, QueryClient } from "@tanstack/react-query";

import type { CurrentUser } from "../api/client";
import { isNotAuthenticated } from "../api/errors";
import { currentUserKey } from "../auth/hooks";
import i18n from "../i18n";

/** When any request finds the session expired, mark the user as logged out;
 *  the route guard then shows the login page. */
export function createQueryClient(): QueryClient {
  const onError = (error: unknown) => {
    if (isNotAuthenticated(error)) {
      queryClient.setQueryData<CurrentUser | null>(currentUserKey, null);
    }
  };

  const queryClient: QueryClient = new QueryClient({
    queryCache: new QueryCache({ onError }),
    mutationCache: new MutationCache({ onError }),
    defaultOptions: {
      queries: {
        retry: (failureCount, error) => !isNotAuthenticated(error) && failureCount < 2,
        refetchOnWindowFocus: false,
      },
    },
  });
  // Names and conditions come from the server already translated.
  i18n.on("languageChanged", () => void queryClient.invalidateQueries());
  return queryClient;
}
