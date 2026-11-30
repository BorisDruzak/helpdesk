import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { VkTeamsLoginButton } from "./vk-teams-login";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("the VK Teams login button is shown only when the bot is enabled", async () => {
  const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ status: "success", data: { enabled: true } }) });
  vi.stubGlobal("fetch", fetch);
  render(<VkTeamsLoginButton />);

  expect(await screen.findByRole("button", { name: "Войти через VK Teams" })).toBeVisible();
  expect(fetch).toHaveBeenCalledWith("/api/web/session/vk-teams/capability", expect.anything());
});

test("failure to open the bot keeps the normal login page available", async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce({ ok: true, json: async () => ({ status: "success", data: { enabled: true } }) })
    .mockRejectedValueOnce(new Error("network failure"));
  vi.stubGlobal("fetch", fetch);
  render(<VkTeamsLoginButton />);
  fireEvent.click(await screen.findByRole("button", { name: "Войти через VK Teams" }));

  expect(await screen.findByRole("alert")).toHaveTextContent("Не удалось открыть бота VK Teams");
  await waitFor(() => expect(screen.getByRole("button", { name: "Войти через VK Teams" })).toBeEnabled());
});
