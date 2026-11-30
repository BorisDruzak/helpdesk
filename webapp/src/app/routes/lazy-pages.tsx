import { lazy } from "react";

export const TicketListPage = lazy(() =>
  import("../../pages/tickets/list-page").then((module) => ({ default: module.TicketListPage })),
);

export const TicketDetailPage = lazy(() =>
  import("../../pages/tickets/list-page").then((module) => ({ default: module.TicketListPage })),
);

export const TicketPassportPrintPage = lazy(() =>
  import("../../pages/tickets/passport-print-page").then((module) => ({
    default: module.TicketPassportPrintPage,
  })),
);

export const SupportCommandCenterPage = lazy(() =>
  import("../../pages/support/command-center-page").then((module) => ({ default: module.SupportCommandCenterPage })),
);

export const ApprovalConsentCenterPage = lazy(() =>
  import("../../pages/support/approval-consent-center-page").then((module) => ({
    default: module.ApprovalConsentCenterPage,
  })),
);

export const ReportsPage = lazy(() =>
  import("../../pages/reports").then((module) => ({ default: module.ReportsPage })),
);

export const HelpPage = lazy(() =>
  import("../../pages/help").then((module) => ({ default: module.HelpPage })),
);

export const RequesterTicketPage = lazy(() =>
  import("../../pages/requester-ticket").then((module) => ({ default: module.RequesterTicketPage })),
);

export const RequesterHomePage = lazy(() =>
  import("../../pages/requester/home-page").then((module) => ({ default: module.RequesterHomePage })),
);

export const RequesterNewRequestPage = lazy(() =>
  import("../../pages/requester/new-request-page").then((module) => ({ default: module.RequesterNewRequestPage })),
);

export const RequesterTicketsPage = lazy(() =>
  import("../../pages/requester/tickets-page").then((module) => ({ default: module.RequesterTicketsPage })),
);

export const RequesterTicketChatPage = lazy(() =>
  import("../../pages/requester/ticket-chat-page").then((module) => ({ default: module.RequesterTicketChatPage })),
);

export const RequesterProfilePage = lazy(() =>
  import("../../pages/requester/profile-page").then((module) => ({ default: module.RequesterProfilePage })),
);

export const RequesterDevicesPage = lazy(() =>
  import("../../pages/requester/devices-page").then((module) => ({ default: module.RequesterDevicesPage })),
);

export const RequesterDeviceLinkPage = lazy(() =>
  import("../../pages/requester/device-link-page").then((module) => ({ default: module.RequesterDeviceLinkPage })),
);

export const SettingsPage = lazy(() =>
  import("../../pages/settings").then((module) => ({ default: module.SettingsPage })),
);

export const AdminCenterPage = lazy(() =>
  import("../../pages/admin").then((module) => ({ default: module.AdminCenterPage })),
);

export const AdminDevicePage = lazy(() =>
  import("../../pages/admin/device-page").then((module) => ({ default: module.AdminDevicePage })),
);

export const AdminOperationDetailPage = lazy(() =>
  import("../../pages/admin/operation-detail-page").then((module) => ({ default: module.AdminOperationDetailPage })),
);

export const AdminAiIntegrationPage = lazy(() =>
  import("../../pages/admin/ai-integration-page").then((module) => ({ default: module.AdminAiIntegrationPage })),
);

export const AdminVkTeamsPage = lazy(() =>
  import("../../pages/admin/vk-teams-page").then((module) => ({ default: module.AdminVkTeamsPage })),
);

export const AdminUsersPage = lazy(async () => {
  const [users, registry] = await Promise.all([
    import("../../pages/admin/users-page"),
    import("../../pages/admin/registry-page"),
  ]);
  return { default: () => <users.AdminUsersPage renderOperations={personId => <registry.RegistryPersonOperations personId={personId} />} /> };
});

export const AdminCapabilitiesPage = lazy(() =>
  import("../../pages/admin/capabilities-page").then((module) => ({ default: module.AdminCapabilitiesPage })),
);

export const AdminFormsPage = lazy(() =>
  import("../../pages/admin/forms-page").then((module) => ({ default: module.AdminFormsPage })),
);

export const AdminInventoryPage = lazy(() =>
  import("../../pages/admin/inventory-page").then((module) => ({ default: module.AdminInventoryPage })),
);

export const AdminObserverPage = lazy(() =>
  import("../../pages/admin/observer-page").then((module) => ({ default: module.AdminObserverPage })),
);

export const AdminTechPage = lazy(() =>
  import("../../pages/admin/tech-page").then((module) => ({ default: module.AdminTechPage })),
);

export const AdminPlaybooksPage = lazy(() =>
  import("../../pages/admin/playbooks-page").then((module) => ({ default: module.AdminPlaybooksPage })),
);

export const AdminPolicyHealthPage = lazy(() =>
  import("../../pages/admin/policy-health-page").then((module) => ({ default: module.AdminPolicyHealthPage })),
);

export const AdminServiceCatalogPage = lazy(() =>
  import("../../pages/admin/service-catalog-page").then((module) => ({ default: module.AdminServiceCatalogPage })),
);

export const AdminQualityPage = lazy(() =>
  import("../../pages/admin/quality-page").then((module) => ({ default: module.AdminQualityPage })),
);

export const AdminProblemsPage = lazy(() =>
  import("../../pages/admin/problems-page").then((module) => ({ default: module.AdminProblemsPage })),
);

export const AdminChangesPage = lazy(() =>
  import("../../pages/admin/changes-page").then((module) => ({ default: module.AdminChangesPage })),
);

export const AdminRegistryPage = lazy(() =>
  import("../../pages/admin/registry-page").then((module) => ({ default: module.AdminRegistryPage })),
);

export const AdminRequestTemplateStudioPage = lazy(() =>
  import("../../pages/admin/request-template-studio-page").then((module) => ({ default: module.AdminRequestTemplateStudioPage })),
);

export const ServiceSettingsPage = lazy(() => import("../../pages/settings").then(module => ({default: module.ServiceSettingsPage})));
