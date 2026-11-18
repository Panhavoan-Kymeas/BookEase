import { createBrowserRouter } from "react-router";

import { RequireAuth } from "./auth/RequireAuth";
import { RootLayout } from "./components/layout/RootLayout";
import { AcceptInvitationPage } from "./features/account/AcceptInvitationPage";
import { AccountPage } from "./features/account/AccountPage";
import { MyAppointmentsPage } from "./features/appointments/MyAppointmentsPage";
import { BookingPage } from "./features/booking/BookingPage";
import { LoginPage } from "./features/account/LoginPage";
import { RegisterPage } from "./features/account/RegisterPage";
import { CreateBusinessPage } from "./features/dashboard/CreateBusinessPage";
import { AppointmentsPage } from "./features/dashboard/AppointmentsPage";
import { CalendarPage } from "./features/dashboard/CalendarPage";
import { CustomersPage } from "./features/dashboard/CustomersPage";
import { DashboardLayout } from "./features/dashboard/DashboardLayout";
import { EmployeeDetailPage } from "./features/dashboard/EmployeeDetailPage";
import { EmployeesPage } from "./features/dashboard/EmployeesPage";
import { HolidaysPage } from "./features/dashboard/HolidaysPage";
import { MembersPage } from "./features/dashboard/MembersPage";
import { MyBusinessesPage } from "./features/dashboard/MyBusinessesPage";
import { OverviewPage } from "./features/dashboard/OverviewPage";
import { PaymentsPage } from "./features/dashboard/PaymentsPage";
import { ServicesPage } from "./features/dashboard/ServicesPage";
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
      { path: "b/:businessId/book", element: <BookingPage /> },
      { path: "login", element: <LoginPage /> },
      { path: "register", element: <RegisterPage /> },
      { path: "status", element: <StatusPage /> },
      {
        element: <RequireAuth />,
        children: [
          { path: "account", element: <AccountPage /> },
          { path: "appointments", element: <MyAppointmentsPage /> },
          { path: "invitations/accept", element: <AcceptInvitationPage /> },
          { path: "dashboard", element: <MyBusinessesPage /> },
          { path: "dashboard/new", element: <CreateBusinessPage /> },
          {
            path: "dashboard/:businessId",
            element: <DashboardLayout />,
            children: [
              { index: true, element: <OverviewPage /> },
              { path: "settings", element: <SettingsPage /> },
              { path: "members", element: <MembersPage /> },
              { path: "appointments", element: <AppointmentsPage /> },
              { path: "calendar", element: <CalendarPage /> },
              { path: "customers", element: <CustomersPage /> },
              { path: "payments", element: <PaymentsPage /> },
              { path: "employees", element: <EmployeesPage /> },
              { path: "employees/:employeeId", element: <EmployeeDetailPage /> },
              { path: "services", element: <ServicesPage /> },
              { path: "holidays", element: <HolidaysPage /> },
            ],
          },
        ],
      },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
]);
