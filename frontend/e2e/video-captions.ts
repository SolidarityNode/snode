// Captions of the walk-through video (#143): for each step a short title burned into the image
// and one or two sentences as a subtitle (WebVTT). Plain, short sentences; no narration. A
// language without captions yet (Greek, #250) makes the video walk stop with a clear message.
export type StepKey =
  "sign_in" | "study_area" | "find" | "scenario" | "run" | "results" | "compare";

export interface StepCaption {
  title: string;
  text: string;
}

export interface Captions {
  /** Name of the scenario the walk writes, in the video's language. */
  scenario_name: string;
  card: { name: string; project: string; version: string };
  steps: Record<StepKey, StepCaption>;
}

export const CAPTIONS: Partial<Record<"en" | "el", Captions>> = {
  en: {
    scenario_name: "Close road E02",
    card: {
      name: "SN Kintsugi",
      project: "a SolidarityNode project",
      version: "Version {version}",
    },
    steps: {
      sign_in: {
        title: "Sign in",
        text: "Type your e-mail address. The platform sends you a code. Type it to sign in.",
      },
      study_area: {
        title: "Look at the study area",
        text: "The map shows the units, the facilities and the road network. Click a unit to see its details. This is synthetic demo data.",
      },
      find: {
        title: "Find a service",
        text: "Choose a service, a starting place, how you travel and a time. The page shows the travel time to each facility and the nearest one that is open.",
      },
      scenario: {
        title: "Write a scenario",
        text: "A scenario asks a what-if question. Here one road is closed. Every save makes a new version.",
      },
      run: {
        title: "Run it",
        text: "The platform runs the scenario in the background and shows its progress.",
      },
      results: {
        title: "Read the results",
        text: "Blue is a short walk, orange a long one. Click a unit to see its nearest facility and the quickest route to it.",
      },
      compare: {
        title: "Compare with the baseline",
        text: "Compare the scenario with the current situation. Map B shows the route today; map A shows the longer route with the road closed.",
      },
    },
  },
};
