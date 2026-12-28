import type { ReactNode } from "react";
import { Link } from "react-router";

import { useT } from "../i18n/context";
import { fieldValue, show } from "./changesetFields";
import { edgeChange } from "./edges";
import { label } from "./labels";

/**
 * One change of a facility changeset as the API returns it (hub changesets and municipal
 * submissions use the same validator, so the same shape). A display view, not a backend type.
 */
export interface PreviewItem {
  item_no?: number;
  action: "add" | "update" | "close";
  facility_id: string | null;
  /** Of a correction of a network edge (hub only, #188). */
  edge_id?: string | null;
  label: string;
  rows: number[];
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  fields: string[];
  conflict?: Record<string, unknown> | null;
  resolution?: string | null;
}

/**
 * The preview of a changeset: facilities added, updated (each changed field with its old and
 * new value) and closed, or a corrected network edge. `facilityLink` and `edgeLink` turn an id
 * into a link (hub only); `extra`
 * renders something under an item (for example a conflict and its resolution).
 */
export function ChangesetPreview({
  items,
  facilityLink,
  edgeLink,
  extra,
}: {
  items: PreviewItem[];
  facilityLink?: (id: string) => string;
  edgeLink?: (id: string) => string;
  extra?: (item: PreviewItem) => ReactNode;
}) {
  const { t, lang } = useT();
  if (items.length === 0) return <p>{t("hub.preview.nothing")}</p>;
  return (
    <div className="table-scroll" tabIndex={0}>
      <table data-testid="changeset-preview">
        <caption className="sr-only">{t("hub.preview.title")}</caption>
        <thead>
          <tr>
            <th scope="col">{t("hub.preview.action")}</th>
            <th scope="col">{t(items[0]?.edge_id ? "hub.edge" : "hub.facility")}</th>
            <th scope="col">{t("hub.preview.rows")}</th>
            <th scope="col">{t("hub.preview.changes")}</th>
          </tr>
        </thead>
        <tbody>
          {items.map((i, n) => (
            <tr key={i.item_no ?? n} data-action={i.action} data-facility={i.facility_id ?? ""}>
              <td className={i.action === "close" ? "warning" : undefined}>
                {label(t, "hub.action", i.action)}
              </td>
              <th scope="row">
                {i.edge_id ? (
                  edgeLink ? (
                    <Link to={edgeLink(i.edge_id)}>{i.edge_id}</Link>
                  ) : (
                    i.edge_id
                  )
                ) : i.facility_id ? (
                  facilityLink ? (
                    <Link to={facilityLink(i.facility_id)}>{i.facility_id}</Link>
                  ) : (
                    i.facility_id
                  )
                ) : (
                  t("hub.preview.new_id")
                )}{" "}
                · {i.label}
              </th>
              <td>{i.rows.join(", ") || "—"}</td>
              <td>
                {i.edge_id && i.fields.length === 0 ? (
                  t("hub.edge.no_value_changes")
                ) : i.action === "update" ? (
                  <ul className="diff">
                    {i.fields.map((f) => (
                      <li key={f}>
                        {i.edge_id ? (
                          edgeChange(t, lang, f, i.before, i.after)
                        ) : (
                          <>
                            <code>{f}</code>: {fieldValue(i.before, f)} → {fieldValue(i.after, f)}
                          </>
                        )}
                      </li>
                    ))}
                  </ul>
                ) : i.action === "close" ? (
                  t("hub.preview.closed_note")
                ) : (
                  t("hub.preview.added_note", {
                    quality: label(t, "quality", show(i.after?.quality)),
                    unit: show(i.after?.unit_id),
                  })
                )}
                {extra?.(i)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
