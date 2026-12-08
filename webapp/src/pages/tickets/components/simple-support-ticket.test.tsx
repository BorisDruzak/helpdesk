import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { SupportTicketDetailPayload } from "../../../features/queues/api";
import { SimpleSupportTicket } from "./simple-support-ticket";

const detail = { ticket: { ticket_id: "one", ticket_code: "T-001", title: "Принтер", description: "Не печатает", status: "queued", status_label: "В очереди", assignee_id: null, priority: "P2", queue: { name: "Поддержка" } },
  request_form: { rows: [{ key: "room", label: "Кабинет", value: "205" }] }, actions: { status_options: [{ value: "in_progress", label: "В работе" }], take_in_work: { allowed: true, reason_code: null, reason: null }, can_send_internal_note: true }, snapshot: { device: {} }, timeline: [],
} as unknown as SupportTicketDetailPayload;

describe("simple support ticket", () => {
  it("sends the result for employee acceptance instead of offering final closure", () => {
    render(<SimpleSupportTicket detail={{ ...detail, ticket: { ...detail.ticket, status: "resolved", assignee_id: "operator" }, actions: { ...detail.actions, requester_confirmation_required: true, status_options: [] } }} actorId="operator" canWork onStatus={vi.fn()} onResolve={vi.fn()} onAdvanced={vi.fn()} onQueue={vi.fn()} conversation={null} />);
    expect(screen.queryByRole("button", { name: "Закрыть обращение" })).not.toBeInTheDocument();
    expect(screen.getByText("Решение отправлено сотруднику. Ожидаем подтверждение: сотрудник может закрыть обращение или вернуть его в работу.")).toBeVisible();
  });

  it("offers an explicit claim instead of resolution for an unassigned in-progress admin ticket", () => {
    const claim = vi.fn();
    render(<SimpleSupportTicket detail={{ ...detail, ticket: { ...detail.ticket, status: "in_progress", assignee_id: null }, actions: { ...detail.actions, status_options: [{ value: "resolved", label: "Решить" }] } }} actorId="admin" isAdmin canWork canAssign onClaim={claim} onStatus={vi.fn()} onResolve={vi.fn()} onAdvanced={vi.fn()} onQueue={vi.fn()} conversation={null} />);
    expect(screen.queryByRole("button", { name: /Решить/ })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Взять себе" }));
    expect(claim).toHaveBeenCalledOnce();
  });
  it("expands the entire long public result accessibly without exposing internal notes", () => {
    const result = "Восстановлено подключение.\n".repeat(30) + "Конечная проверка пройдена.";
    render(<SimpleSupportTicket detail={{ ...detail, ticket: { ...detail.ticket, requester_resolution_summary: result, resolution_summary: "Секретная внутренняя заметка", status: "closed" } }} actorId="operator" canWork onStatus={vi.fn()} onResolve={vi.fn()} onAdvanced={vi.fn()} onQueue={vi.fn()} conversation={null} />);
    const expand = screen.getByRole("button", { name: "Показать результат полностью" });
    expect(expand).toHaveAttribute("aria-expanded", "false");
    const targetId = expand.getAttribute("aria-controls")!;
    fireEvent.click(expand);
    expect(screen.getByRole("button", { name: "Свернуть результат" })).toHaveAttribute("aria-expanded", "true");
    expect(document.getElementById(targetId)).toHaveTextContent("Конечная проверка пройдена.");
    expect(document.getElementById(targetId)).toHaveAttribute("data-expanded", "true");
    expect(screen.queryByText("Секретная внутренняя заметка")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Свернуть результат" }));
    expect(document.getElementById(targetId)).toHaveAttribute("data-expanded", "false");
  });
  it("shows the problem and actual public result without opening a dialog", () => {
    render(<SimpleSupportTicket detail={{ ...detail, ticket: { ...detail.ticket, requester_resolution_summary: "Заменён картридж", resolution_summary: "Внутренняя диагностика", status: "closed" } }} actorId="operator" canWork onStatus={vi.fn()} onResolve={vi.fn()} onAdvanced={vi.fn()} onQueue={vi.fn()} conversation={null} />);
    expect(within(screen.getByRole("region", { name: "Контекст обращения" })).getByText("Не печатает")).toBeVisible();
    expect(screen.getByText("Заменён картридж")).toBeVisible();
    expect(screen.queryByText("Внутренняя диагностика")).not.toBeInTheDocument();
    expect(screen.getByText("205")).toBeInTheDocument();
  });

  it("offers resolve and close only when the server grants the combined action", () => {
    const resolve = vi.fn();
    render(<SimpleSupportTicket detail={{ ...detail, ticket: { ...detail.ticket, status: "in_progress", assignee_id: "operator" }, actions: { ...detail.actions, can_resolve_and_close: true, status_options: [{ value: "resolved", label: "Решено" }] } }} actorId="operator" canWork onStatus={vi.fn()} onResolve={resolve} onAdvanced={vi.fn()} onQueue={vi.fn()} conversation={null} />);
    fireEvent.click(screen.getByRole("button", { name: "Решить и закрыть" }));
    expect(resolve).toHaveBeenCalledOnce();
  });

  it("retains separate resolution for special policies", () => {
    render(<SimpleSupportTicket detail={{ ...detail, ticket: { ...detail.ticket, status: "in_progress", assignee_id: "operator" }, actions: { ...detail.actions, can_resolve_and_close: false, status_options: [{ value: "resolved", label: "Решено" }] } }} actorId="operator" canWork onStatus={vi.fn()} onResolve={vi.fn()} onAdvanced={vi.fn()} onQueue={vi.fn()} conversation={null} />);
    expect(screen.queryByRole("button", { name: "Решить и закрыть" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Решить обращение" })).toBeInTheDocument();
  });
  it("uses the server denial instead of offering an impossible take action", () => {
    const blocked = { ...detail, actions: { ...detail.actions, take_in_work: { allowed: false, reason_code: "ASSIGNEE_NOT_IN_QUEUE", reason: "Вы не состоите в очереди обращения." } } };
    render(<SimpleSupportTicket detail={blocked} actorId="operator" canWork canAssign onStatus={vi.fn()} onResolve={vi.fn()} onAdvanced={vi.fn()} onQueue={vi.fn()} conversation={null} />);
    expect(screen.queryByRole("button", { name: "Взять в работу" })).not.toBeInTheDocument();
    expect(screen.getByText("Вы не состоите в очереди обращения.")).toBeVisible();
    expect(screen.queryByText(/нажмите «Взять/)).not.toBeInTheDocument();
  });
  it("does not offer self-assignment without assignment permission", () => {
    render(<SimpleSupportTicket detail={detail} actorId="operator" canWork canAssign={false} onStatus={vi.fn()} onResolve={vi.fn()} onAdvanced={vi.fn()} onQueue={vi.fn()} conversation={null} />);
    expect(screen.queryByRole("button", { name: "Взять в работу" })).not.toBeInTheDocument();
  });

  it("shows compact content, scenario answers and a single take action without an agent", () => {
    const status = vi.fn();
    render(<SimpleSupportTicket detail={detail} actorId="operator" canWork onStatus={status} onResolve={vi.fn()} onAdvanced={vi.fn()} onQueue={vi.fn()} conversation={<div>Переписка</div>} />);
    const facts = screen.getByRole("complementary", { name: "Сведения об обращении" });
    const context = within(facts).getByRole("region", { name: "Контекст обращения" });
    expect(within(context).getByText("Не печатает")).toBeVisible();
    expect(within(context).getByText("205")).toBeVisible();
    expect(within(screen.getByRole("main")).queryByText("Не печатает")).not.toBeInTheDocument();
    expect(screen.getByText("205")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Взять в работу" }));
    expect(status).toHaveBeenCalledWith("in_progress");
    expect(screen.getByText(/Без агента/)).toBeInTheDocument();
    expect(screen.queryByText("Перед закрытием")).not.toBeInTheDocument();
  });

  it("does not let a second operator take an assigned ticket", () => {
    render(<SimpleSupportTicket detail={{ ...detail, ticket: { ...detail.ticket, assignee_id: "colleague", status: "assigned" } }} actorId="operator" canWork onStatus={vi.fn()} onResolve={vi.fn()} onAdvanced={vi.fn()} onQueue={vi.fn()} conversation={null} />);
    expect(screen.queryByRole("button", { name: "Начать работу" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Взять в работу" })).not.toBeInTheDocument();
    expect(screen.getByText(/Назначено другому/)).toBeInTheDocument();
  });
});

it("maps a sender to a directory result and classifies an email ticket", async () => {
  const sender = { id: "aaaaaaaabbbbbbbbccccccccdddddddd", email: "sender@example.test", state: "pending", target_kind: null, display_name: null, person_id: null,
    organization: null, department: null, updated_at: null, updated_by: null };
  let contact = sender as object;
  let canEditContact = true;
  let offering: string | null = null;
  const offerings = [{ offering_id: "print", label: "Не печатает", service_label: "Печать" }];
  const request = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    if (url.pathname === "/api/web/support/mail-contacts/people" && url.searchParams.get("q") === "Ива") {
      return Response.json({ status: "ok", data: { people: [{ person_id: "person-1", display_name: "Иванова Мария", department: "Канцелярия" }] } });
    }
    if (url.pathname === "/api/web/support/tickets/one/mail-contact") {
      if (init?.method === "PUT") {
        expect(JSON.parse(String(init.body))).toEqual({
          state: "mapped", target_kind: "person", display_name: null, person_id: "person-1", organization: null, department: null,
        });
        canEditContact = false;
        contact = { ...sender, state: "mapped", target_kind: "person", display_name: "Иванова Мария", person_id: "person-1", department: "Канцелярия" };
      }
      return Response.json({ status: "ok", data: { contact, requires_triage: !offering, sender_authenticated: false,
        can_edit_contact: canEditContact, can_manage_contact_state: false } });
    }
    if (url.pathname === "/api/web/support/tickets/one/mail-classification") {
      if (init?.method === "PUT") {
        expect(JSON.parse(String(init.body))).toEqual({ offering_id: "print" });
        offering = "print";
      }
      return Response.json({ status: "ok", data: { offerings, offering_id: offering } });
    }
    return new Response(null, { status: 404 });
  });
  vi.stubGlobal("fetch", request);
  try {
    render(<QueryClientProvider client={new QueryClient()}>
      <SimpleSupportTicket detail={{ ...detail, ticket: { ...detail.ticket, source: "email", requires_triage: true } }}
        canWork canReadMail canManageMail canClassifyMail onStatus={vi.fn()} onResolve={vi.fn()} onAdvanced={vi.fn()} onQueue={vi.fn()} conversation={null} />
    </QueryClientProvider>);
    const mail = screen.getByRole("region", { name: "Почтовое обращение" });
    expect(within(mail).getByText("Требует разбора")).toBeVisible();
    expect(await within(mail).findByText("sender@example.test")).toBeVisible();
    expect(within(mail).getByText("Подлинность отправителя не подтверждена")).toBeVisible();
    fireEvent.click(within(mail).getByRole("button", { name: "Сопоставить отправителя" }));
    const editor = within(mail).getByRole("form", { name: "Настройка почтового контакта" });
    expect(within(editor).queryByLabelText("Состояние")).not.toBeInTheDocument();
    expect(within(editor).getByText("Сопоставлен")).toBeVisible();
    fireEvent.change(within(editor).getByLabelText("Тип контакта"), { target: { value: "person" } });
    expect(within(editor).getByRole("button", { name: "Сохранить контакт" })).toBeDisabled();
    fireEvent.change(within(editor).getByRole("searchbox", { name: "Найти сотрудника" }), { target: { value: "Ива" } });
    fireEvent.click(await within(editor).findByRole("button", { name: /Иванова Мария/ }));
    fireEvent.click(within(editor).getByRole("button", { name: "Сохранить контакт" }));
    expect(await within(mail).findByText(/Иванова Мария.*Канцелярия/)).toBeVisible();
    expect(within(mail).queryByRole("button", { name: "Изменить почтовый контакт" })).not.toBeInTheDocument();
    fireEvent.click(within(mail).getByRole("button", { name: "Классифицировать обращение" }));
    expect(await within(mail).findByRole("option", { name: "Печать · Не печатает" })).toBeVisible();
    fireEvent.change(within(mail).getByLabelText("Вариант услуги"), { target: { value: "print" } });
    fireEvent.click(within(mail).getByRole("button", { name: "Сохранить классификацию" }));
    expect(await within(mail).findByText("Классификация сохранена.")).toBeVisible();
    expect(within(mail).queryByText("Требует разбора")).not.toBeInTheDocument();
  } finally {
    vi.unstubAllGlobals();
  }
});

it("shows origin and triage without requesting sender data for a role outside the contact API", () => {
  const request = vi.fn(async () => Response.json({ status: "error", error: "forbidden" }, { status: 403 }));
  vi.stubGlobal("fetch", request);
  try {
    render(<QueryClientProvider client={new QueryClient()}>
      <SimpleSupportTicket detail={{ ...detail, ticket: { ...detail.ticket, source: "email", requires_triage: true } }}
        canWork={false} onStatus={vi.fn()} onResolve={vi.fn()} onAdvanced={vi.fn()} onQueue={vi.fn()} conversation={null} />
    </QueryClientProvider>);
    const mail = screen.getByRole("region", { name: "Почтовое обращение" });
    expect(within(mail).getByText("Требует разбора")).toBeVisible();
    expect(within(mail).queryByRole("button", { name: "Классифицировать обращение" })).not.toBeInTheDocument();
    expect(request).not.toHaveBeenCalled();
  } finally {
    vi.unstubAllGlobals();
  }
});

it("allows an administrator to block the sender when the contact API grants state management", async () => {
  const sender = {
    id: "aaaaaaaabbbbbbbbccccccccdddddddd", email: "sender@example.test", state: "pending", target_kind: null,
    display_name: null, person_id: null, organization: null, department: null, updated_at: null, updated_by: null,
  };
  vi.stubGlobal("fetch", async (_input: RequestInfo | URL, init?: RequestInit) => {
    if (init?.method === "PUT") expect(JSON.parse(String(init.body))).toMatchObject({ state: "blocked", target_kind: null });
    return Response.json({ status: "ok", data: {
      contact: init?.method === "PUT" ? { ...sender, state: "blocked" } : sender,
      requires_triage: true, sender_authenticated: false, can_edit_contact: true, can_manage_contact_state: true,
    } });
  });
  try {
    render(<QueryClientProvider client={new QueryClient()}>
      <SimpleSupportTicket detail={{ ...detail, ticket: { ...detail.ticket, source: "email", requires_triage: true } }}
        isAdmin canWork canReadMail canManageMail onStatus={vi.fn()} onResolve={vi.fn()} onAdvanced={vi.fn()} onQueue={vi.fn()} conversation={null} />
    </QueryClientProvider>);
    const mail = screen.getByRole("region", { name: "Почтовое обращение" });
    fireEvent.click(await within(mail).findByRole("button", { name: "Сопоставить отправителя" }));
    const editor = within(mail).getByRole("form", { name: "Настройка почтового контакта" });
    fireEvent.change(within(editor).getByLabelText("Состояние"), { target: { value: "blocked" } });
    fireEvent.click(within(editor).getByRole("button", { name: "Сохранить контакт" }));
    expect(await within(mail).findByText("Контакт сохранён.")).toBeVisible();
    expect(within(mail).getByText("Заблокирован")).toBeVisible();
    expect(within(mail).getByRole("button", { name: "Изменить почтовый контакт" })).toBeVisible();
  } finally {
    vi.unstubAllGlobals();
  }
});
