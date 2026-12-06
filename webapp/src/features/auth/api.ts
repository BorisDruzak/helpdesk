export type WebSession = {
  user_login: string;
  actor_role: string;
  auth_type: string;
  login_method?: "password" | "oidc" | "vk_teams";
  worktime_portal_url?: string | null;
  worktime_handoff_enabled?: boolean;
  vk_teams_enabled?: boolean;
  mail_recovery_enabled?: boolean;
  default_workspace: string | null;
  available_workspaces: string[];
  permissions?: string[];
  permissions_version?: string;
};

export type WebSessionRegisterResult = {
  user_login: string;
  actor_role: string;
  next_path: string;
};

type SuccessResponse<T> = {
  status: "success";
  data: T;
};

type ErrorResponse = {
  status: "error";
  error?: string;
  error_code?: string;
};

export class WebSessionApiError extends Error {
  status: number;
  errorCode?: string;

  constructor(message: string, status: number, errorCode?: string) {
    super(message);
    this.name = "WebSessionApiError";
    this.status = status;
    this.errorCode = errorCode;
  }
}

async function readJson<T>(response: Response): Promise<T | null> {
  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) {
    return null;
  }

  return (await response.json()) as T;
}

export type WebSessionCapabilities = {
  self_registration_enabled: boolean;
  sso_enabled: boolean;
  inventory_invitation_enabled?: boolean;
  vk_teams_enabled?: boolean;
  mail_recovery_enabled?: boolean;
  ticket_email_login_consent_required?: boolean;
};

export async function fetchSessionCapabilities(): Promise<WebSessionCapabilities> {
  const response = await fetch("/api/web/session/capabilities", {
    credentials: "same-origin", cache: "no-store"
  });
  const payload = await readJson<SuccessResponse<WebSessionCapabilities>>(response);
  if (!response.ok || payload?.status !== "success" || typeof payload.data?.self_registration_enabled !== "boolean") {
    throw new WebSessionApiError("Не удалось проверить доступность регистрации", response.status);
  }
  return { self_registration_enabled: payload.data.self_registration_enabled, sso_enabled: payload.data.sso_enabled === true,
    inventory_invitation_enabled: payload.data.inventory_invitation_enabled === true,
    vk_teams_enabled: payload.data.vk_teams_enabled === true,
    mail_recovery_enabled: payload.data.mail_recovery_enabled === true,
    ...(payload.data.ticket_email_login_consent_required === true ? { ticket_email_login_consent_required: true } : {}) };
}

export async function fetchCurrentSession(): Promise<WebSession | null> {
  const response = await fetch("/api/web/session/me", {
    credentials: "same-origin"
  });

  if (response.status === 401) {
    return null;
  }

  const payload = await readJson<SuccessResponse<WebSession> | ErrorResponse>(response);
  if (!response.ok || !payload || payload.status !== "success") {
    const errorPayload = payload && payload.status === "error" ? payload : null;
    throw new WebSessionApiError(
      errorPayload?.error ?? "Не удалось получить сессию",
      response.status,
      errorPayload?.error_code
    );
  }

  return payload.data;
}

export type WebSessionCredentials = {
  login: string;
  password: string;
  ticket_email_consent?: boolean;
};

export async function loginWebSession(credentials: WebSessionCredentials): Promise<WebSession> {
  const response = await fetch("/api/web/session/login", {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify(credentials)
  });
  const payload = await readJson<SuccessResponse<WebSession> | ErrorResponse>(response);

  if (!response.ok || !payload || payload.status !== "success") {
    const errorPayload = payload && payload.status === "error" ? payload : null;
    throw new WebSessionApiError(
      errorPayload?.error ?? "Не удалось выполнить вход",
      response.status,
      errorPayload?.error_code
    );
  }

  return payload.data;
}

export async function registerWebSessionAccount(input: {
  login: string;
  password: string;
  passwordRepeat: string;
  requestId: string;
  email: string;
  emailCode: string;
}): Promise<WebSessionRegisterResult> {
  const body = {
    login: input.login,
    password: input.password,
    password_repeat: input.passwordRepeat,
    request_id: input.requestId,
    email: input.email,
    email_code: input.emailCode,
  };

  const response = await fetch("/api/web/session/register", {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify(body)
  });
  const payload = await readJson<SuccessResponse<WebSessionRegisterResult> | ErrorResponse>(response);

  if (!response.ok || !payload || payload.status !== "success") {
    const errorPayload = payload && payload.status === "error" ? payload : null;
    throw new WebSessionApiError(
      errorPayload?.error ?? "Не удалось создать аккаунт",
      response.status,
      errorPayload?.error_code
    );
  }

  return payload.data;
}

export async function requestPasswordReset(login: string): Promise<{ accepted: boolean }> {
  const response = await fetch("/api/web/session/password-reset-requests", {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify({ login: login.trim() })
  });
  const payload = await readJson<SuccessResponse<{ accepted: boolean }> | ErrorResponse>(response);

  if (!response.ok || !payload || payload.status !== "success") {
    const errorPayload = payload && payload.status === "error" ? payload : null;
    throw new WebSessionApiError(
      errorPayload?.error ?? "Не удалось отправить заявку",
      response.status,
      errorPayload?.error_code
    );
  }

  return payload.data;
}

export async function logoutWebSession(): Promise<void> {
  const response = await fetch("/api/web/session/logout", {
    method: "POST",
    credentials: "same-origin"
  });

  if (response.status === 401) {
    return;
  }

  if (!response.ok) {
    const payload = await readJson<ErrorResponse>(response);
    throw new WebSessionApiError(
      payload?.error ?? "Не удалось завершить сеанс",
      response.status,
      payload?.error_code
    );
  }
}

export function navigateOidcLogout() {
  // A top-level POST follows the server's optional RP redirect without exposing
  // upstream tokens or fetching a provider document through the SPA.
  const form = document.createElement("form");
  form.method = "post";
  form.action = "/api/web/session/oidc/logout";
  form.hidden = true;
  document.body.append(form);
  form.submit();
  form.remove();
}
