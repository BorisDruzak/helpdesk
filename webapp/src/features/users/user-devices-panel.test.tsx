import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, it } from "vitest";
import type { AdminDeviceUserBinding, AdminRegistryPayload } from "../admin/api";
import { UserDevicesPanel } from "./user-devices-panel";

const binding = (device: string, person: string, status = "active"): AdminDeviceUserBinding => ({
  binding_id: device, device_id: device, asset_id: device, person_id: person,
  person_name: null, relationship_type: "primary_user", status, confirmed_at: null, confirmed_by_admin: null,
});
const registry = {
  active_bindings: [binding("pc-1", "person-1"), binding("pc-2", "person-2"), binding("pc-3", "person-1", "revoked")],
  assets: [
    { id: "pc-1", device_id: "pc-1", hostname: "Workstation 1", inventory_number: "INV-001" },
    { id: "pc-2", device_id: "pc-2", hostname: "Workstation 2" },
    { id: "pc-3", device_id: "pc-3", hostname: "Workstation 3" },
  ] as AdminRegistryPayload["assets"],
};

it("opens only actively assigned devices within the selected user card", () => {
  render(<MemoryRouter initialEntries={["/app/admin/users?person=person-1&card_tab=devices"]}>
    <UserDevicesPanel personId="person-1" registry={registry} />
  </MemoryRouter>);
  expect(screen.queryByText("Workstation 2")).not.toBeInTheDocument();
  expect(screen.queryByText("Workstation 3")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("link", { name: "Workstation 1" }));
  expect(screen.getByRole("heading", { name: "Workstation 1" })).toBeVisible();
  expect(screen.getByText("INV-001")).toBeVisible();
  expect(screen.getByRole("link", { name: "Открыть Endpoint Console" })).toHaveAttribute("href", "https://endpoint.sosnadmin.local/admin");
});

it("does not show a linked device from another user when passed in the URL", () => {
  render(<MemoryRouter initialEntries={["/app/admin/users?person=person-1&card_tab=devices&device=pc-2"]}>
    <UserDevicesPanel personId="person-1" registry={registry} />
  </MemoryRouter>);
  expect(screen.getByRole("alert")).toHaveTextContent("У этого пользователя нет активной привязки к выбранному устройству");
  expect(screen.queryByText("Workstation 2")).not.toBeInTheDocument();
});
