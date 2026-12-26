import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// jsdom has no layout, so it does not implement scrolling to an element.
Element.prototype.scrollIntoView = () => undefined;

afterEach(() => {
  cleanup();
});
