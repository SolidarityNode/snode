/**
 * Translation of texts the backend and core produce (errors, reference problems, recorded-only
 * lines, changes per unit, run failures).
 *
 * The server writes every such text from an English template with a stable code
 * (`docs/schemas/messages.json`, copied to `src/api/messages.json` by `make schemas`). Here the
 * text is matched against those templates to recover the code and its parameters, and the
 * translation `server.<code>` is shown. Texts that match no template (for example technical
 * package diagnostics) are returned unchanged.
 */

import catalogue from "../api/messages.json";
import en from "./en.json";
import type { MessageKey, Translate } from "./context";
import { label } from "../components/labels";

interface Template {
  code: string;
  pattern: RegExp;
  names: string[];
  literal: number;
}

function escape(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/**
 * Parameters that may contain spaces or punctuation. Every other parameter is an id, number or
 * version (no spaces, colons, semicolons, commas or brackets), which keeps general templates
 * such as `{service} {capacity_input} {before} -> {after}` from matching longer texts.
 */
const FREE_TEXT = new Set([
  "detail",
  "details",
  "times",
  "when",
  "time",
  "file",
  "username",
  "roles",
  "role",
  // hub texts (ADR 0012): names, lists, CRSs, values and file columns may contain spaces or colons
  "allowed",
  "columns",
  "column",
  "layers",
  "groups",
  "name",
  "source",
  "source_crs",
  "crs",
  "value",
  "kinds",
  "other",
  "external_id",
  "label",
  // submissions (ADR 0014) and opening hours (OQ-39): installation names, unreadable parts
  "installation",
  "part",
  // public transport (#195): stop lists with distances, "ST-IND (700 m), …"
  "stops",
  // spatial units across a municipal boundary (OQ-58): lists of units with residents, shares
  "parts",
  "shares",
  "units",
  "places",
  "example",
  // network changes (#79): "9 / 6" when the two directions differ
  "before_min",
  "after_min",
  // parameter set (#304): the row that breaks a rule, "override row 2"; a list of modes
  "where",
  "modes",
]);

/** Compile `catalogue` into regular expressions, the most specific (most literal text) first. */
function compile(templates: Record<string, string>): Template[] {
  const out: Template[] = [];
  for (const [code, template] of Object.entries(templates)) {
    const names: string[] = [];
    let source = "";
    let literal = 0;
    let last = 0;
    for (const match of template.matchAll(/\{(\w+)(?::[^}]*)?\}/g)) {
      const text = template.slice(last, match.index);
      source += escape(text);
      literal += text.length;
      const name = String(match[1]);
      source += FREE_TEXT.has(name) ? "(.+?)" : "([^\\s:;,()]+)";
      names.push(name);
      last = match.index + match[0].length;
    }
    const tail = template.slice(last);
    source += escape(tail);
    literal += tail.length;
    out.push({ code, pattern: new RegExp(`^${source}$`, "s"), names, literal });
  }
  return out.sort((a, b) => b.literal - a.literal || a.code.localeCompare(b.code));
}

const TEMPLATES = compile(catalogue);

/** Parameters that are themselves server texts (or lists of them, with their separator). */
/** Parameters shown by name when the caller gives `display` (ids → names, #162). */
const DISPLAYED = new Set(["municipality", "facility", "service", "unit", "group"]);

const NESTED: Record<string, string | null> = { detail: null, details: "; ", times: ", " };

/** Parameters whose values are ids with a translated label. */
const LABELLED: Record<string, string> = {
  mode: "mode",
  capacity_input: "attr",
  quantity: "quantity",
  component: "params.component",
};

/** Parameters whose values are lists of ids with a translated label ("walk, car"). */
const LABELLED_LISTS: Record<string, string> = { modes: "mode" };

/**
 * Parameters that are quantities (capacity before and after, amounts, severity, minutes,
 * distances, population counts). The server writes them with a decimal point; in Greek the
 * decimal separator is a comma (4.8 → 4,8). Ids and versions (1.0.0, schema 2.0) are other
 * parameters and are never changed.
 */
const QUANTITIES = new Set([
  "before",
  "after",
  "amount",
  "severity",
  "minutes",
  "distance",
  "stored",
  "total",
]);

/** A quantity written by the server, with the decimal separator of the language. */
function quantity(t: Translate, value: string): string {
  return t("i18n.lang") === "el" && /^-?\d+\.\d+$/.test(value) ? value.replace(".", ",") : value;
}

/** Return the code and parameters of a server text, or `null` if it matches no template. */
export function parseServerText(
  text: string,
): { code: string; params: Record<string, string> } | null {
  for (const template of TEMPLATES) {
    const match = template.pattern.exec(text);
    if (match) {
      const params: Record<string, string> = {};
      template.names.forEach((name, i) => {
        params[name] = match[i + 1] ?? "";
      });
      return { code: template.code, params };
    }
  }
  return null;
}

/**
 * Translate a server text into the current language; unknown texts are returned unchanged.
 * `display` maps a parameter value to the text shown for it (for example a municipality code
 * to `M-A · Municipality A`).
 */
export function serverText(
  t: Translate,
  text: string,
  display: Record<string, string> = {},
): string {
  const parsed = parseServerText(text);
  if (!parsed) return text;
  const key = `server.${parsed.code}`;
  if (!(key in en)) return text;
  const vars: Record<string, string> = {};
  for (const [name, value] of Object.entries(parsed.params)) {
    if (DISPLAYED.has(name) && value in display) {
      vars[name] = display[value] ?? value;
    } else if (name in NESTED) {
      const separator = NESTED[name];
      vars[name] = separator
        ? value
            .split(separator)
            .map((part) => serverText(t, part, display))
            .join(separator)
        : serverText(t, value, display);
    } else if (name in LABELLED) {
      vars[name] = label(t, LABELLED[name] ?? name, value);
    } else if (name in LABELLED_LISTS) {
      vars[name] = value
        .split(", ")
        .map((id) => label(t, LABELLED_LISTS[name] ?? name, id))
        .join(", ");
    } else if (QUANTITIES.has(name)) {
      vars[name] = quantity(t, value);
    } else {
      vars[name] = value;
    }
  }
  return t(key as MessageKey, vars);
}

/**
 * Names and labels the platform writes into stored data (issue #13): the baseline scenario's
 * name and description, the name of a duplicated scenario and the coverage version of a layer
 * last changed by a changeset. Rows stored before these became catalogue codes have the same
 * English wording, so they translate too.
 */
const PLATFORM_TEXTS = new Set([
  "scenario.baseline_name",
  "scenario.baseline_description",
  "scenario.copy_name",
  "hub.coverage.changeset",
]);

/**
 * Translate a name or label the platform wrote (see `PLATFORM_TEXTS`); any other text, such as
 * a scenario name a user typed, is returned unchanged even if it looks like a server message.
 */
export function platformText(t: Translate, text: string): string {
  const parsed = parseServerText(text);
  if (!parsed || !PLATFORM_TEXTS.has(parsed.code)) return text;
  const vars = { ...parsed.params };
  if (parsed.code === "scenario.copy_name") vars.name = platformText(t, vars.name ?? "");
  return t(`server.${parsed.code}` as MessageKey, vars);
}
