import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { VkTeamsConfirmPage, VkTeamsLoginButton } from "./vk-teams-login";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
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

test("a link without its fragment accepts the one-time code copied from the bot", async () => {
  const intent = "a".repeat(32);
  const proof = "Z".repeat(43);
  const fetch = vi.fn()
    .mockResolvedValueOnce({ ok: false, json: async () => ({ status: "error", error_code: "VK_LOGIN_INVALID" }) })
    .mockResolvedValue({
      ok: true, json: async () => ({ status: "success", data: { mode: "confirm", vk_user_id: "42", user_login: "fixture" } }),
    });
  vi.stubGlobal("fetch", fetch);
  window.history.replaceState(null, "", "/app/auth/vk-teams");
  render(<VkTeamsConfirmPage />);

  const input = await screen.findByLabelText("Одноразовый код");
  expect(fetch).toHaveBeenCalledWith("/api/web/session/vk-teams/inspect", expect.objectContaining({ body: "{}" }));
  fetch.mockClear();
  fireEvent.change(input, { target: { value: "invalid" } });
  fireEvent.click(screen.getByRole("button", { name: "Проверить код" }));
  expect(screen.getByRole("alert")).toHaveTextContent("Скопируйте одноразовый код целиком");
  expect(fetch).not.toHaveBeenCalled();

  fireEvent.change(input, { target: { value: `${intent}.${proof}` } });
  fireEvent.click(screen.getByRole("button", { name: "Проверить код" }));
  expect(await screen.findByRole("button", { name: "Подтвердить" })).toBeVisible();
  expect(fetch).toHaveBeenCalledWith("/api/web/session/vk-teams/inspect", expect.objectContaining({
    method: "POST", body: JSON.stringify({ fragment: `#intent=${intent}&proof=${proof}` }),
  }));
  expect(window.location.href).not.toContain(proof);
  expect(screen.queryByLabelText("Одноразовый код")).not.toBeInTheDocument();
});

test("a clean callback URL can restore its browser handoff without showing the code form", async () => {
  const fetch = vi.fn().mockResolvedValue({
    ok: true, json: async () => ({ status: "success", data: { mode: "confirm", vk_user_id: "42", user_login: "fixture" } }),
  });
  vi.stubGlobal("fetch", fetch);
  window.history.replaceState(null, "", "/app/auth/vk-teams");
  render(<VkTeamsConfirmPage />);

  expect(await screen.findByRole("button", { name: "Подтвердить" })).toBeVisible();
  expect(fetch).toHaveBeenCalledWith("/api/web/session/vk-teams/inspect", expect.objectContaining({ body: "{}" }));
  expect(screen.queryByLabelText("Одноразовый код")).not.toBeInTheDocument();
});
