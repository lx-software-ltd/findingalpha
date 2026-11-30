import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { storageKeyPrefix } from "../lib/contracts/generated";
import { AuthenticatedShell } from "./AuthenticatedShell";

const logout = vi.fn();

vi.mock("./AuthProvider", () => ({
  useAuth: () => ({
    logout,
    user: { email: "mock.admin@example.com" },
  }),
}));

const STORAGE_KEY = `${storageKeyPrefix}_sidebar_hidden`;

function renderShell() {
  return render(
    <MemoryRouter>
      <Routes>
        <Route element={<AuthenticatedShell />}>
          <Route index element={<h1>Owner tasks</h1>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

function rail(): HTMLElement {
  const toggle = screen.getByRole("button", { name: /^(Hide|Show) navigation$/ });
  const id = toggle.getAttribute("aria-controls");
  const node = id ? document.getElementById(id) : null;
  if (!node) {
    throw new Error("missing rail");
  }
  return node;
}

describe("AuthenticatedShell", () => {
  beforeEach(() => {
    localStorage.clear();
    logout.mockClear();
  });

  it("shows the rail until hide is clicked", async () => {
    const user = userEvent.setup();
    renderShell();
    const hide = screen.getByRole("button", { name: "Hide navigation" });
    expect(hide).toHaveAttribute("aria-expanded", "true");
    expect(hide).toHaveClass("btn", "btn-outline-secondary", "btn-sm", "d-none", "d-md-inline-flex");
    expect(hide.querySelector(".bi-layout-sidebar-inset")).not.toBeNull();
    expect(rail()).toHaveClass("admin-sidebar");
    expect(rail()).not.toHaveAttribute("hidden");
    expect(document.querySelector(".admin-shell")).not.toHaveClass("is-sidebar-hidden");
    expect(screen.getByRole("link", { name: "System" })).toBeInTheDocument();
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();

    await user.click(hide);

    const show = screen.getByRole("button", { name: "Show navigation" });
    expect(show).toHaveAttribute("aria-expanded", "false");
    expect(show.querySelector(".bi-layout-sidebar")).not.toBeNull();
    expect(rail()).toHaveAttribute("hidden");
    expect(rail()).toHaveAttribute("inert");
    expect(document.querySelector(".admin-shell")).toHaveClass("is-sidebar-hidden");
    expect(screen.queryByRole("link", { name: "System" })).toBeNull();
    expect(localStorage.getItem(STORAGE_KEY)).toBe("1");

    await user.click(show);

    expect(screen.getByRole("button", { name: "Hide navigation" })).toHaveAttribute("aria-expanded", "true");
    expect(rail()).not.toHaveAttribute("hidden");
    expect(rail()).not.toHaveAttribute("inert");
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();
    expect(screen.getByRole("link", { name: "System" })).toBeInTheDocument();
  });

  it("starts hidden when the stored value is 1", () => {
    localStorage.setItem(STORAGE_KEY, "1");
    renderShell();
    expect(screen.getByRole("button", { name: "Show navigation" })).toBeInTheDocument();
    expect(rail()).toHaveAttribute("hidden");
    expect(document.querySelector(".admin-shell")).toHaveClass("is-sidebar-hidden");
  });

  it("starts shown for any other stored value", () => {
    localStorage.setItem(STORAGE_KEY, "yes");
    renderShell();
    expect(screen.getByRole("button", { name: "Hide navigation" })).toBeInTheDocument();
    expect(rail()).not.toHaveAttribute("hidden");
    expect(localStorage.getItem(STORAGE_KEY)).toBe("yes");
  });

  it("still hides the rail when storage throws", async () => {
    const user = userEvent.setup();
    const setItem = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    renderShell();
    await user.click(screen.getByRole("button", { name: "Hide navigation" }));
    expect(screen.getByRole("button", { name: "Show navigation" })).toBeInTheDocument();
    expect(rail()).toHaveAttribute("hidden");
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();
    setItem.mockRestore();
  });
});
