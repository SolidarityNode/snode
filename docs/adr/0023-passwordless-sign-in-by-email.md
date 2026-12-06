# 0023. Passwordless sign-in by email

- Status: Accepted (2026-12-03)
- Date: 2026-12-03
- Deciders: maintainer
- Related: ADR 0015 (authentication and roles; this ADR replaces its passwords), ADR 0012, OQ-21

## Context

ADR 0015 gave v0.1 local accounts with passwords, set by an administrator. Before the first
pilot it listed email invitations, password reset and a forced password change, so that no
administrator knows a user's password. Single sign-on with OpenID Connect (#39) needs each
municipality's IT to configure a directory, and no municipality has asked for it yet. The
maintainer decided (2026-12-03) to remove passwords instead: a user signs in with a one-time
link or code sent to their email address. Single sign-on waits until a municipality needs it
(#39, milestone "Production operations").

## Options

1. **Keep passwords and add invitations and reset** (ADR 0015 plan): users still choose and
   forget passwords; the password policy, reset flow and forced change all stay.
2. **OpenID Connect now** (#39): the municipality's directory signs users in; needs per-site IT
   work that nobody has asked for yet.
3. **Passwordless email sign-in with a link and a one-time code**: no password to choose, store,
   leak or reset; needs outgoing email (SMTP).

## Decision

**Option 3: passwordless sign-in by email, with a link and a one-time code in the same email;
passwords are removed.**

- **Users.** An administrator adds a user with an email address, a name and a role (`viewer`,
  `analyst`, `admin`). The user receives a welcome email with a sign-in link and code. The email
  address is the sign-in identifier.
- **Sign-in.** The user enters their email address and receives one email holding a **link** and
  a **6-digit code**. Either signs them in: the link on the device where it is opened, the code
  on the device where it is typed. The answer is the same whether or not the address is
  registered, so nobody learns which addresses exist.
- **The link does not sign in by itself.** It opens a page with a **Sign in** button, so email
  security scanners that open every link cannot use it up.
- **One use, 15 minutes.** A link or code works once and expires after 15 minutes; asking again
  replaces the previous one. Only SHA-256 hashes of links and codes are stored. Wrong codes are
  throttled per address and per client like the password attempts of ADR 0015 (delays, then a
  lock), with the same generic answers.
- **Block.** An administrator can block a user: the user can no longer sign in and their open
  sessions end. Unblocking restores access. The rule "at least one active admin" of ADR 0015
  stays.
- **Profile.** Each user has a basic profile: name, email address, role and interface language.
  A user can change their name and language; the role and the address are changed by an
  administrator.
- **Passwords are removed** from the API, the screens, the database and `make create-admin`
  (which now asks for an email address and a name). Existing accounts need an email address
  before the upgrade; the migration refuses to drop passwords while an active user has none.
- **Emergency access.** If email does not work, the operator of the server runs
  `make login-link EMAIL=<address>`, which prints a one-time sign-in link for an active user and
  sends nothing. It needs shell access to the server, as `make create-admin` does.
- **Outgoing email** is configured in `.env` (SMTP host, port, user, sender, TLS). Development
  and tests send to a local catcher (for example Mailpit, MIT), never to real addresses. The
  demo accounts of `APP_ENV=development` get addresses under `example.invalid`.
- Sessions, roles, visibility and authorisation stay as in ADR 0015.

**Why:** no password to choose, forget, reset or leak, and no administrator ever knows one; the
code covers sign-in on another device and links eaten by scanners; nothing to configure at the
municipality except an outgoing mail server.

## Consequences

- Staff email addresses are stored: personal data of staff, not of residents. They are used
  only to sign in and are shown only to administrators. The privacy page says so.
- Sign-in depends on email delivery; `make login-link` is the way in when it fails.
- The password policy, the common-password list and the password parts of the Admin screen and
  `make create-admin` go away; throttling stays, now for codes.
- ADR 0015's "Before the first pilot" items on invitations, password reset and forced password
  change are covered by this ADR.

## Amendment (2026-12-06): sending limits

Asking for a sign-in e-mail had no limit, so anyone could flood a user's inbox and, by asking
again and again, keep replacing the user's code before it was used. The maintainer decided
(2026-12-06, #158):

- **Per address.** No new sign-in e-mail to an address within 60 seconds of the last one, and
  at most 5 within an hour. A request beyond that sends nothing and **keeps the code already
  sent valid**; the answer stays the same, so it still reveals nothing about which addresses
  exist. A successful sign-in ends the wait. "Asking again replaces them" above holds outside
  these limits.
- **Per client address.** At most 20 requests within 10 minutes from one client address,
  whatever the e-mail address; then the generic "too many attempts" answer. Only when the
  client address is visible (ADR 0015); behind rootless Podman only the per-address limits
  apply.
- The values are settings (`SOLIDARITYNODE_SIGN_IN_*`). A rate limit at the production reverse
  proxy is part of the production set-up (#40).

### Open, decided when someone asks (not a blocker)

- **A second factor with an authenticator app** (TOTP), for example for administrators. Nice to
  have; to decide when a municipality or the hub asks for it.
- **Single sign-on with OpenID Connect** (#39), when a municipality needs it.
