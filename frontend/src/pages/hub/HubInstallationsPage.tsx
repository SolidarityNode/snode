import { useCallback, useEffect, useState, type SyntheticEvent } from "react";
import { Link, useNavigate } from "react-router";

import { ApiError, unwrap } from "../../api/client";
import { hubApi, hubUrl, type Changeset, type HubSchemas } from "../../api/hub";
import { useSession } from "../../app/session";
import { ErrorMessage } from "../../components/ErrorMessage";
import { label } from "../../components/labels";
import { useT } from "../../i18n/context";
import { serverText } from "../../i18n/server";
import { formatDateTime } from "../../components/dates";
import { municipalityLabel } from "./municipality";
import { FileInput } from "../../components/FileInput";

type Installation = HubSchemas["InstallationOut"];

/**
 * Municipal installations (hub administrators): register one for a study area, issue a new
 * token (shown once) or revoke it, see the last contact, upload an offline submission file and
 * open the submissions received (ADR 0014 Part A).
 */
export function HubInstallationsPage() {
  const { t, lang } = useT();
  const { user } = useSession();
  const navigate = useNavigate();
  const [list, setList] = useState<Installation[]>([]);
  const [incoming, setIncoming] = useState<HubSchemas["ChangesetSummaryOut"][]>([]);
  const [proposals, setProposals] = useState<HubSchemas["ParameterSubmissionSummaryOut"][]>([]);
  const [token, setToken] = useState<HubSchemas["TokenOut"] | null>(null);
  const [form, setForm] = useState({ name: "", study_area_id: "" });
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const when = (iso: string | null | undefined) => formatDateTime(lang, iso);
  const admin = user?.role === "admin";

  const load = useCallback(() => {
    if (!admin) return;
    unwrap(hubApi.GET("/hub/installations")).then(setList).catch(setError);
    unwrap(hubApi.GET("/hub/changesets", {}))
      .then((all) => {
        setIncoming(all.filter((c) => c.kind === "submission"));
      })
      .catch(setError);
    unwrap(hubApi.GET("/hub/parameter-submissions")).then(setProposals).catch(setError);
  }, [admin]);
  useEffect(load, [load]);

  async function act(call: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await call();
      load();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  async function register(e: SyntheticEvent) {
    e.preventDefault();
    await act(async () => {
      setToken(await unwrap(hubApi.POST("/hub/installations", { body: form })));
      setForm({ name: "", study_area_id: "" });
    });
  }

  async function uploadOffline(file: File) {
    await act(async () => {
      const response = await fetch(hubUrl("/hub/submission-files"), {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/zip" },
        body: file,
      });
      const body = (await response.json().catch(() => ({}))) as { detail?: unknown };
      if (!response.ok) {
        throw new ApiError(
          response.status,
          typeof body.detail === "string" ? body.detail : `HTTP ${String(response.status)}`,
        );
      }
      const { kind, id } = body as Changeset | HubSchemas["ParameterSubmissionOut"];
      await navigate(
        kind === "parameters"
          ? `/parameter-submissions/${String(id)}`
          : `/changesets/${String(id)}`,
      );
    });
  }

  if (!admin) return <p>{t("common.admin_only")}</p>;
  return (
    <section aria-labelledby="installations-title">
      <h2 id="installations-title">{t("inst.title")}</h2>
      <p className="muted">{t("inst.intro")}</p>
      <ErrorMessage error={error} />
      {token && (
        <div className="panel" role="status" data-testid="new-token">
          <p>{t("inst.token_once", { name: token.installation.name })}</p>
          <p>
            <code data-testid="token-value">{token.token}</code>
          </p>
          <p className="muted">{t("inst.token_where")}</p>
          <button
            type="button"
            onClick={() => {
              setToken(null);
            }}
          >
            {t("inst.token_stored")}
          </button>
        </div>
      )}
      {list.length === 0 && <p className="muted">{t("hub.empty.installations")}</p>}
      <div className="table-scroll" tabIndex={0}>
        <table data-testid="installations">
          <caption>{t("inst.registry")}</caption>
          <thead>
            <tr>
              <th scope="col">{t("hub.name")}</th>
              <th scope="col">{t("inst.study_area")}</th>
              <th scope="col">{t("inst.token")}</th>
              <th scope="col">{t("inst.last_contact")}</th>
              <th scope="col">{t("admin.action")}</th>
            </tr>
          </thead>
          <tbody>
            {list.map((i) => (
              <tr key={i.id} data-installation={i.name}>
                <th scope="row">{i.name}</th>
                <td>
                  {i.study_area_id}
                  {!i.study_area_registered && (
                    <span className="warning"> · {t("inst.study_area_missing")}</span>
                  )}
                </td>
                <td>
                  {i.active
                    ? t("inst.token_active", { when: when(i.token_issued_at) })
                    : t("inst.token_revoked", { when: when(i.revoked_at) })}
                </td>
                <td>
                  {when(i.last_contact_at)}
                  {i.last_contact_address && (
                    <span className="muted"> · {i.last_contact_address}</span>
                  )}
                </td>
                <td>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      void act(async () => {
                        setToken(
                          await unwrap(
                            hubApi.POST("/hub/installations/{installation_id}/token", {
                              params: { path: { installation_id: i.id } },
                            }),
                          ),
                        );
                      })
                    }
                  >
                    {t("inst.issue")}
                  </button>{" "}
                  {i.active && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        void act(() =>
                          unwrap(
                            hubApi.POST("/hub/installations/{installation_id}/revoke", {
                              params: { path: { installation_id: i.id } },
                            }),
                          ),
                        )
                      }
                    >
                      {t("inst.revoke")}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <form className="subform" onSubmit={(e) => void register(e)} aria-labelledby="register-title">
        <h3 id="register-title">{t("inst.register")}</h3>
        <label>
          {t("hub.name")}{" "}
          <input
            required
            value={form.name}
            onChange={(e) => {
              setForm({ ...form, name: e.target.value });
            }}
          />
        </label>
        <label>
          {t("inst.study_area")}{" "}
          <input
            required
            pattern="[a-z0-9][a-z0-9\-]{1,62}"
            value={form.study_area_id}
            onChange={(e) => {
              setForm({ ...form, study_area_id: e.target.value });
            }}
          />
        </label>
        <button type="submit" disabled={busy}>
          {t("inst.register_button")}
        </button>
      </form>

      <h3>{t("inst.offline")}</h3>
      <p className="muted">{t("inst.offline_note")}</p>
      <FileInput
        label={t("inst.offline_file")}
        accept=".zip"
        disabled={busy}
        onFile={(file) => {
          if (file) void uploadOffline(file);
        }}
      />

      {incoming.length === 0 && <p className="muted">{t("hub.empty.incoming")}</p>}
      <div className="table-scroll" tabIndex={0}>
        <table data-testid="incoming">
          <caption>{t("inst.incoming")}</caption>
          <thead>
            <tr>
              <th scope="col">{t("inst.changeset")}</th>
              <th scope="col">{t("hub.municipality")}</th>
              <th scope="col">{t("inst.source")}</th>
              <th scope="col">{t("admin.status")}</th>
              <th scope="col">{t("sub.created")}</th>
            </tr>
          </thead>
          <tbody>
            {incoming.map((c) => (
              <tr key={c.id} data-changeset={c.id} data-status={c.status}>
                <td>
                  <Link to={`/changesets/${String(c.id)}`}>{c.id}</Link>
                </td>
                <td>{municipalityLabel(c.municipality_id, c.municipality_name)}</td>
                <td>
                  {serverText(t, c.source, {
                    [c.municipality_id]: municipalityLabel(c.municipality_id, c.municipality_name),
                  })}
                </td>
                <td>{label(t, "hub.changeset_status", c.status)}</td>
                <td>{when(c.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h3>{t("proposals.received")}</h3>
      {proposals.length === 0 ? (
        <p className="muted">{t("proposals.none")}</p>
      ) : (
        <div className="table-scroll" tabIndex={0}>
          <table data-testid="parameter-submissions">
            <caption className="sr-only">{t("proposals.received")}</caption>
            <thead>
              <tr>
                <th scope="col">{t("proposals.submission")}</th>
                <th scope="col">{t("inst.study_area")}</th>
                <th scope="col">{t("inst.source")}</th>
                <th scope="col">{t("proposals.values")}</th>
                <th scope="col">{t("admin.status")}</th>
                <th scope="col">{t("sub.created")}</th>
              </tr>
            </thead>
            <tbody>
              {proposals.map((p) => (
                <tr key={p.id} data-status={p.status}>
                  <td>
                    <Link to={`/parameter-submissions/${String(p.id)}`}>{p.id}</Link>
                  </td>
                  <td>{p.study_area_id}</td>
                  <td>{p.installation_name}</td>
                  <td>{p.row_count}</td>
                  <td>{label(t, "hub.changeset_status", p.status)}</td>
                  <td>{when(p.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
