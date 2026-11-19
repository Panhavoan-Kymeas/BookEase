import { cleanup, render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider, useLocation } from "react-router";
import { afterEach, describe, expect, it } from "vitest";

import { AuthContext, type AuthContextValue, type AuthStatus } from "./AuthContext";
import { RequireAuth } from "./RequireAuth";

afterEach(cleanup);

function LoginProbe() {
  const location = useLocation();
  return <p>login page {location.search}</p>;
}

function renderAt(path: string, status: AuthStatus) {
  const auth: AuthContextValue = {
    status,
    user: null,
    login: async () => {},
    register: async () => {},
    logout: async () => {},
    setUser: () => {},
  };
  const router = createMemoryRouter(
    [
      { path: "/login", element: <LoginProbe /> },
      { element: <RequireAuth />, children: [{ path: "/appointments", element: <p>secret</p> }] },
    ],
    { initialEntries: [path] },
  );
  render(
    <AuthContext.Provider value={auth}>
      <RouterProvider router={router} />
    </AuthContext.Provider>,
  );
}

describe("RequireAuth", () => {
  it("shows the page to signed-in users", async () => {
    renderAt("/appointments", "authenticated");
    expect(await screen.findByText("secret")).toBeTruthy();
  });

  it("waits while the session is being restored", async () => {
    renderAt("/appointments", "loading");
    expect(await screen.findByRole("status")).toBeTruthy();
    expect(screen.queryByText("secret")).toBeNull();
  });

  it("sends anonymous users to login and remembers where they were going", async () => {
    renderAt("/appointments?status=CONFIRMED", "anonymous");
    const login = await screen.findByText(/login page/);
    expect(login.textContent).toBe(
      `login page ?next=${encodeURIComponent("/appointments?status=CONFIRMED")}`,
    );
    expect(screen.queryByText("secret")).toBeNull();
  });
});
