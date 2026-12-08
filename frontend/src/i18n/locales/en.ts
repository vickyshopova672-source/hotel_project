import type { Messages } from "./bg";

const en: Messages = {
  app: {
    name: "Hotel System",
  },
  common: {
    save: "Save",
    cancel: "Cancel",
    loading: "Loading…",
    language: "Language",
    back: "Back",
  },
  languages: {
    bg: "Български",
    en: "English",
  },
  nav: {
    dashboard: "Dashboard",
  },
  user: {
    menu: "User menu",
    changePassword: "Change password",
    logout: "Log out",
    superadmin: "Superadmin",
  },
  login: {
    title: "Sign in",
    email: "E-mail",
    password: "Password",
    submit: "Sign in",
  },
  password: {
    title: "Change password",
    forcedNotice: "You must change your password before continuing.",
    current: "Current password",
    new: "New password",
    confirm: "Repeat new password",
    mismatch: "Passwords do not match.",
    hint: "At least 12 characters. Avoid common words and digits only.",
    changed: "Password changed.",
  },
  recovery: {
    title: "Superadmin recovery",
    intro: "Enter the one-time code from the database administrator and a new password.",
    code: "Recovery code",
    submit: "Recover",
    success: "The superadmin password was changed. All old sessions were ended.",
    toLogin: "Go to sign in",
  },
  dashboard: {
    title: "Welcome, {{name}}",
    intro: "The system modules will appear here in the next steps.",
  },
  notFound: {
    title: "Page not found",
    home: "Go to start",
  },
  validation: {
    required: "This field is required.",
    email: "Invalid e-mail address.",
  },
  errors: {
    invalid_credentials: "Wrong e-mail or password, or the account is temporarily locked.",
    not_authenticated: "Your session has expired. Please sign in again.",
    permission_denied: "You are not allowed to do this.",
    password_change_required: "You must change your password.",
    wrong_current_password: "The current password is not correct.",
    password_unchanged: "The new password must differ from the current one.",
    invalid_recovery_code: "The code is invalid or has expired.",
    superadmin_missing: "There is no superadmin. Create one on the server.",
    throttled: "Too many attempts. Try again later.",
    validation_error: "Please check the entered data.",
    network_error: "Cannot reach the server.",
    server_error: "A server error occurred.",
    unknown_error: "An unexpected error occurred.",
  },
};

export default en;
