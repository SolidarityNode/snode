// Captions of the walk-through video (#143): for each step a short title burned into the image
// and one or two sentences as a subtitle (WebVTT). Plain, short sentences; no narration. The
// Greek captions (#250) follow the glossary (docs/i18n/glossary.md) and the Greek UI labels.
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

export const CAPTIONS: Record<"en" | "el", Captions> = {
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
        text: "The map shows the spatial units, the facilities and the road network. Click a spatial unit to see its details. This is synthetic demo data.",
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
        text: "Blue is a short walk, orange a long one. Click a spatial unit to see its nearest facility and the quickest route to it.",
      },
      compare: {
        title: "Compare with the baseline",
        text: "Compare the scenario with the current situation. Map B shows the route today; map A shows the longer route with the road closed.",
      },
    },
  },
  el: {
    scenario_name: "Κλείσιμο δρόμου E02",
    card: {
      name: "SN Kintsugi",
      project: "ένα έργο SolidarityNode",
      version: "Έκδοση {version}",
    },
    steps: {
      sign_in: {
        title: "Σύνδεση",
        text: "Γράψτε τη διεύθυνση e-mail σας. Η πλατφόρμα σάς στέλνει έναν κωδικό. Γράψτε τον για να συνδεθείτε.",
      },
      study_area: {
        title: "Δείτε την περιοχή μελέτης",
        text: "Ο χάρτης δείχνει τις χωρικές μονάδες, τις δομές και το οδικό δίκτυο. Πατήστε μια χωρική μονάδα για να δείτε τα στοιχεία της. Τα δεδομένα είναι συνθετικά, για επίδειξη.",
      },
      find: {
        title: "Βρείτε μια υπηρεσία",
        text: "Επιλέξτε υπηρεσία, αφετηρία, τρόπο μετακίνησης και ώρα. Η σελίδα δείχνει τον χρόνο διαδρομής ως κάθε δομή και την πλησιέστερη δομή που είναι ανοιχτή.",
      },
      scenario: {
        title: "Γράψτε ένα σενάριο",
        text: "Ένα σενάριο ρωτά «τι θα γινόταν αν». Εδώ κλείνει ένας δρόμος. Κάθε αποθήκευση φτιάχνει μια νέα έκδοση.",
      },
      run: {
        title: "Εκτελέστε το",
        text: "Η πλατφόρμα εκτελεί το σενάριο στο παρασκήνιο και δείχνει την πρόοδο.",
      },
      results: {
        title: "Διαβάστε τα αποτελέσματα",
        text: "Μπλε σημαίνει λίγα λεπτά με τα πόδια, πορτοκαλί πολλά. Πατήστε μια χωρική μονάδα για να δείτε την πλησιέστερη δομή της και τη συντομότερη διαδρομή ως εκεί.",
      },
      compare: {
        title: "Σύγκριση με την υφιστάμενη κατάσταση",
        text: "Συγκρίνετε το σενάριο με την υφιστάμενη κατάσταση. Ο χάρτης Β δείχνει τη διαδρομή σήμερα. Ο χάρτης Α δείχνει τη μεγαλύτερη διαδρομή με τον δρόμο κλειστό.",
      },
    },
  },
};
