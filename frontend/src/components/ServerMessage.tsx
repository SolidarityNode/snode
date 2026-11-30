import { useT } from "../i18n/context";
import { parseServerText, serverText } from "../i18n/server";

/**
 * Server texts whose `detail` is a technical diagnostic (for example a DNS or socket error):
 * the person sees a plain sentence and the detail only under "Technical details".
 */
const TECHNICAL: Record<string, "sub.hub_unreachable_plain"> = {
  "submission.hub_unreachable": "sub.hub_unreachable_plain",
};

/** A server text, translated; a technical detail is folded away (UAT 02, finding A2). */
export function ServerMessage({ text }: { text: string }) {
  const { t } = useT();
  const parsed = parseServerText(text);
  const plain = parsed ? TECHNICAL[parsed.code] : undefined;
  if (!parsed || !plain) return <>{serverText(t, text)}</>;
  return (
    <>
      {t(plain)}{" "}
      <details className="technical">
        <summary>{t("common.technical_details")}</summary>
        <code>{parsed.params.detail}</code>
      </details>
    </>
  );
}
