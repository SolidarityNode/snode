import { describe, expect, it } from "vitest";

import { intervalLabel, intervalText } from "../components/labels";
import en from "../i18n/en.json";
import { format, type MessageKey } from "../i18n/context";
import {
  BETTER_ARM,
  MIDDLE,
  NEUTRAL_RAMP,
  PROBABILITY_BREAKS,
  UNCERTAINTY,
  WORSE_ARM,
  differenceColour,
  differenceColours,
  edgeStyle,
  intervalWidth,
  scaleColour,
  valueColours,
  valueScale,
  widthScale,
} from "./styles";

const t = (key: MessageKey, vars?: Record<string, string | number>) => format(en[key], vars);

describe("colour scales", () => {
  it("uses a fixed 0–1 scale for probabilities, whatever the values", () => {
    const scale = valueScale([0.41, 0.43], true, "lower");
    expect(scale.probability).toBe(true);
    expect(scale.breaks).toEqual(PROBABILITY_BREAKS);
    expect(scaleColour(scale, 0.05)).toBe(valueColours("lower")[0]);
    expect(scaleColour(scale, 0.42)).toBe(valueColours("lower")[2]);
    expect(scaleColour(scale, 0.95)).toBe(valueColours("lower")[4]);
  });

  it("builds one scale from the values of both runs", () => {
    const a = [1, 2];
    const b = [9, 10];
    const shared = valueScale([...a, ...b], false, "lower");
    // Equal values get equal colours on either map, and the range covers both runs.
    expect(scaleColour(shared, 2)).toBe(valueColours("lower")[0]);
    expect(scaleColour(shared, 10)).toBe(valueColours("lower")[4]);
    expect(shared.breaks.at(-1)).toBeGreaterThan(2);
  });

  it("colours the better end blue and the worse end orange, whichever way is better", () => {
    const lower = valueScale([0, 10], false, "lower");
    expect(scaleColour(lower, 0)).toBe(BETTER_ARM[2]); // a short time is better
    expect(scaleColour(lower, 10)).toBe(WORSE_ARM[2]);
    const higher = valueScale([0, 10], false, "higher");
    expect(scaleColour(higher, 0)).toBe(WORSE_ARM[2]); // a low value is worse
    expect(scaleColour(higher, 10)).toBe(BETTER_ARM[2]);
  });

  it("uses grey, which never looks good or bad, when an indicator has no direction", () => {
    const scale = valueScale([0, 10], false, null);
    expect(scale.colours).toEqual(NEUTRAL_RAMP);
    expect([BETTER_ARM, WORSE_ARM].flat()).not.toContain(scaleColour(scale, 5));
  });

  it("colours a difference by what it means, and only by its size without a direction", () => {
    // Lower is better: A is quicker than B (negative) is better, and the other way worse.
    expect(BETTER_ARM).toContain(differenceColour(-6, 6, "lower"));
    expect(WORSE_ARM).toContain(differenceColour(6, 6, "lower"));
    expect(WORSE_ARM).toContain(differenceColour(-6, 6, "higher"));
    expect(differenceColour(0, 6, "lower")).toBe(MIDDLE);
    expect(differenceColour(-6, 6, null)).toBe(differenceColour(6, 6, null));
    expect(differenceColours("lower")).toHaveLength(7);
  });

  it("colours interval widths with the grey ramp, never the blue of better", () => {
    expect(intervalWidth(0.31, 0.55)).toBeCloseTo(0.24);
    expect(intervalWidth(null, 1)).toBeNull();
    const scale = widthScale([0, 0.1, 0.4]);
    expect(UNCERTAINTY).toEqual(NEUTRAL_RAMP);
    expect([...BETTER_ARM, ...WORSE_ARM]).not.toContain(scaleColour(scale, 0.2));
    expect(scaleColour(scale, 0.4)).toBe(UNCERTAINTY[4]);
  });
});

describe("intervalText", () => {
  it("shows the central value with its interval", () => {
    expect(intervalText(t, "en", 0.42, 0.31, 0.55)).toBe("0.42 (most likely 0.31–0.55)");
    expect(intervalText(t, "en", 12.5, 10, 14, "min")).toBe("12.5 min (most likely 10–14)");
    expect(intervalText(t, "en", 0.42, 0.31, 0.55, "probability")).toBe(
      "0.42 (most likely 0.31–0.55)",
    );
  });

  it("says when a value is deterministic or missing", () => {
    expect(intervalText(t, "en", 3, 3, 3, "count")).toBe("3");
    expect(intervalText(t, "en", 66, 66, 66, "min")).toBe("66 min");
    expect(intervalText(t, "en", null, null, null)).toBe("not available");
  });
});

describe("intervalLabel", () => {
  it("names the interval from the run's quantile levels", () => {
    expect(intervalLabel(t, "en", [0.05, 0.95])).toBe("90 % interval");
    expect(intervalLabel(t, "en", [0.25, 0.75])).toBe("50 % interval");
    expect(intervalLabel(t, "en", [0.1, 0.95])).toBe("10–95 % quantile interval");
    expect(intervalLabel(t, "en", null)).toBe("interval (levels not recorded)");
  });
});

describe("edgeStyle", () => {
  const edge = (properties: Record<string, unknown>) =>
    ({ type: "Feature", properties, geometry: null }) as unknown as Parameters<typeof edgeStyle>[0];

  it("draws a flight of steps as rungs, unless the scenario closes it (#63)", () => {
    expect(edgeStyle(edge({ steps: true }))).toMatchObject({ weight: 7, dashArray: "2 4" });
    expect(edgeStyle(edge({ steps: false })).dashArray).toBe("");
    expect(edgeStyle(edge({ steps: true }), true).dashArray).toBe("6 6");
  });
});
