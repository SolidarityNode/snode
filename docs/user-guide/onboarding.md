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

It asks for a username, a password (at least 12 characters; common passwords are refused) and the password again, then answers `Administrator '…' created.` If the passwords differ, or the password is too short or too common, nothing is created: run it again.

Create one administrator this way. Every other account, including a second administrator, is created in the browser (step 3).

## 2. Sign in

Open the address of the installation (on a test machine <http://127.0.0.1:8080>) and [sign in](login.md) with the new account. The header says "Signed in as *name* (administrator)", and the menu has **Admin**.

## 3. Add users and choose their roles

Open **Admin** → **Users**.

![The Users panel with a new analyst filled in](../uat/screenshots/01-platform/17-admin-users.png)

1. Under **New user**, enter a **Username** (3 to 64 letters, digits, `.`, `_` or `-`), a **Password** and a **Role**, then press **Create user**.
2. Give each person the smallest role they need ([Roles](roles.md)):
    - **viewer**: reads shared scenarios and their results;
    - **analyst**: writes and runs scenarios;
    - **administrator**: also manages users and data. Keep at least two, so that one can step in when the other is away.
3. Give the username and the password to the person in a safe way. There is no email invitation and no password reset screen yet ([ADR 0015](../adr/0015-authentication-and-roles.md), "Before the first pilot").
4. To change a role, choose it in the user's row. When someone leaves, clear their **Active** box instead of deleting them: they can no longer sign in, and their scenarios and runs are kept.

What the platform refuses, and the message you see:

| You try to | Message |
| --- | --- |
| create a username that exists | "user … already exists" |
| use a password under 12 characters | the form does not send it: your browser asks for a longer password |
| use a common password | "this password is on the list of commonly used passwords; choose another one" |
| demote or disable yourself | your own row cannot be changed |
| demote or disable the last active administrator | "the last active administrator cannot be disabled or demoted" |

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
| "Wrong username or password." | Either one is wrong. The same message is given for both, so nobody can learn which usernames exist. | Check the username in **Users** and that the account is **Active**. |
| "Too many failed sign-in attempts. Wait a few minutes and try again." | After each failure the next try for that username waits a little longer (up to 30 seconds). After 5 failures within 15 minutes the username is locked for 15 minutes. Waiting tries never extend the lock. | Wait until the stated time, or clear the lock early in a terminal: `make clear-login-locks USERNAME=<name>`. |

Failures for one username never lock out another username. The limits can be changed by the person who installs the platform (`SOLIDARITYNODE_LOGIN_*` settings); the reasons are in [ADR 0015](../adr/0015-authentication-and-roles.md).

## Not covered yet

- **Backup and restore** are described in a later version. Until then, back up the database and the results volume together ([Admin](admin.md#results-storage)).
- Single sign-on, two-factor sign-in and an audit log are planned ([ADR 0015](../adr/0015-authentication-and-roles.md)).

## Trying it on a test machine

`make reset FORCE=1` gives a fresh test installation with demo package 1.0.0 already imported. Follow steps 1 to 5 from there: create your administrator, add one analyst, import `demo-1.1.0`, then make 1.0.0 active again.
