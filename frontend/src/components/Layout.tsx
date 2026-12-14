import { NavLink, Outlet, useNavigate } from "react-router";

import { useSession } from "../app/session";
import { useT, type Lang } from "../i18n/context";
import { MapPatterns } from "../map/MapPatterns";
import { BuildInfo } from "./BuildInfo";
import { label } from "./labels";

export function Layout() {
  const { t, lang, setLang } = useT();
  const { user, logout, updateProfile, activeDataVersion: dv, config } = useSession();
  const hub = config?.deployment_mode === "hub";
  const navigate = useNavigate();
  return (
    <div className="layout">
      <a className="skip-link" href="#main">
        {t("nav.skip")}
      </a>
      <MapPatterns />
      <header className="layout__header">
        <h1 className="layout__brand">
          <img src="/brand/logo.svg" alt="" width="56" height="32" />
          SN Kintsugi
          {hub && <span className="badge badge--hub">{t("nav.hub_badge")}</span>}
        </h1>
        <nav aria-label={t("nav.main")}>
          {user && hub && (
            <>
              <NavLink to="/" end>
                {t("nav.hub_onboarding")}
              </NavLink>
              <NavLink to="/sources">{t("nav.hub_sources")}</NavLink>
              <NavLink to="/facilities">{t("nav.hub_facilities")}</NavLink>
              <NavLink to="/coverage">{t("nav.hub_coverage")}</NavLink>
              <NavLink to="/study-areas">{t("nav.hub_study_areas")}</NavLink>
              {user.role === "admin" && (
                <NavLink to="/installations">{t("nav.hub_installations")}</NavLink>
              )}
              {user.role === "admin" && <NavLink to="/admin">{t("nav.admin")}</NavLink>}
            </>
          )}
          {user && !hub && (
            <>
              <NavLink to="/" end>
                {t("nav.study_area")}
              </NavLink>
              <NavLink to="/find-service">{t("nav.find_service")}</NavLink>
              <NavLink to="/scenarios">{t("nav.scenarios")}</NavLink>
              <NavLink to="/parameters">{t("nav.parameters")}</NavLink>
              <NavLink to="/method">{t("nav.method")}</NavLink>
              {user.role !== "viewer" && (
                <NavLink to="/submissions">{t("nav.submissions")}</NavLink>
              )}
              {user.role === "admin" && <NavLink to="/admin">{t("nav.admin")}</NavLink>}
            </>
          )}
          <NavLink to="/health">{t("nav.health")}</NavLink>
        </nav>
        <div className="layout__tools">
          <label>
            {t("nav.language")}{" "}
            <select
              value={lang}
              onChange={(e) => {
                const next = e.target.value as Lang;
                setLang(next);
                // Signed in: the choice is kept in the profile and used for sign-in emails.
                if (user) {
                  void updateProfile({ language: next }).catch(() => undefined);
                }
              }}
            >
              <option value="en">English</option>
              <option value="el">Ελληνικά</option>
            </select>
          </label>
          {user && (
            <span>
              <NavLink to="/profile">
                {t("nav.signed_in_as", { user: user.name, role: label(t, "role", user.role) })}
              </NavLink>{" "}
              <button
                type="button"
                onClick={() => {
                  void logout().then(() => navigate("/login"));
                }}
              >
                {t("nav.logout")}
              </button>
            </span>
          )}
        </div>
      </header>
      <main id="main" className="layout__main">
        <Outlet />
      </main>
      <footer className="layout__footer">
        {t("footer.licence")} ·{" "}
        {!hub && (
          <>
            <span data-testid="data-version">
              {dv
                ? t("footer.data_version", { package: dv.package_id, version: dv.version })
                : t("footer.no_data")}
            </span>{" "}
            ·{" "}
          </>
        )}
        <BuildInfo />
        {config?.docs_url && (
          <>
            {" "}
            ·{" "}
            <a
              data-testid="user-guide"
              href={lang === "el" ? `${config.docs_url}el/` : config.docs_url}
              target="_blank"
              rel="noreferrer"
            >
              {t("footer.user_guide")}
            </a>
          </>
        )}
      </footer>
    </div>
  );
}
