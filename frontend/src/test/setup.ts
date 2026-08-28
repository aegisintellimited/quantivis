import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

import "@testing-library/jest-dom/vitest";

// RTL's automatic afterEach(cleanup) registration relies on detecting
// `afterEach` as an ambient global. This project deliberately does not
// set vitest's `test.globals: true` (explicit imports everywhere, matching
// the existing codebase convention), so cleanup is registered explicitly
// here instead -- without this, DOM nodes accumulate across tests within
// the same file.
afterEach(() => {
  cleanup();
});
