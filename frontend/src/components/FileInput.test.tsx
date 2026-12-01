import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { I18nProvider } from "../i18n/I18nProvider";
import { FileInput } from "./FileInput";

function show(onFile = vi.fn()) {
  render(
    <I18nProvider>
      <FileInput label="Package archive" accept=".zip" onFile={onFile} />
    </I18nProvider>,
  );
  return onFile;
}

describe("FileInput", () => {
  afterEach(() => {
    localStorage.clear();
  });

  it("keeps the native input reachable by its label and shows the chosen file", async () => {
    const onFile = show();
    expect(screen.getByText("Choose file")).toBeVisible();
    expect(screen.getByText("No file chosen")).toBeVisible();
    // Its accessible name is exactly the label (end-to-end tests use getByLabel("File", exact)).
    const input = screen.getByLabelText("Package archive", { exact: true });
    expect(input).toHaveAttribute("type", "file");
    expect(input).toHaveAttribute("accept", ".zip");
    const file = new File(["x"], "demo-1.1.0.zip", { type: "application/zip" });
    await userEvent.upload(input, file);
    expect(onFile).toHaveBeenCalledWith(file);
    expect(screen.getByTestId("file-name")).toHaveTextContent("demo-1.1.0.zip");
  });

  it("is focusable with the keyboard", async () => {
    show();
    await userEvent.tab();
    expect(screen.getByLabelText(/Package archive/)).toHaveFocus();
  });

  it("writes its texts in Greek, not in the browser's language", () => {
    localStorage.setItem("sn-lang", "el");
    show();
    expect(screen.getByText("Επιλογή αρχείου")).toBeVisible();
    expect(screen.getByText("Δεν επιλέχθηκε αρχείο")).toBeVisible();
  });
});
