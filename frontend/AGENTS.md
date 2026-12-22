# Frontend rules

React 19, TypeScript, Vite, Mantine 9, TanStack Query, i18next, React Router. Tests: Vitest and Testing Library.

| Folder                     | Responsibility                                                                              |
| -------------------------- | ------------------------------------------------------------------------------------------- |
| `src/api/`                 | typed client. `schema.d.ts` is generated, never edit it                                     |
| `src/crud/`                | generic list, record page, form dialog, history. Use it before writing a screen of your own |
| `src/modules/<module>/`    | `api.ts` (requests), screens, tests                                                         |
| `src/auth/`                | session, rights, route guards                                                               |
| `src/i18n/locales/`        | `bg.ts` is the reference; `en.ts` must have the same keys, TypeScript checks it             |
| `src/app/routes.tsx`       | which address shows which screen and which right it needs                                   |
| `src/layout/navigation.ts` | the menu                                                                                    |

## Rules

- Server data goes through TanStack Query and the functions in `api.ts`. No `fetch` in components.
- Every visible text comes from `t("...")`. Names of fields, choices and rights come from `useLabels` / `useChoices`.
  Backend errors are translated by their `code` with `useErrorMessage`.
- Format dates and money with `useLabels()` (`formatDate`, `formatMoney`), never by hand.
- Hide what the user has no right for with `usePermissions()`. The real check is on the server.
- The frontend shows what the server calculated. It does not repeat business rules.
- A list screen is `ResourcePage` with a resource from `makeResource`, columns and a form in `FormModal`. A record with tabs
  is `RecordPage`; `?tab=<key>` opens a tab.
- A change goes through `useAction` or `FormModal`: they show the errors and refresh the lists.
- For a searchable list of records use `components/ListSelect`: a plain `Select` clears what was typed without a word.
- `NumberInput` accepts a comma and a point, also when pasted (set in `src/app/theme.ts`). Do not replace it with a text field.
- Do not call `setState` directly in an effect (ESLint refuses it). To start a component again, change its `key`.
- A form that is filled in from a request must not be reset when the request is repeated: see `GuestForm.tsx`.
- Every control has a label, also for screen readers: tests find elements by role and name.

After a change of the API: `npm run api:generate`, and commit both generated files. It must print no warnings.

## Tests

`src/test/utils.tsx` has a fake server: `mockApi({"GET /api/v1/...": () => json(...)})` and `renderApp(path)`. Test what the
user sees and what was sent. `apiError(code, status, details)` is the form of an error.
