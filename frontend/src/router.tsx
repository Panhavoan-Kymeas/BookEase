import { createBrowserRouter } from "react-router";

import { RequireAuth } from "./auth/RequireAuth";
import { RootLayout } from "./components/layout/RootLayout";
import { AccountPage } from "./features/account/AccountPage";
import { LoginPage } from "./features/account/LoginPage";
import { RegisterPage } from "./features/account/RegisterPage";
import { CreateBusinessPage } from "./features/dashboard/CreateBusinessPage";
import { DashboardLayout } from "./features/dashboard/DashboardLayout";
import { MembersPage } from "./features/dashboard/MembersPage";
import { MyBusinessesPage } from "./features/dashboard/MyBusinessesPage";
import { OverviewPage } from "./features/dashboard/OverviewPage";
import { SettingsPage } from "./features/dashboard/SettingsPage";
import { BusinessProfilePage } from "./features/discovery/BusinessProfilePage";
import { DiscoverPage } from "./features/discovery/DiscoverPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { RouteErrorPage } from "./pages/RouteErrorPage";
import { StatusPage } from "./pages/StatusPage";

export const router = createBrowserRouter([
  {
    element: <RootLayout />,
    errorElement: <RouteErrorPage />,
    children: [
      { index: true, element: <DiscoverPage /> },
      { path: "b/:businessId", element: <BusinessProfilePage /> },
      { path: "login", element: <LoginPage /> },
      { path: "register", element: <RegisterPage /> },
      { path: "status", element: <StatusPage /> },
      {
        element: <RequireAuth />,
        children: [
          { path: "account", element: <AccountPage /> },
          { path: "dashboard", element: <MyBusinessesPage /> },
          { path: "dashboard/new", element: <CreateBusinessPage /> },
          {
            path: "dashboard/:businessId",
            element: <DashboardLayout />,
            children: [
              { index: true, element: <OverviewPage /> },
              { path: "settings", element: <SettingsPage /> },
              { path: "members", element: <MembersPage /> },
            ],
          },
        ],
      },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
]);
