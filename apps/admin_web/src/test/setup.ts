import { cleanup } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { afterEach } from "vitest";

// Node 26's localStorage is unset unless --localstorage-file is passed, and
// that getter hides jsdom's store. Tests then see `undefined`.
function localStorageIsUsable(candidate: Storage | undefined): candidate is Storage {
  return typeof candidate?.getItem === "function" && typeof candidate.clear === "function";
}

function memoryStorage(): Storage {
  const store = new Map<string, string>();
  return {
    get length() {
      return store.size;
    },
    clear() {
      store.clear();
    },
    getItem(key) {
      return store.has(key) ? store.get(key) ?? null : null;
    },
    key(index) {
      return [...store.keys()][index] ?? null;
    },
    removeItem(key) {
      store.delete(key);
    },
    setItem(key, value) {
      store.set(key, String(value));
    },
  };
}

function installLocalStorage(): void {
  let current: Storage | undefined;
  try {
    current = globalThis.localStorage;
  } catch {
    current = undefined;
  }
  if (localStorageIsUsable(current)) return;
  const value = memoryStorage();
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    enumerable: true,
    writable: true,
    value,
  });
}

installLocalStorage();

afterEach(() => {
  cleanup();
});
