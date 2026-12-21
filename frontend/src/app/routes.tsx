import type { RouteObject } from "react-router";

import {
  CHANGE_PASSWORD_PATH,
  GuestOnly,
  RequireAuth,
  RequirePermission,
  TWO_FACTOR_PATH,
} from "../auth/guards";
import { AppLayout } from "../layout/AppLayout";
import { AuditPage } from "../modules/audit/AuditPage";
import { PublicBookingPage } from "../modules/booking/PublicBookingPage";
import { ClientPage } from "../modules/clients/ClientPage";
import { ClientsPage } from "../modules/clients/ClientsPage";
import { CompaniesPage } from "../modules/companies/CompaniesPage";
import { CompanyPage } from "../modules/companies/CompanyPage";
import { EstiPage } from "../modules/esti/EstiPage";
import { HotelPage } from "../modules/hotels/HotelPage";
import { HotelsPage } from "../modules/hotels/HotelsPage";
import { InvoicePage } from "../modules/invoicing/InvoicePage";
import { InvoicesPage } from "../modules/invoicing/InvoicesPage";
import { NomenclaturesPage } from "../modules/nomenclatures/NomenclaturesPage";
import { VatCategoryPage } from "../modules/nomenclatures/VatLists";
import { RatePlanPage } from "../modules/pricing/RatePlanPage";
import { ReportsPage } from "../modules/reports/ReportsPage";
import { GuestsPage } from "../modules/reservations/GuestsPage";
import { NewReservationPage } from "../modules/reservations/NewReservationPage";
import { ReservationPage } from "../modules/reservations/ReservationPage";
import { RoomChartPage } from "../modules/reservations/RoomChartPage";
import { ReservationsPage } from "../modules/reservations/ReservationsPage";
import { RolesPage } from "../modules/roles/RolesPage";
import { HotelServicePage } from "../modules/services/HotelServicePage";
import { SupplierPage } from "../modules/suppliers/SupplierPage";
import { SuppliersPage } from "../modules/suppliers/SuppliersPage";
import { UsersPage } from "../modules/users/UsersPage";
import { ChangePasswordPage } from "../pages/ChangePasswordPage";
import { DashboardPage } from "../pages/DashboardPage";
import { LoginPage } from "../pages/LoginPage";
import { NotFoundPage } from "../pages/NotFoundPage";
import { SuperadminRecoveryPage } from "../pages/SuperadminRecoveryPage";
import { TwoFactorPage } from "../pages/TwoFactorPage";

export const routes: RouteObject[] = [
  {
    element: <GuestOnly />,
    children: [{ path: "/login", element: <LoginPage /> }],
  },
  // For guests, without login. The site of the hotel links to it.
  { path: "/book/:slug", element: <PublicBookingPage /> },
  // Not linked anywhere: used only together with a code from the DBA (docs/recovery/).
  { path: "/recovery", element: <SuperadminRecoveryPage /> },
  {
    element: <RequireAuth />,
    children: [
      {
        element: <AppLayout />,
        children: [
          { index: true, element: <DashboardPage /> },
          { path: CHANGE_PASSWORD_PATH, element: <ChangePasswordPage /> },
          { path: TWO_FACTOR_PATH, element: <TwoFactorPage /> },
          // Every report has a right of its own; the page asks the server which ones may be opened.
          { path: "/reports/:name?", element: <ReportsPage /> },
          {
            element: <RequirePermission code="properties.view" />,
            children: [
              { path: "/hotels", element: <HotelsPage /> },
              { path: "/hotels/:id", element: <HotelPage /> },
              {
                element: <RequirePermission code="services.view" />,
                children: [{ path: "/hotels/:hotelId/services/:id", element: <HotelServicePage /> }],
              },
              {
                element: <RequirePermission code="prices.view" />,
                children: [{ path: "/hotels/:hotelId/rate-plans/:id", element: <RatePlanPage /> }],
              },
            ],
          },
          {
            element: <RequirePermission code="reservations.view" />,
            children: [
              { path: "/reservations", element: <ReservationsPage /> },
              { path: "/room-chart", element: <RoomChartPage /> },
              { path: "/reservations/:id", element: <ReservationPage /> },
            ],
          },
          {
            element: <RequirePermission code="guests.view" />,
            children: [{ path: "/guests", element: <GuestsPage /> }],
          },
          {
            element: <RequirePermission code="guests.esti" />,
            children: [{ path: "/esti", element: <EstiPage /> }],
          },
          {
            element: <RequirePermission code="invoices.view" />,
            children: [
              { path: "/invoices", element: <InvoicesPage /> },
              { path: "/invoices/:id", element: <InvoicePage /> },
            ],
          },
          {
            element: <RequirePermission code="reservations.manage" />,
            children: [{ path: "/reservations/new", element: <NewReservationPage /> }],
          },
          {
            element: <RequirePermission code="clients.view" />,
            children: [
              { path: "/clients", element: <ClientsPage /> },
              { path: "/clients/:id", element: <ClientPage /> },
            ],
          },
          {
            element: <RequirePermission code="suppliers.view" />,
            children: [
              { path: "/suppliers", element: <SuppliersPage /> },
              { path: "/suppliers/:id", element: <SupplierPage /> },
            ],
          },
          {
            element: <RequirePermission code="companies.view" />,
            children: [
              { path: "/companies", element: <CompaniesPage /> },
              { path: "/companies/:id", element: <CompanyPage /> },
            ],
          },
          {
            element: <RequirePermission code="nomenclatures.view" />,
            children: [
              { path: "/nomenclatures/:list?", element: <NomenclaturesPage /> },
              { path: "/nomenclatures/vat/:id", element: <VatCategoryPage /> },
            ],
          },
          {
            element: <RequirePermission code="users.view" />,
            children: [{ path: "/users", element: <UsersPage /> }],
          },
          {
            element: <RequirePermission code="roles.view" />,
            children: [{ path: "/roles", element: <RolesPage /> }],
          },
          {
            element: <RequirePermission code="audit.view" />,
            children: [{ path: "/audit", element: <AuditPage /> }],
          },
        ],
      },
    ],
  },
  { path: "*", element: <NotFoundPage /> },
];
