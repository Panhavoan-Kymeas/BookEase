import type { ComponentType } from "react";
import { createBrowserRouter } from "react-router";

import { RequireAuth } from "./auth/RequireAuth";
import { RootLayout } from "./components/layout/RootLayout";
import { Spinner } from "./components/ui/Spinner";
import { DiscoverPage } from "./features/discovery/DiscoverPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { RouteErrorPage } from "./pages/RouteErrorPage";

/**
 * Code splitting: pages outside the public entry points load on first visit, so visitors who only
 * browse never download the dashboard. Each import is its own chunk (cached by the browser).
 */
function page<K extends string>(
  load: () => Promise<Record<K, ComponentType>>,
  name: K,
): () => Promise<{ Component: ComponentType }> {
  return async () => ({ Component: (await load())[name] });
}

export const router = createBrowserRouter([
  {
    element: <RootLayout />,
    errorElement: <RouteErrorPage />,
    // Shown while the code of a lazy page opened directly (deep link, reload) is downloading.
    hydrateFallbackElement: (
      <div className="flex min-h-screen items-center justify-center">
        <Spinner />
      </div>
    ),
    children: [
      { index: true, element: <DiscoverPage /> },
      {
        path: "b/:businessId",
        lazy: page(() => import("./features/discovery/BusinessProfilePage"), "BusinessProfilePage"),
      },
      {
        path: "b/:businessId/book",
        lazy: page(() => import("./features/booking/BookingPage"), "BookingPage"),
      },
      { path: "login", lazy: page(() => import("./features/account/LoginPage"), "LoginPage") },
      {
        path: "register",
        lazy: page(() => import("./features/account/RegisterPage"), "RegisterPage"),
      },
      { path: "status", lazy: page(() => import("./pages/StatusPage"), "StatusPage") },
      {
        element: <RequireAuth />,
        children: [
          {
            path: "account",
            lazy: page(() => import("./features/account/AccountPage"), "AccountPage"),
          },
          {
            path: "appointments",
            lazy: page(
              () => import("./features/appointments/MyAppointmentsPage"),
              "MyAppointmentsPage",
            ),
          },
          {
            path: "invitations/accept",
            lazy: page(
              () => import("./features/account/AcceptInvitationPage"),
              "AcceptInvitationPage",
            ),
          },
          {
            path: "dashboard",
            lazy: page(() => import("./features/dashboard/MyBusinessesPage"), "MyBusinessesPage"),
          },
          {
            path: "dashboard/new",
            lazy: page(
              () => import("./features/dashboard/CreateBusinessPage"),
              "CreateBusinessPage",
            ),
          },
          {
            path: "dashboard/:businessId",
            lazy: page(() => import("./features/dashboard/DashboardLayout"), "DashboardLayout"),
            children: [
              {
                index: true,
                lazy: page(() => import("./features/dashboard/OverviewPage"), "OverviewPage"),
              },
              {
                path: "settings",
                lazy: page(() => import("./features/dashboard/SettingsPage"), "SettingsPage"),
              },
              {
                path: "members",
                lazy: page(() => import("./features/dashboard/MembersPage"), "MembersPage"),
              },
              {
                path: "appointments",
                lazy: page(
                  () => import("./features/dashboard/AppointmentsPage"),
                  "AppointmentsPage",
                ),
              },
              {
                path: "calendar",
                lazy: page(() => import("./features/dashboard/CalendarPage"), "CalendarPage"),
              },
              {
                path: "customers",
                lazy: page(() => import("./features/dashboard/CustomersPage"), "CustomersPage"),
              },
              {
                path: "payments",
                lazy: page(() => import("./features/dashboard/PaymentsPage"), "PaymentsPage"),
              },
              {
                path: "employees",
                lazy: page(() => import("./features/dashboard/EmployeesPage"), "EmployeesPage"),
              },
              {
                path: "employees/:employeeId",
                lazy: page(
                  () => import("./features/dashboard/EmployeeDetailPage"),
                  "EmployeeDetailPage",
                ),
              },
              {
                path: "services",
                lazy: page(() => import("./features/dashboard/ServicesPage"), "ServicesPage"),
              },
              {
                path: "holidays",
                lazy: page(() => import("./features/dashboard/HolidaysPage"), "HolidaysPage"),
              },
            ],
          },
        ],
      },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
]);
