import { useCallback, useEffect, useState } from "react";

import { api, unwrap, type Schemas } from "../api/client";
import { ErrorMessage } from "../components/ErrorMessage";
import { label } from "../components/labels";
import { useT } from "../i18n/context";
import { ServerMessage } from "../components/ServerMessage";
import { formatDateTime } from "../components/dates";

type Download = Schemas["DownloadOut"];

/**
 * The municipal installation's connection to the hub (administrators only, never the token):
 * last contact, new package versions with **Download**, which leads to the existing import
 * preview, and which user each pseudonymous id sent to the hub stands for (ADR 0014 Part A).
 */
export function HubLinkPanel({ onPreview }: { onPreview: (p: Schemas["PreviewOut"]) => void }) {
  const { t, lang } = useT();
  const [link, setLink] = useState<Schemas["HubLinkOut"] | null>(null);
  const [names, setNames] = useState<Schemas["PseudonymOut"][] | null>(null);
  const [waiting, setWaiting] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const when = (iso: string | null | undefined) => formatDateTime(lang, iso);

  const load = useCallback(() => {
    unwrap(api.GET("/hub-link")).then(setLink).catch(setError);
  }, []);
  useEffect(load, [load]);

  const preview = useCallback(
    async (download: Download) => {
      onPreview(
        await unwrap(
          api.GET("/hub-link/downloads/{download_id}/preview", {
            params: { path: { download_id: download.id } },
          }),
        ),
      );
    },
    [onPreview],
  );

  // Poll a queued download until the worker has fetched and checked it, then open the preview.
  useEffect(() => {
    if (!waiting) return;
    const timer = window.setInterval(() => {
      unwrap(
        api.GET("/hub-link/downloads/{download_id}", {
          params: { path: { download_id: waiting } },
        }),
      )
        .then(async (d) => {
          if (d.status === "queued") return;
          setWaiting(null);
          load();
          if (d.status === "done") await preview(d);
          else setError(new Error(d.error ?? ""));
        })
        .catch((e: unknown) => {
          setWaiting(null);
          setError(e);
        });
    }, 1500);
    return () => {
      window.clearInterval(timer);
    };
  }, [waiting, load, preview, t]);

  async function download(version: string) {
    setError(null);
    try {
      const d = await unwrap(api.POST("/hub-link/downloads", { body: { version } }));
      setWaiting(d.id);
    } catch (e) {
      setError(e);
    }
  }

  async function checkNow() {
    setError(null);
    try {
      await unwrap(api.POST("/submissions/sync"));
      window.setTimeout(load, 3000);
    } catch (e) {
      setError(e);
    }
  }

  if (!link) return <ErrorMessage error={error} />;
  const done = new Map(
    link.downloads.filter((d) => d.status === "done").map((d) => [d.version, d] as const),
  );
  return (
    <div className="panel" data-testid="hub-link" aria-labelledby="hub-link-title">
      <h4 id="hub-link-title">{t("link.title")}</h4>
      <dl className="facts">
        <dt>{t("link.configured")}</dt>
        <dd data-testid="hub-link-configured">
          {link.configured ? t("common.yes") : t("common.no")}
          {link.hub_url && <> · {link.hub_url}</>}
        </dd>
        <dt>{t("link.token_present")}</dt>
        <dd data-testid="hub-link-token">
          {link.token_present ? t("common.yes") : t("common.no")}
        </dd>
        <dt>{t("link.installation")}</dt>
        <dd>
          {link.installation_name ?? "—"}
          {link.study_area_id && <> · {link.study_area_id}</>}
        </dd>
        <dt>{t("link.last_contact")}</dt>
        <dd data-testid="hub-link-contact">{when(link.last_contact_at)}</dd>
        <dt>{t("link.last_sync")}</dt>
        <dd>
          {when(link.last_sync_at)}
          {!link.sync_enabled && <> · {t("link.sync_off")}</>}
          {link.sync_enabled && <> · {t("link.every", { seconds: link.sync_seconds })}</>}
        </dd>
        {link.last_error && (
          <>
            <dt>{t("link.last_error")}</dt>
            <dd className="warning">
              <ServerMessage text={link.last_error} />
            </dd>
          </>
        )}
      </dl>
      {link.sync_enabled && (
        <p>
          <button type="button" onClick={() => void checkNow()}>
            {t("sub.check_now")}
          </button>
        </p>
      )}
      <ErrorMessage error={error} />
      {link.new_versions.length > 0 && (
        <div data-testid="new-version" role="status">
          <p>
            <strong>{t("link.new_version")}</strong>{" "}
            {t("link.active", { version: link.active_version ?? "—" })}
          </p>
          <ul>
            {(link.new_versions as { version: string; changes?: string }[]).map((v) => {
              const fetched = done.get(v.version);
              return (
                <li key={v.version}>
                  {v.version}
                  {v.changes && <> · {v.changes}</>}{" "}
                  {fetched ? (
                    <button type="button" onClick={() => void preview(fetched).catch(setError)}>
                      {t("link.preview")}
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={waiting !== null}
                      onClick={() => void download(v.version)}
                    >
                      {t("link.download")}
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
          {waiting && <p role="status">{t("link.downloading")}</p>}
        </div>
      )}
      {link.downloads.some((d) => d.status === "failed") && (
        <ul>
          {link.downloads
            .filter((d) => d.status === "failed")
            .map((d) => (
              <li key={d.id} className="warning">
                {d.version}: {label(t, "link.download_status", d.status)} ·{" "}
                <ServerMessage text={d.error ?? ""} />
              </li>
            ))}
        </ul>
      )}
      <details
        onToggle={(e) => {
          if ((e.target as HTMLDetailsElement).open && names === null) {
            unwrap(api.GET("/hub-link/pseudonyms")).then(setNames).catch(setError);
          }
        }}
      >
        <summary>{t("link.pseudonyms")}</summary>
        <p className="muted">{t("link.pseudonyms_note")}</p>
        <div className="table-scroll" tabIndex={0}>
          <table data-testid="pseudonyms">
            <caption className="sr-only">{t("link.pseudonyms")}</caption>
            <thead>
              <tr>
                <th scope="col">{t("link.pseudonym")}</th>
                <th scope="col">{t("admin.name")}</th>
                <th scope="col">{t("admin.role")}</th>
              </tr>
            </thead>
            <tbody>
              {(names ?? []).map((n) => (
                <tr key={n.pseudonym}>
                  <td>
                    <code>{n.pseudonym}</code>
                  </td>
                  <td>{n.name}</td>
                  <td>{label(t, "role", n.role)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}
