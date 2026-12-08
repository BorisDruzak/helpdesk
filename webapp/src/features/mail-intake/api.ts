export type MailContactState = "pending" | "mapped" | "blocked";
export type MailContactTarget = "person" | "external" | "organization";

export type MailContactMapping = {
  state: MailContactState;
  target_kind: MailContactTarget | null;
  display_name: string | null;
  person_id: string | null;
  organization: string | null;
  department: string | null;
};

export type MailContact = MailContactMapping & {
  id: string;
  email: string;
  updated_at: string | null;
  updated_by: string | null;
};

export type MailIntakeStatus = {
  enabled: boolean;
  configured: boolean;
  inbox_address: string | null;
  last_poll_at: string | null;
  last_success_at: string | null;
  last_error: string | null;
};

export type MailContactList = { contacts: MailContact[]; total: number };
export type TicketMailContact = {
  contact: MailContact | null;
  requires_triage: boolean;
  sender_authenticated: boolean | null;
  can_edit_contact: boolean;
  can_manage_contact_state: boolean;
};
export type MailDirectoryPerson = {
  person_id: string;
  display_name: string;
  department?: string | null;
  organization?: string | null;
};
export type MailClassification = {
  offering_id: string | null;
  offerings: Array<{ offering_id: string; label: string; service_label: string }>;
};

export class MailIntakeApiError extends Error {
  constructor(public readonly status: number, public readonly code?: string) {
    super("Запрос к почтовой интеграции не выполнен.");
    this.name = "MailIntakeApiError";
  }
}

export function isMailAccessDenied(error: unknown) {
  return error instanceof MailIntakeApiError && (error.status === 401 || error.status === 403);
}

const adminPath = "/api/web/admin/mail-intake";
const contactsPath = adminPath + "/contacts";

function supportTicketPath(ticketId: string) {
  return "/api/web/support/tickets/" + encodeURIComponent(ticketId);
}

function adminContactPath(contactId: MailContact["id"]) {
  return contactsPath + "/" + encodeURIComponent(contactId);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { credentials: "same-origin", cache: "no-store", ...init });
  const result = await response.json().catch(() => null);
  if (!response.ok || result?.status !== "ok" || !result.data) {
    throw new MailIntakeApiError(response.status, typeof result?.error_code === "string" ? result.error_code : undefined);
  }
  return result.data as T;
}

function put<T>(path: string, data: object): Promise<T> {
  return request<T>(path, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
}

export function fetchMailIntakeStatus(signal: AbortSignal) {
  return request<MailIntakeStatus>(adminPath, { signal });
}

export function fetchMailContacts(query: string, limit: number, offset: number, signal: AbortSignal) {
  const search = new URLSearchParams({ q: query, limit: String(limit), offset: String(offset) });
  return request<MailContactList>(contactsPath + "?" + search, { signal });
}

export function saveAdminMailContact(contactId: MailContact["id"], mapping: MailContactMapping) {
  return put<{ contact: MailContact }>(adminContactPath(contactId), mapping);
}

export function fetchMailContactMembers(contactId: MailContact["id"], signal: AbortSignal) {
  return request<{ logins: string[] }>(adminContactPath(contactId) + "/members", { signal });
}

export function saveMailContactMembers(contactId: MailContact["id"], logins: string[]) {
  return put<{ logins: string[] }>(adminContactPath(contactId) + "/members", { logins });
}

export function fetchTicketMailContact(ticketId: string, signal: AbortSignal) {
  return request<TicketMailContact>(supportTicketPath(ticketId) + "/mail-contact", { signal });
}

export function saveTicketMailContact(ticketId: string, mapping: MailContactMapping) {
  return put<TicketMailContact>(supportTicketPath(ticketId) + "/mail-contact", mapping);
}

export function searchMailDirectory(query: string, signal: AbortSignal) {
  const search = new URLSearchParams({ q: query });
  return request<{ people: MailDirectoryPerson[] }>("/api/web/support/mail-contacts/people?" + search, { signal });
}

export function fetchMailClassification(ticketId: string, signal: AbortSignal) {
  return request<MailClassification>(supportTicketPath(ticketId) + "/mail-classification", { signal });
}

export function saveMailClassification(ticketId: string, offeringId: string) {
  return put<MailClassification>(supportTicketPath(ticketId) + "/mail-classification", { offering_id: offeringId });
}
