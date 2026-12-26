import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// O jsdom não rola a tela
Element.prototype.scrollIntoView = vi.fn();

afterEach(() => {
  cleanup();
  localStorage.clear();
  // O endereço guarda a conversa aberta: cada teste começa do zero
  globalThis.history.replaceState(null, "", "/");
});
