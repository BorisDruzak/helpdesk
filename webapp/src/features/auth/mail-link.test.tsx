
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { captureMailLink, MailLinkPage, pendingMailLink } from "./mail-link";

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

it("removes the recovery token from the URL before showing an explicit submit form", async () => {
  const token = "1".repeat(32) + "." + "a".repeat(43);
  window.history.replaceState(null, "", "/app/login#mail-reset=" + token);
  const fetch = vi.fn(async () => Response.json({ completed: true }));
  vi.stubGlobal("fetch", fetch);

  captureMailLink();
  const link = pendingMailLink();
  expect(window.location.hash).toBe("");
  expect(link).not.toBeNull();
  if (!link) return;
  render(<MemoryRouter><MailLinkPage link={link} /></MemoryRouter>);

  expect(fetch).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText("Новый пароль"), { target: { value: "NewPassword123!" } });
  fireEvent.change(screen.getByLabelText("Повторите пароль"), { target: { value: "NewPassword123!" } });
  fireEvent.click(screen.getByRole("button", { name: "Сохранить новый пароль" }));
  expect(await screen.findByText("Пароль изменён. Войдите с новым паролем.")).toBeVisible();
  expect(fetch).toHaveBeenCalledWith(
    "/api/web/session/mail/reset", expect.objectContaining({ method: "POST" }),
  );
});
