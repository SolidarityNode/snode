import { describe, expect, it } from "vitest";
import el from "../i18n/el.json";
import en from "../i18n/en.json";
import type { MessageKey, Translate } from "../i18n/context";
import { legendUnit, measure } from "./labels";

const english: Translate = (key: MessageKey) => en[key];
const greek: Translate = (key: MessageKey) => el[key];

describe("legendUnit", () => {
  it("reads a share on a 0–1 scale", () => {
    expect(legendUnit(english, "share")).toBe("a share from 0 to 1");
  });

  it("says that demand coverage may exceed 1 (spare capacity, OQ-46)", () => {
    expect(legendUnit(english, "coverage")).toContain("above 1 spare capacity");
    expect(legendUnit(greek, "coverage")).toContain("πάνω από 1");
    expect(measure(english, "coverage")).toBe("");
  });
});
