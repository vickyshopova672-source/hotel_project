# accounts

Users, roles, login, two-step login, recovery of the superadmin. Screens: `src/modules/users`, `src/modules/roles`,
`src/pages`, `src/auth`.

## Rules

* There is exactly one superadmin; the database guarantees it (`superadmin_flag`). They may do everything and are created with
  `bootstrap_superadmin`, never from the screens. Others cannot change them.
* Roles are sets of right codes. Rights are defined in code by each module. Nobody can give a right they do not have, manage a
  user or role with rights they do not have, or manage their own account. Any new way to change users must pass
  `require_can_manage()`.
* Login gives the same error for an unknown e-mail, a wrong password and a locked account. Do not make it more helpful.
  The account is locked for `LOGIN_LOCKOUT_MINUTES` after `LOGIN_MAX_ATTEMPTS` wrong attempts.
* A new user and a reset password are temporary: the password must be changed at the first login.
* Two-step login is TOTP without outside services. A code works once. Recovery codes are shown once and stored hashed.
  `TWO_FACTOR_REQUIRED` makes it obligatory; `AccountReady` then blocks the API until it is set up.
* Changing or resetting a password ends the other sessions of the user.

## Recovery of the superadmin

Somebody with direct access to the database inserts the **hash** of a one-time code with a script in `docs/recovery/`; the
superadmin sets a new password with the code. It must not become a security hole: the code is short-lived
(`SUPERADMIN_RECOVERY_MAX_MINUTES`), used once, limited per address, logged, and nothing stored in the database is enough to
log in. The scripts and `hash_recovery_code()` must compute the same hash.

## Connections

`organizations` registers a rule with `register_manage_check`: a user cannot be managed by somebody with narrower access.
The Django admin has no login of its own.
