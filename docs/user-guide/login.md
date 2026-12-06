# Signing in

> Describes platform version **0.2**.

![The Sign in page](../uat/screenshots/01-platform/01-login.png)

There is no password. You sign in with a link or a code sent to your e-mail address.

1. Enter your **E-mail address** and press **Send link and code**.
2. You receive one e-mail with a sign-in link and a 6-digit code. Either one signs you in:
    - open the link and press **Sign in**, or
    - type the code under **Code from the e-mail** and press **Sign in**.
3. The header says "Signed in as *name* (*role*)". Click it to open your **Profile**, where you change your name and language.
4. To leave, press **Log out**. A session ends by itself after some hours (12 by default).

The link and the code work once and expire after 15 minutes. **Send again** replaces them: only the newest e-mail works. The page answers the same whether or not the address is registered.

**Send again** waits a minute after each e-mail, and an address receives at most 5 sign-in e-mails an hour. Until then asking again sends nothing, and the code you already have still works.

Accounts are added by an administrator ([Admin](admin.md)); there is no self-registration.

## Wrong code and locks

- A wrong or expired code gives "Wrong or expired code.", the same for every address.
- After several wrong codes for one address, the next tries are delayed, then the address is locked for about 15 minutes: "Too many failed sign-in attempts. Try again in *N* min."
- Wrong codes for one address never lock out another address.
- Too many requests for sign-in e-mails from one network address (20 in 10 minutes) give "Too many requests for sign-in e-mails from this network address. Try again in *N* min."
- An administrator can clear a lock early (`make clear-login-locks EMAIL=…`, see the [UAT guide](../uat/README.md#sign-in-locks)).

Reasons: [ADR 0023](../adr/0023-passwordless-sign-in-by-email.md).

## Demo accounts (test machines only)

`make uat` creates `demo-admin@example.invalid` and `demo-analyst@example.invalid`, only when `APP_ENV=development`. Their e-mails go to Mailpit on the test machine (<http://127.0.0.1:8025>); nothing is delivered.
