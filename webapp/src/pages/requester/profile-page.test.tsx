import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Link, RouterProvider, createMemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SessionProvider, useSession } from "../../features/auth/session-provider";
import { RequesterProfilePage } from "./profile-page";

function jsonResponse(payload: unknown, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderProfilePage(initialEntry = "/app/requester/profile") {
  const page = (
    <>
      <Link to="/app/requester/devices">Устройства</Link>
      <RequesterProfilePage />
    </>
  );
  const router = createMemoryRouter(
    [
      { path: "/app/requester/profile", element: page },
      { path: "/app/requester/profile/setup", element: page },
      { path: "/app/requester", element: <p>Главная заявителя</p> },
      { path: "/app/requester/devices", element: <p>Страница устройств</p> },
    ],
    { initialEntries: [initialEntry] },
  );

  function AuthenticatedProfile() {
    const { session } = useSession();
    return session ? <RouterProvider router={router} /> : null;
  }

  return render(
    <SessionProvider>
      <AuthenticatedProfile />
    </SessionProvider>,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("RequesterProfilePage", () => {
  it.each([true, false])("offers to connect VK Teams in the profile with completion %s", async (complete) => {
    installProfileMock({ complete, vkTeamsEnabled: true });
    renderProfilePage();

    const integration = await screen.findByRole("region", { name: "VK Teams" });
    expect(integration).toHaveTextContent("Подключить VK Teams");
  });

  it("shows and preserves an existing archived department without offering it to new profiles", async () => {
    installProfileMock({archivedDepartment:true});
    renderProfilePage();
    expect(await screen.findByText("Исторический отдел")).toBeInTheDocument();
    expect(screen.queryByText("dept-it")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button",{name:"Редактировать"}));
    expect(screen.getByLabelText("Отдел")).toHaveValue("dept-it");
    expect(screen.getByRole("option",{name:"Исторический отдел"})).toBeDisabled();
  });
  it("renders a safe read mode without provider, verified or Registry status details", async () => {
    const fetchMock = installProfileMock();
    renderProfilePage();

    expect(await screen.findByRole("heading", { name: "Профиль" })).toBeInTheDocument();
    expect(screen.getAllByText("Иван Петров").length).toBeGreaterThan(0);
    expect(screen.getByText("ИТ")).toBeInTheDocument();
    expect(screen.queryByText("Екатеринбург")).not.toBeInTheDocument();
    expect(screen.getByText("4567")).toBeInTheDocument();
    expect(screen.queryByText(/Registry/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/verified/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/provider/i)).not.toBeInTheDocument();
    expect(screen.queryByText("active")).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.map(([url]) => url)).not.toContain("/api/web/session/vk-teams/link");
  });

  it("renders account login and active device links from requester profile detail", async () => {
    installProfileMock();
    renderProfilePage();

    expect(await screen.findByRole("heading", { name: "Профиль" })).toBeInTheDocument();
    expect(screen.getByText("ivan.account@example.test")).toBeInTheDocument();
    expect(screen.getByText("1 активная: WORKSTATION-1")).toBeInTheDocument();
    expect(screen.queryByText("binding-1")).not.toBeInTheDocument();
  });

  it("renders admin-published custom fields and saves internal extension when phone is blank", async () => {
    const fetchMock = installProfileMock({ complete: false });
    renderProfilePage("/app/requester/profile/setup?next=/app/requester/new");

    expect(await screen.findByRole("heading", { name: "Заполните профиль" })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("ФИО"), { target: { value: "Иван Петров" } });
    fireEvent.click(screen.getByRole("button", { name: "Продолжить" }));
    fireEvent.change(screen.getByLabelText("Телефон"), { target: { value: "" } });
    fireEvent.change(screen.getByLabelText("Внутренний номер"), { target: { value: "8899" } });
    fireEvent.change(screen.getByLabelText("Отдел"), { target: { value: "dept-it" } });
    fireEvent.change(screen.getByLabelText("Центр затрат"), { target: { value: "CC-42" } });
    fireEvent.click(screen.getByRole("button", { name: "Сохранить профиль" }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/web/requester/profile",
        expect.objectContaining({
          method: "PUT",
          body: JSON.stringify({
            person_id: "person-1",
            full_name: "Иван Петров",
            department_id: "dept-it",
            phone: "",
            internal_extension: "8899",
            custom_fields: { cost_center: "CC-42" },
          }),
        }),
      );
    });
    expect(await screen.findByText("Главная заявителя")).toBeInTheDocument();
  });

  it("warns before canceling unsaved profile changes", async () => {
    installProfileMock({ complete: false });
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(false);
    renderProfilePage("/app/requester/profile/setup");

    await screen.findByLabelText("ФИО");
    fireEvent.click(screen.getByRole("button", { name: "Продолжить" }));
    fireEvent.change(screen.getByLabelText("Внутренний номер"), { target: { value: "9999" } });
    fireEvent.click(screen.getByRole("button", { name: "Отменить" }));

    expect(confirmSpy).toHaveBeenCalledWith("Есть несохраненные изменения профиля. Отменить их?");
    expect(screen.getByLabelText("Внутренний номер")).toHaveValue("9999");
  });

  it("blocks sidebar navigation while profile changes are unsaved", async () => {
    installProfileMock({ complete: false });
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(false);
    renderProfilePage("/app/requester/profile/setup");

    await screen.findByLabelText("ФИО");
    fireEvent.click(screen.getByRole("button", { name: "Продолжить" }));
    fireEvent.change(screen.getByLabelText("Внутренний номер"), { target: { value: "9999" } });
    fireEvent.click(screen.getByRole("link", { name: "Устройства" }));

    expect(confirmSpy).toHaveBeenCalledWith("Есть несохраненные изменения профиля. Покинуть страницу?");
    expect(screen.queryByText("Страница устройств")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Внутренний номер")).toHaveValue("9999");
  });

  it("focuses the first missing profile field and does not expose technical keys in accessible names", async () => {
    installProfileMock({ complete: false });
    renderProfilePage("/app/requester/profile/setup");

    await screen.findByLabelText("ФИО");
    fireEvent.click(screen.getByRole("button", { name: "Продолжить" }));
    const department = screen.getByLabelText("Отдел");
    fireEvent.click(screen.getByRole("button", { name: "Сохранить профиль" }));

    await waitFor(() => expect(department).toHaveFocus());
    expect(screen.getByRole("alert")).toHaveTextContent("Заполните обязательные поля");
    expect(screen.queryByLabelText(/full_name|department_id|location_id|cost_center/i)).not.toBeInTheDocument();
  });
});

function installProfileMock({
  complete = true,
  archivedDepartment = false,
  vkTeamsEnabled = false,
}: { complete?: boolean; archivedDepartment?: boolean; vkTeamsEnabled?: boolean } = {}) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url === "/api/web/session/me") {
      return jsonResponse({
        status: "success",
        data: {
          user_login: "ivan.account@example.test",
          actor_role: "user",
          auth_type: "ui_token",
          vk_teams_enabled: vkTeamsEnabled,
          default_workspace: "requester",
          available_workspaces: ["requester"],
        },
      });
    }
    if (vkTeamsEnabled && url === "/api/web/session/vk-teams/link") {
      return jsonResponse({ status: "success", data: { enabled: true, connected: false } });
    }
    if (url === "/api/web/requester/profile") {
      if (init?.method === "PUT") {
        return jsonResponse({
          status: "success",
          data: {
            profile: {
              person_id: "person-1",
              full_name: "Иван Петров",
              display_name: "Иван Петров",
              phone: null,
              internal_extension: "8899",
              department_id: "dept-it",
              location_id: "loc-ekb",
              custom_fields: { cost_center: "CC-42" },
            },
            profile_completion: {
              complete: true,
              status: "complete",
              setup_path: "/app/requester/profile/setup",
              required_fields: [],
              missing_fields: [],
              blocks: { ticket_create: false, ticket_preview: false },
            },
            profile_policy: { required: true },
            profile_schema: profileSchema,
          },
        });
      }
      return jsonResponse({
        status: "success",
        data: {
          profile: {
            person_id: "person-1",
            full_name: complete ? "Иван Петров" : "",
            display_name: "Иван Петров",
            email: "ivan@example.test",
            phone: complete ? "+7 343 000-00-01" : "",
            internal_extension: complete ? "4567" : "",
            department_id: complete ? "dept-it" : "",
            location_id: complete ? "loc-ekb" : "",
            status: "active",
            custom_fields: complete ? { cost_center: "CC-10" } : {},
          },
          requester_context: {profile:{department:archivedDepartment ? "Исторический отдел" : "ИТ"}},
          account_summary: {
            login: "ivan.account@example.test",
            display_name: "Иван Петров",
            email: "ivan@example.test",
            linked_profile: true,
          },
          devices: complete
            ? [
                {
                  device_id: "device-1",
                  binding_id: "binding-1",
                  binding_status: "active",
                  relationship_type: "primary_user",
                  hostname: "WORKSTATION-1",
                },
              ]
            : [],
          active_bindings: complete
            ? [
                {
                  binding_id: "binding-1",
                  device_id: "device-1",
                  relationship_type: "primary_user",
                  status: "active",
                },
              ]
            : [],
          pending_registration_claims: [],
          profile_completion: {
            complete,
            status: complete ? "complete" : "required",
            setup_path: "/app/requester/profile/setup",
            required_fields: profileSchema.required_fields,
            missing_fields: complete
              ? []
              : [
                  { key: "full_name", label: "ФИО" },
                  { key: "department_id", label: "Подразделение" },
                  { key: "location_id", label: "Локация" },
                  { key: "phone", label: "Телефон или внутренний номер" },
                  { key: "cost_center", label: "Центр затрат" },
                ],
            blocks: { ticket_create: !complete, ticket_preview: !complete },
          },
          profile_policy: { required: true },
          profile_schema: profileSchema,
        },
      });
    }
    if (url === "/api/registry/options") {
      return jsonResponse({
        status: "success",
        data: {
          departments: archivedDepartment ? [] : [{ value: "dept-it", label: "ИТ" }],
          locations: [{ value: "loc-ekb", label: "Екатеринбург" }],
        },
      });
    }
    throw new Error(`Unexpected profile fetch: ${url}`);
  });
  vi.stubGlobal("fetch", fetchMock as typeof fetch);
  return fetchMock;
}

const profileSchema = {
  schema_key: "requester_profile",
  fields: [
    { key: "full_name", label: "ФИО", type: "text", required: true, visible: true, system: true, editable: true },
    { key: "login_identity", label: "Логин учетной записи", type: "identity", required: false, visible: true, system: true, editable: false },
    {
      key: "department_id",
      label: "Подразделение",
      type: "select",
      required: true,
      visible: true,
      system: true,
      editable: true,
      options: [{ value: "dept-it", label: "ИТ" }],
    },
    {
      key: "location_id",
      label: "Локация",
      type: "select",
      required: true,
      visible: true,
      system: true,
      editable: true,
      options: [{ value: "loc-ekb", label: "Екатеринбург" }],
    },
    { key: "phone", label: "Телефон", type: "phone", required: true, visible: true, system: true, editable: true },
    { key: "internal_extension", label: "Внутренний номер", type: "phone", visible: true, editable: true },
    { key: "active_device_links", label: "Активные привязки устройств", type: "device_links", required: false, visible: true, system: true, editable: false },
    { key: "cost_center", label: "Центр затрат", type: "text", required: true, visible: true, custom: true, editable: true },
  ],
  custom_fields: [
    { key: "cost_center", label: "Центр затрат", type: "text", required: true, visible: true, custom: true, editable: true },
  ],
  required_fields: [
    { key: "full_name", label: "ФИО" },
    { key: "department_id", label: "Подразделение" },
    { key: "location_id", label: "Локация" },
    { key: "phone", label: "Телефон или внутренний номер" },
    { key: "cost_center", label: "Центр затрат" },
  ],
};
