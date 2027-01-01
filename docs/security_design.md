# Security Design (version 1, SIMULATED data)

## Accounts and passwords
- Roles: administrator and technician. Accounts are created by an administrator (API) or by scripts/create_user.py.
- Passwords: at least 10 characters with a letter and a digit, at most 72 bytes (bcrypt limit), not equal to the username. Stored only as bcrypt hashes. Never logged, never returned by the API.
- The first administrator is created with scripts/create_user.py, which asks for the password with hidden input.

## Login and tokens
- POST /api/auth/login returns a signed token (JWT, HS256) valid for 60 minutes (setting access_token_minutes).
- The token holds only the user id and times. On every request the user is loaded from the database and must be active, so deactivating a user takes effect immediately and a role change applies at once.
- Unknown user, wrong password and inactive account all return the same message. A dummy hash is checked for unknown users so response time does not reveal which usernames exist.
- SECRET_KEY must be a random value of at least 32 characters in .env. The API refuses to issue or accept tokens otherwise. Changing it logs everybody out.
- Lockout: 5 failed logins for a username within 15 minutes blocks that username for the rest of the window.

## Permissions
| Area | Technician | Administrator |
|---|---|---|
| Dashboard, assets, alerts, priority queue, history | View | View |
| Maintenance schedules | Create, update, view | Create, update, view |
| Users (create, deactivate, change role, reset password) | No | Yes (not on own account for deactivate or demote) |
| Audit log | No | View |
| Data Import (next stage) | No | Yes |
Public: /api/health, /api/auth/login, /docs.

## Audit log
Logged with user id and IP address: login success and failure, password changes, user creation and changes, schedule creation and changes. Details never include passwords, hashes or tokens. Validation errors never echo submitted values.

## Limitations (state in the final report)
1. No HTTPS in local development. Production would need HTTPS, a secrets manager and a hardened deployment.
2. Tokens cannot be revoked before they expire, except by deactivating the user. There are no refresh tokens.
3. Changing a password does not end existing sessions.
4. Lockout can be abused to lock a username temporarily. It is a trade-off against password guessing.
5. There is no email password reset. An administrator resets passwords.
6. Any technician can edit any schedule.
7. The audit log is not tamper-proof: someone with database access can change it.
8. /docs is public in this prototype.

## Update (Stage G2): Data Import
Only administrators can use /api/imports. Uploads are limited in size, saved under a server-generated name (the client file name is never used as a path), checked for binary content and kept out of Git. Every import action is audited with the user id and never logs file contents. Commit requires an explicit confirmation of written permission.
