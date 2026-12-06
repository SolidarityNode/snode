# First steps for the municipal administrator

> Describes platform version **0.2**. For the person who looks after a new installation in a municipality. The screens are described in more detail in [Admin](admin.md); this page puts the first steps in order.

You receive an installation that runs (for example after `make up` on the server). The steps below take you from an empty installation to working users and data. Steps 1 and 6 use a terminal on the server, in the folder of the installation; the others use the browser.

```mermaid
flowchart LR
    A["1. First administrator<br/>make create-admin"] --> B["2. Sign in"]
    B --> C["3. Users and roles"]
    C --> D["4. Import a data package"]
    D --> E["5. Roll back<br/>if needed"]
    B -.-> F["6. Sign-in locks<br/>what they mean"]
```

## 1. Create the first administrator

A new installation has no accounts, and nobody can create one from the browser. In a terminal on the server:

```sh
make create-admin
```

It asks for an e-mail address and a name, then answers `Administrator '…' <…> created.` If the address is not valid or already used, nothing is created: run it again.

Create one administrator this way. Every other account, including a second administrator, is created in the browser (step 3).

## 2. Sign in

Open the address of the installation (on a test machine <http://127.0.0.1:8080>) and [sign in](login.md) with the new address: a link and a code arrive by e-mail. The header says "Signed in as *name* (administrator)", and the menu has **Admin**.

The installation needs an outgoing mail server (`SOLIDARITYNODE_SMTP_*` settings). If e-mail does not work yet, `make login-link EMAIL=<address>` prints a one-time sign-in link in the terminal.

## 3. Add users and choose their roles

Open **Admin** → **Users**.

![The Users panel with a new analyst filled in](../uat/screenshots/01-platform/17-admin-users.png)

1. Under **New user**, enter an **E-mail address**, a **Name** and a **Role**, then press **Create user**. The person receives a welcome e-mail with a sign-in link and code.
2. Give each person the smallest role they need ([Roles](roles.md)):
    - **viewer**: reads shared scenarios and their results;
    - **analyst**: writes and runs scenarios;
    - **administrator**: also manages users and data. Keep at least two, so that one can step in when the other is away.
3. To change a role, choose it in the user's row. When someone leaves, press **Block** instead of deleting them: they can no longer sign in, and their scenarios and runs are kept.

What the platform refuses, and the message you see:

| You try to | Message |
| --- | --- |
| add an address that another user has | "a user with the e-mail address … already exists" |
| add an address that is not valid | "not a valid e-mail address" |
| demote or block yourself | your own row offers no **Block**, and its role cannot be changed |
| demote or block the last active administrator | "the last active administrator cannot be blocked or demoted" |

## 4. Import a data package

The data of your study area arrives as a **data package** from the hub ([Data packages and updates](data-updates.md)). Open **Admin** → **Data packages**.

1. Under **Packages available on the server**, press **Preview** next to the package, or upload a package archive (.zip, .tar.gz).
2. Read the preview: what is added, changed and closed per layer, coverage changes, and the changelog. Nothing is imported yet.

    ![Preview of a data package before import](../uat/screenshots/01-platform/11-admin-preview.png)

3. Press **Confirm import**. The new version becomes the **Active data**, a baseline run is queued, and the scenarios that refer to closed or missing features are listed. Tell their owners: they show **Needs attention** until edited.

    ![After the import](../uat/screenshots/01-platform/12-admin-imported.png)

The earlier version stays under **Imported versions**, marked "kept", with all its runs. The same import from a terminal: `make import-package PKG=<directory or archive>` (it shows the same preview and asks you to type `yes`).

## 5. Roll back to an earlier version

If the new data turns out to be wrong, go back to the version you had:

1. Under **Imported versions**, press **Make … active again** on that version.
2. The platform asks: "Make … the active data again? A baseline run is queued on it and every scenario is revalidated; nothing is deleted."
3. Press **Yes, make it active**. The message "Data version … is active again." confirms it.

![The rollback question](../uat/screenshots/01-platform/18-admin-rollback.png)

Nothing is lost: the version you left stays under **Imported versions** and can be made active again later. Report the problem to the hub, so that it is corrected in the next package version. From a terminal: `make activate-version VERSION=<x.y.z>`.

## 6. Sign-in delays and locks

Users will sometimes call you because they cannot sign in. What they see:

| Message | What it means | What to do |
| --- | --- | --- |
| No e-mail arrives | The address is not registered, the user is blocked, the mail server does not deliver, or the user asked again within a minute or more than 5 times in an hour (the code already sent still works). The page answers the same in every case. | Check the address and the status in **Users**. If the mail server is the problem, give a link with `make login-link EMAIL=<address>`. |
| "Wrong or expired code." | The code is wrong, used or older than 15 minutes, or a newer e-mail replaced it. | Use the newest e-mail, or press **Send again**. |
| "Too many failed sign-in attempts. Try again in *N* min." | After 5 wrong codes within 15 minutes the address is locked for 15 minutes. Waiting tries never extend the lock. | Wait, or clear the lock early in a terminal: `make clear-login-locks EMAIL=<address>`. |
| "Too many requests for sign-in e-mails from this network address. Try again in *N* min." | More than 20 requests for sign-in e-mails from one network address within 10 minutes, for any addresses. | Wait the stated minutes. If a whole office shares one address and often hits it, the person who installs the platform raises `SOLIDARITYNODE_SIGN_IN_MAX_REQUESTS_ADDRESS`. |

Wrong codes for one address never lock out another address. The limits are set by the person who installs the platform (`SOLIDARITYNODE_LOGIN_*` settings); reasons in [ADR 0023](../adr/0023-passwordless-sign-in-by-email.md).

## Not covered yet

- **Backup and restore** are described in a later version. Until then, back up the database and the results volume together ([Admin](admin.md#results-storage)).
- Single sign-on, two-factor sign-in and an audit log are planned ([ADR 0015](../adr/0015-authentication-and-roles.md)).

## Trying it on a test machine

`make reset FORCE=1` gives a fresh test installation with demo package 1.0.0 already imported. Follow steps 1 to 5 from there: create your administrator, add one analyst, import `demo-1.1.0`, then make 1.0.0 active again.
