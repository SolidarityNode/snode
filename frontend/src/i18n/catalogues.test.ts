import { describe, expect, it } from "vitest";

import el from "./el.json";
import en from "./en.json";

describe("translation catalogues", () => {
  it("have the same keys in English and Greek", () => {
    expect(Object.keys(el).sort()).toEqual(Object.keys(en).sort());
  });

  it("have no empty messages and keep the same placeholders", () => {
    for (const [key, text] of Object.entries(en)) {
      const greek = (el as Record<string, string>)[key] ?? "";
      expect(text, key).not.toBe("");
      expect(greek, key).not.toBe("");
      const vars = (s: string) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
      expect(vars(greek), key).toEqual(vars(text));
    }
  });

  // The spatial unit is always named in full: «χωρική μονάδα» / "spatial unit" (glossary, #258).
  // Placeholders such as {unit} are values, not words, and the unit of a service or of a
  // measurement keeps its own words (listed here).
  const OTHER_UNIT = new Set([
    "hub.field.throughput_unit",
    "server.hub.import.wrong_unit",
    "params.unit.service units per person per week",
  ]);
  const words = (text: string) => text.replace(/\{\w+\}/g, "");

  it("name the spatial unit in full in English", () => {
    for (const [key, text] of Object.entries(en)) {
      if (OTHER_UNIT.has(key)) continue;
      const bare = words(text).match(/(?<![Ss]patial )\b[Uu]nits?\b/);
      expect(bare, `${key}: ${text}`).toBeNull();
    }
  });

  // Users see the accessibility model, never the model "of Paper 1" (glossary, #406). Only the
  // page Method names the papers, as parts of the method.
  it("never call the accessibility model after the paper", () => {
    const paper = /(?:Paper|Άρθρο[νυ]?) 1(?!\d)/;
    const model = /Paper 1 (?:model|run)|(?:μοντέλο[υ]?|εκτ[εέ]λεσ\S*) του (?:Paper|Άρθρου) 1/;
    for (const [key, text] of [...Object.entries(en), ...Object.entries(el)]) {
      expect(text, key).not.toMatch(model);
      if (!key.startsWith("method.")) expect(text, key).not.toMatch(paper);
    }
  });

  it("name the spatial unit in full in Greek", () => {
    for (const [key, text] of Object.entries(el)) {
      if (OTHER_UNIT.has(key)) continue;
      const bare = words(text).match(/(?<![Χχ]ωρικ(?:ή|ής|ές|ών) )[Μμ]ονάδ/);
      expect(bare, `${key}: ${text}`).toBeNull();
    }
  });
});
