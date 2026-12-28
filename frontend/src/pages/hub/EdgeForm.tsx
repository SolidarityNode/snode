import { useState, type SyntheticEvent } from "react";

import { unwrap } from "../../api/client";
import { hubApi, type Changeset, type HubSchemas } from "../../api/hub";
import { label } from "../../components/labels";
import { useT } from "../../i18n/context";

type Edge = HubSchemas["EdgeOut"];
type ModeEdit = HubSchemas["EdgeModeIn"];
type Direction = ModeEdit["direction"];
type Mode = "walk" | "car";

const MODES: readonly Mode[] = ["walk", "car"];
const DIRECTIONS: readonly Direction[] = ["both", "forward", "backward", "none"];

/** One mode in the form: its direction and the text of both minutes fields. */
interface ModeState {
  direction: Direction;
  there: string;
  back: string;
}

/** A stored time as the text of its field: 14.399999999999999 reads 14.4. */
function field(value: number | null): string {
  return value === null ? "" : String(Number(value.toFixed(2)));
}

/** The number of a field; the stored value itself when the text was not touched. */
function number(text: string, stored: number | null): number | null {
  if (text === field(stored)) return stored;
  return text.trim() === "" ? null : Number(text);
}

function initial(there: number | null, back: number | null): ModeState {
  const direction =
    there !== null && back !== null
      ? "both"
      : there !== null
        ? "forward"
        : back !== null
          ? "backward"
          : "none";
  return { direction, there: field(there), back: field(back) };
}

/**
 * Corrects one edge: per mode the direction and the minutes of each open direction, and whether
 * a scenario may close it. Creates a pending changeset; the backend checks the values.
 */
export function EdgeForm({
  edge,
  onProposed,
  onError,
}: {
  edge: Edge;
  onProposed: (cs: Changeset) => void;
  onError: (error: unknown) => void;
}) {
  const { t } = useT();
  const [modes, setModes] = useState<Record<Mode, ModeState>>({
    walk: initial(edge.travel_time_walk_min, edge.travel_time_walk_tf_min),
    car: initial(edge.travel_time_car_min, edge.travel_time_car_tf_min),
  });
  const [closable, setClosable] = useState(edge.closable);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const ends = { start: edge.from_node_id, end: edge.to_node_id };
  const reversed = { start: edge.to_node_id, end: edge.from_node_id };

  function change(mode: Mode, next: Partial<ModeState>) {
    setModes({ ...modes, [mode]: { ...modes[mode], ...next } });
  }

  function edit(mode: Mode): ModeEdit {
    const { direction, there, back } = modes[mode];
    return {
      direction,
      from_to_min:
        direction === "both" || direction === "forward"
          ? number(there, edge[`travel_time_${mode}_min`])
          : null,
      to_from_min:
        direction === "both" || direction === "backward"
          ? number(back, edge[`travel_time_${mode}_tf_min`])
          : null,
    };
  }

  async function submit(e: SyntheticEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      onProposed(
        await unwrap(
          hubApi.POST("/hub/edges/edits", {
            body: {
              edge_id: edge.edge_id,
              modes: { walk: edit("walk"), car: edit("car") },
              closable,
              comment,
            },
          }),
        ),
      );
    } catch (error) {
      onError(error);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      className="subform"
      onSubmit={(e) => void submit(e)}
      aria-label={t("hub.edge.form", { id: edge.edge_id })}
    >
      <p className="muted">{t("hub.edge.form_note")}</p>
      {MODES.map((mode) => {
        const { direction, there, back } = modes[mode];
        return (
          <fieldset key={mode}>
            <legend>{label(t, "hub.edge.mode", mode)}</legend>
            <label>
              {t("hub.edge.direction")}{" "}
              <select
                value={direction}
                onChange={(e) => {
                  change(mode, { direction: e.target.value as Direction });
                }}
              >
                {DIRECTIONS.map((d) => (
                  <option key={d} value={d}>
                    {d === "both" || d === "none"
                      ? t(`hub.edge.direction.${d}`)
                      : t("hub.edge.direction.one_way", d === "forward" ? ends : reversed)}
                  </option>
                ))}
              </select>
            </label>
            {(direction === "both" || direction === "forward") && (
              <label>
                {t("hub.edge.minutes_way", ends)}{" "}
                <input
                  type="number"
                  min={0}
                  step="any"
                  required
                  value={there}
                  onChange={(e) => {
                    change(mode, { there: e.target.value });
                  }}
                />
              </label>
            )}
            {(direction === "both" || direction === "backward") && (
              <label>
                {t("hub.edge.minutes_way", reversed)}{" "}
                <input
                  type="number"
                  min={0}
                  step="any"
                  required
                  value={back}
                  onChange={(e) => {
                    change(mode, { back: e.target.value });
                  }}
                />
              </label>
            )}
          </fieldset>
        );
      })}
      <label>
        <input
          type="checkbox"
          checked={closable}
          onChange={(e) => {
            setClosable(e.target.checked);
          }}
        />{" "}
        {t("hub.edge.closable")}
      </label>
      <label>
        {t("hub.changeset.comment")}{" "}
        <input
          value={comment}
          onChange={(e) => {
            setComment(e.target.value);
          }}
        />
      </label>
      <button type="submit" disabled={busy}>
        {t("hub.facility.propose")}
      </button>
    </form>
  );
}
