import { useState, type SyntheticEvent } from "react";

import { useSession } from "../app/session";
import { ErrorMessage } from "../components/ErrorMessage";
import { label } from "../components/labels";
import { useT, type Lang } from "../i18n/context";

/** The signed-in user's profile: name and language editable; address and role by an admin. */
export function ProfilePage() {
  const { t } = useT();
  const { user, updateProfile } = useSession();
  const [name, setName] = useState(user?.name ?? "");
  const [language, setLanguage] = useState<Lang>(user?.language ?? "en");
  const [error, setError] = useState<unknown>(null);
  const [saved, setSaved] = useState(false);

  if (!user) {
    return null;
  }

  async function save(e: SyntheticEvent) {
    e.preventDefault();
    setError(null);
    setSaved(false);
    try {
      await updateProfile({ name: name.trim(), language });
      setSaved(true);
    } catch (err) {
      setError(err);
    }
  }

  return (
    <section aria-labelledby="profile-title" className="narrow">
      <h2 id="profile-title">{t("profile.title")}</h2>
      <dl>
        <dt>{t("profile.email")}</dt>
        <dd data-testid="profile-email">{user.email}</dd>
        <dt>{t("admin.role")}</dt>
        <dd>{label(t, "role", user.role)}</dd>
      </dl>
      <p className="muted">{t("profile.admin_changes")}</p>
      <form onSubmit={(e) => void save(e)}>
        <label>
          {t("profile.name")}
          <input
            name="name"
            autoComplete="name"
            maxLength={100}
            required
            value={name}
            onChange={(e) => {
              setName(e.target.value);
              setSaved(false);
            }}
          />
        </label>
        <label>
          {t("nav.language")}
          <select
            value={language}
            onChange={(e) => {
              setLanguage(e.target.value as Lang);
              setSaved(false);
            }}
          >
            <option value="en">English</option>
            <option value="el">Ελληνικά</option>
          </select>
        </label>
        <button type="submit">{t("profile.save")}</button>
      </form>
      {saved && <p role="status">{t("profile.saved")}</p>}
      <ErrorMessage error={error} />
    </section>
  );
}
