import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useSession } from "../../features/auth/session-provider";
import { pendingCreateKey, clearCreateKey } from "../../features/requester/create-intent";
import { ScenarioEntrances } from "../../features/requester/scenario-entrances";
import { CatalogSearch } from "../../features/requester/catalog-search";
import { CatalogFunnel,useCatalogEvent } from "../../features/requester/catalog-funnel";

import { createRequesterTicket, previewRequesterTicket, RequesterApiError, searchRequesterOnBehalfPeople } from "../../features/requester/api";
import {
  requesterInvalidations,
  requesterTicketRouteParam,
  useRequesterBootstrapQuery,
  useRequesterFormPackQuery,
  useRequesterRegistryOptionsQuery,
  useRequesterServiceCatalogQuery,
} from "../../features/requester/queries";
import {
  buildDefaultFieldValues,
  collectVisiblePayload,
  fieldWithRequesterContextOptions,
  formatDynamicFieldReviewValue,
  isDynamicFieldVisible,
  mergeContextPrefillValues,
  missingRequiredFieldDetails,
  missingRequiredFields,
  validateDynamicFormValues,
  type DynamicFormValues,
} from "../../features/requester/dynamic-form";
import { requesterErrorMessage } from "../../features/requester/labels";
import {
  DetailsStepPanel,
  RequestSummaryAside,
  RequestWizardShell,
} from "./new-request-panels";
import {
  OWNER_CHANGE_INTENT,
  OWNER_CHANGE_PROBLEM,
  buildCategoryOptions,
  isResolvedPrimaryDeviceStatus,
  recommendOffering,
  requesterFormPrefillFromContext,
  resolveRecommendedCategoryKey,
} from "./new-request-workflow";
import type {
  CatalogGuideInput,
  RequestFormDefinition,
  RequestFormField,
  RequesterOnBehalfPerson,
  RequesterTicketCreatePayload,
  ServiceCatalogSafePreview,
} from "../../features/requester/types";
import { useQueryClient } from "@tanstack/react-query";

const REQUEST_DRAFT_STORAGE_KEY_PREFIX = "pc_client.requester.new_request.draft.v1";

type NewRequestLocationState = {
  installationComputer?: string | null;
  requestDeviceId?: string;
  catalogGuideLaunch?: { owner: string; offering: string; entry: string; input: CatalogGuideInput };
};

type NewRequestDraft = {
  fieldValues?: DynamicFormValues;
  formPackVersion?: string | null;
  intent?: string;
  onBehalfEnabled?: boolean;
  onBehalfQuery?: string;
  onBehalfReason?: string;
  selectedCategoryKey?: string;
  selectedOnBehalfPerson?: RequesterOnBehalfPerson | null;
  status: "draft";
  updated_at?: string;
};

function draftStorageKey(personId: string | null | undefined, intent: string): string {
  return `${REQUEST_DRAFT_STORAGE_KEY_PREFIX}:${personId || "anonymous"}:${intent || "default"}`;
}

function readNewRequestDraft(key: string): NewRequestDraft | null {
  try {
    const raw = window.sessionStorage.getItem(key);
    if (!raw) {
      return null;
    }
    const parsed = JSON.parse(raw) as Partial<NewRequestDraft>;
    return parsed.status === "draft" ? (parsed as NewRequestDraft) : null;
  } catch {
    return null;
  }
}

function writeNewRequestDraft(key: string, draft: NewRequestDraft): void {
  try {
    window.sessionStorage.setItem(key, JSON.stringify(draft));
  } catch {
    // Draft persistence is best-effort and must not block ticket creation.
  }
}

function removeNewRequestDraft(key: string | null): void {
  if (!key) {
    return;
  }
  try {
    window.sessionStorage.removeItem(key);
  } catch {
    // Ignore storage failures.
  }
}

function withRequestSeedPrefill(
  form: RequestFormDefinition | null,
  values: DynamicFormValues,
  requestSeed: string,
): DynamicFormValues {
  const seed = requestSeed.trim();
  if (!form || !seed) {
    return values;
  }
  const preferredKeys = ["summary", "description", "details", "owner_context", "problem", "subject", "title"];
  const field =
    preferredKeys
      .map((key) => form.fields.find((item) => item.key === key && isLongTextField(item)))
      .find(Boolean) ??
    form.fields.find((item) => item.required && isLongTextField(item)) ??
    form.fields.find(isLongTextField);
  if (!field || values[field.key]) {
    return values;
  }
  return { ...values, [field.key]: seed };
}

function isLongTextField(field: RequestFormField): boolean {
  return field.type === "text" || field.type === "textarea";
}

function fieldTextValue(fields: RequestFormField[], payload: Record<string, unknown>, keys: string[]): string {
  for (const key of keys) {
    const field = fields.find((item) => item.key === key);
    if (!field) {
      continue;
    }
    const text = formatDynamicFieldReviewValue(field, payload[key] as never).trim();
    if (isMeaningfulFieldText(text)) {
      return text;
    }
  }
  return "";
}

function isMeaningfulFieldText(value: string): boolean {
  return Boolean(value && value !== "Не указано" && value !== "Не выбрано" && value !== "Выбрано значение");
}

function requestTitleFromForm(
  fields: RequestFormField[],
  payload: Record<string, unknown>,
  selectedForm: RequestFormDefinition | null,
  selectedOffering: { title?: string | null } | null,
): string {
  const title =
    fieldTextValue(fields, payload, ["summary", "title", "subject", "description", "details", "owner_context", "problem"]) ||
    selectedOffering?.title ||
    selectedForm?.title ||
    "Новое обращение";
  return title.split(/\r?\n/)[0]?.slice(0, 140) || "Новое обращение";
}

function requestDescriptionFromForm(
  fields: RequestFormField[],
  payload: Record<string, unknown>,
  title: string,
): string {
  const preferred = fieldTextValue(fields, payload, ["description", "details", "owner_context", "problem", "summary", "title", "subject"]);
  if (preferred) {
    return preferred;
  }
  const rows = fields
    .map((field) => {
      const text = formatDynamicFieldReviewValue(field, payload[field.key] as never).trim();
      return isMeaningfulFieldText(text) ? `${field.label}: ${text}` : "";
    })
    .filter(Boolean);
  return rows.length ? rows.join("\n") : title;
}

type InlineValidationDetails = {
  fieldErrors: Record<string, string>;
  messages: string[];
};

function requesterErrorDetails(error: unknown): unknown {
  if (!error || typeof error !== "object") {
    return null;
  }
  return (error as { details?: unknown }).details ?? null;
}

function requesterFieldValidationDetails(error: unknown, fields: RequestFormField[]): InlineValidationDetails {
  const fieldLabels = new Map(fields.map((field) => [field.key, field.label || field.key]));
  const fieldErrors: Record<string, string> = {};
  const messages: string[] = [];
  collectValidationDetails(requesterErrorDetails(error), fieldLabels, fieldErrors, messages);
  return { fieldErrors, messages: uniqueMessages(messages) };
}

function collectValidationDetails(
  details: unknown,
  fieldLabels: Map<string, string>,
  fieldErrors: Record<string, string>,
  messages: string[],
): void {
  const direct = stringMessage(details);
  if (direct) {
    messages.push(direct);
    return;
  }
  if (Array.isArray(details)) {
    details.forEach((item) => collectValidationDetails(item, fieldLabels, fieldErrors, messages));
    return;
  }
  if (!details || typeof details !== "object") {
    return;
  }

  const payload = details as Record<string, unknown>;
  recordFieldErrorMap(payload.fields, fieldLabels, fieldErrors, messages);
  recordFieldErrorMap(payload.field_errors, fieldLabels, fieldErrors, messages);
  recordFieldErrorMap(payload.fieldErrors, fieldLabels, fieldErrors, messages);
  collectValidationDetails(payload.errors, fieldLabels, fieldErrors, messages);

  ["message", "detail", "reason", "preview"].forEach((key) => {
    const message = stringMessage(payload[key]);
    if (message) {
      messages.push(message);
    }
  });

  const fieldKey = normalizeValidationFieldKey(payload.field ?? payload.path ?? payload.name);
  const message = firstMessage(payload.message ?? payload.detail ?? payload.error ?? payload.reason);
  if (fieldKey && message) {
    recordSingleFieldError(fieldKey, message, fieldLabels, fieldErrors, messages);
  }

  Object.entries(payload).forEach(([rawKey, value]) => {
    const fieldKey = normalizeValidationFieldKey(rawKey);
    if (!fieldKey || !fieldLabels.has(fieldKey) || fieldErrors[fieldKey]) {
      return;
    }
    const fieldMessage = firstMessage(value);
    if (fieldMessage) {
      recordSingleFieldError(fieldKey, fieldMessage, fieldLabels, fieldErrors, messages);
    }
  });
}

function recordFieldErrorMap(
  value: unknown,
  fieldLabels: Map<string, string>,
  fieldErrors: Record<string, string>,
  messages: string[],
): void {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    return;
  }
  Object.entries(value as Record<string, unknown>).forEach(([rawKey, rawValue]) => {
    const fieldKey = normalizeValidationFieldKey(rawKey);
    const message = firstMessage(rawValue);
    if (fieldKey && message) {
      recordSingleFieldError(fieldKey, message, fieldLabels, fieldErrors, messages);
    }
  });
}

function recordSingleFieldError(
  fieldKey: string,
  message: string,
  fieldLabels: Map<string, string>,
  fieldErrors: Record<string, string>,
  messages: string[],
): void {
  const label = fieldLabels.get(fieldKey);
  if (label) {
    fieldErrors[fieldKey] = fieldErrors[fieldKey] ?? message;
    messages.push(`${label}: ${message}`);
    return;
  }
  messages.push(message);
}

function normalizeValidationFieldKey(value: unknown): string | null {
  const text = typeof value === "string" ? value.trim() : "";
  if (!text) {
    return null;
  }
  const last = text.replace(/^fields\./, "").split(".").filter(Boolean).pop() ?? text;
  return last.replace(/\[\d+\]$/u, "");
}

function firstMessage(value: unknown): string | null {
  const direct = stringMessage(value);
  if (direct) {
    return direct;
  }
  if (Array.isArray(value)) {
    for (const item of value) {
      const message = firstMessage(item);
      if (message) {
        return message;
      }
    }
  }
  if (value && typeof value === "object") {
    const payload = value as Record<string, unknown>;
    return firstMessage(payload.message ?? payload.detail ?? payload.error ?? payload.reason);
  }
  return null;
}

function stringMessage(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value.trim() : null;
}

function uniqueMessages(messages: string[]): string[] {
  return Array.from(new Set(messages.map((message) => message.trim()).filter(Boolean)));
}

export function RequesterNewRequestPage() {
  const location = useLocation();
  const parameters = new URLSearchParams(location.search);
  const intent = parameters.get("intent") || "";
  const installationComputer = intent === "endpoint_install" ? stringMessage(location.state?.installationComputer) : null;
  // Each URL selection owns its restoration lifecycle and persistence key.
  const selectionKey = JSON.stringify([intent, parameters.get("offering"), parameters.get("form"), installationComputer]);
  return <CatalogFunnel><RequesterNewRequestContent key={selectionKey} installationComputer={installationComputer} /></CatalogFunnel>;
}

function RequesterNewRequestContent({ installationComputer }: { installationComputer: string | null }) {
  const recordCatalogEvent=useCatalogEvent();
  const { session } = useSession();
  const [createConflict, setCreateConflict] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const routeState = location.state as NewRequestLocationState | null;
  const queryClient = useQueryClient();
  const requestIntent = useMemo(() => new URLSearchParams(location.search).get("intent") || "", [location.search]);
  const linkedOffering = useMemo(() => new URLSearchParams(location.search).get("offering") || "", [location.search]);
  const linkedForm = new URLSearchParams(location.search).get("form") || "";
  const bootstrapQuery = useRequesterBootstrapQuery();
  const formPackQuery = useRequesterFormPackQuery();
  const catalogQuery = useRequesterServiceCatalogQuery();
  const bootstrap = bootstrapQuery.data ?? null;
  const forms = formPackQuery.data?.forms ?? [];
  const services = catalogQuery.data?.services ?? [];
  const catalogGuide = catalogQuery.data?.catalog_guide ?? undefined;
  const profileComplete = bootstrap?.profile_completion ? bootstrap.profile_completion.complete !== false : Boolean(bootstrap?.profile);
  const profileAllowsCreate = bootstrap?.profile_completion?.blocks?.ticket_create !== undefined
    ? !bootstrap.profile_completion.blocks.ticket_create
    : profileComplete;
  const devices = bootstrap?.devices ?? [];
  const [deviceChoice, setSelectedDeviceId] = useState<string | null>(() => {
    const deviceId = routeState?.requestDeviceId;
    return typeof deviceId === "string" ? deviceId : installationComputer ? "" : null;
  });
  const defaultDeviceId = isResolvedPrimaryDeviceStatus(String(bootstrap?.primary_device_resolution?.status ?? ""))
    ? bootstrap?.primary_device?.device_id ?? "" : "";
  const selectedDeviceId = deviceChoice ?? defaultDeviceId;
  const primaryDevice = devices.find((device) => device.device_id === selectedDeviceId) ?? null;
  const hasAgentContext = Boolean(primaryDevice);
  const draftIntent = installationComputer ? `${requestIntent}:${JSON.stringify(installationComputer)}` : requestIntent;
  const requestDraftStorageKey = bootstrap ? draftStorageKey(bootstrap.profile?.person_id, linkedOffering ? `${draftIntent}:offering:${linkedOffering}` : linkedForm ? `${draftIntent}:form:${linkedForm}` : draftIntent) : null;
  const [requestSeed, setRequestSeed] = useState(() => {
    if (installationComputer) return `Прошу установить Endpoint Agent на компьютер ${installationComputer}.`;
    return requestIntent === OWNER_CHANGE_INTENT ? OWNER_CHANGE_PROBLEM : "";
  });
  const [fieldValues, setFieldValues] = useState<DynamicFormValues>({});
  const [fieldServerErrors, setFieldServerErrors] = useState<Record<string, string>>({});
  const [previousPrefill, setPreviousPrefill] = useState<DynamicFormValues>({});
  const [previewResult, setPreviewResult] = useState<ServiceCatalogSafePreview | null>(null);
  const [previewSubmitting, setPreviewSubmitting] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [onBehalfEnabled, setOnBehalfEnabled] = useState(false);
  const [onBehalfQuery, setOnBehalfQuery] = useState("");
  const [onBehalfPeople, setOnBehalfPeople] = useState<RequesterOnBehalfPerson[]>([]);
  const [selectedOnBehalfPerson, setSelectedOnBehalfPerson] = useState<RequesterOnBehalfPerson | null>(null);
  const [onBehalfReason, setOnBehalfReason] = useState("");
  const categorySelectRef = useRef<HTMLInputElement | null>(null);
  const fieldRefs = useRef<Record<string, HTMLElement | null>>({});
  const [validationAttempted, setValidationAttempted] = useState(false);
  const [categoryError, setCategoryError] = useState<string | null>(null);
  const [selectedCategoryKey, setSelectedCategoryKey] = useState("");
  const selectedSearchEntry = linkedOffering ? new URLSearchParams(location.search).get("entry") || undefined : undefined;
  const owner = session?.user_login || "";
  const guideLaunch = routeState?.catalogGuideLaunch;
  const catalogGuidePrefill = useMemo(() => {
    if (!catalogGuide || !guideLaunch || guideLaunch.owner !== owner ||
        guideLaunch.offering !== linkedOffering || guideLaunch.entry !== selectedSearchEntry ||
        catalogGuide.offering_full_code !== linkedOffering || catalogGuide.entry_point_key !== selectedSearchEntry) return undefined;
    return { ...guideLaunch.input, descriptionFieldKey: catalogGuide.description_field_key, launchKey: location.key };
  }, [catalogGuide, guideLaunch, owner, linkedOffering, selectedSearchEntry, location.key]);
  const [catalogBrowsing, setCatalogBrowsing] = useState(false);
  const restoredDraftRef = useRef(false);

  const categoryOptions = useMemo(
    () => buildCategoryOptions(services, forms, profileAllowsCreate, hasAgentContext),
    [forms, hasAgentContext, profileAllowsCreate, services],
  );
  const recommendation = useMemo(
    () => recommendOffering(services, requestSeed, forms, requestIntent),
    [forms, requestIntent, requestSeed, services],
  );
  const recommendedOffering = recommendation?.offering ?? null;
  const recommendedCategoryKey = useMemo(
    () => resolveRecommendedCategoryKey(categoryOptions, recommendedOffering, requestIntent),
    [categoryOptions, recommendedOffering, requestIntent],
  );
  const shouldAutoSelectRecommendedCategory = Boolean(recommendedCategoryKey && recommendation?.confident);
  const autoSelectCategoryKey =
    categoryOptions.find(option => linkedOffering && option.offering?.full_code === linkedOffering)?.key ??
    categoryOptions.find(option => !linkedOffering && linkedForm && !option.offering && option.form.key === linkedForm)?.key ??
    (requestIntent === OWNER_CHANGE_INTENT ? recommendedCategoryKey : shouldAutoSelectRecommendedCategory ? recommendedCategoryKey : null);
  const selectedCategory = useMemo(
    () => categoryOptions.find((option) => option.key === selectedCategoryKey) ?? null,
    [categoryOptions, selectedCategoryKey],
  );
  const selectedOffering = selectedCategory?.offering ?? null;
  const selectedService = selectedCategory?.service ?? null;
  const selectedForm = selectedCategory?.form ?? null;
  const selectedFormAvailability = selectedCategory?.availability ?? null;
  const requiresOnBehalfForAvailability = selectedFormAvailability?.requiresOnBehalfForAvailability === true;
  const needsRegistryOptions = useMemo(
    () => (selectedForm?.fields ?? []).some((field) => field.type === "department_picker" || field.type === "location_picker"),
    [selectedForm],
  );
  const registryOptionsQuery = useRequesterRegistryOptionsQuery({ enabled: needsRegistryOptions });
  const requestFormPrefill = useMemo(() => {
    const contextPrefill = requesterFormPrefillFromContext(
      bootstrap?.requester_context,
      bootstrap?.profile,
      primaryDevice,
      selectedService,
      selectedOffering,
    );
    return withRequestSeedPrefill(selectedForm, contextPrefill, requestSeed);
  }, [bootstrap?.profile, bootstrap?.requester_context, primaryDevice, requestSeed, selectedForm, selectedOffering, selectedService]);
  const onBehalfPolicy = selectedForm?.on_behalf_policy ?? null;
  const onBehalfActive = Boolean(onBehalfPolicy?.allowed && (onBehalfEnabled || requiresOnBehalfForAvailability));
  const activeDynamicForm = useMemo(() => {
    if (!selectedForm || (requiresOnBehalfForAvailability && !selectedOnBehalfPerson)) return null;
    return { ...selectedForm, fields: selectedForm.fields.map((field) =>
      field.type === "device_picker" && selectedFormAvailability?.availableWithoutDevice ? { ...field, required: false } : field) };
  }, [selectedForm, requiresOnBehalfForAvailability, selectedOnBehalfPerson, selectedFormAvailability?.availableWithoutDevice]);
  const contextualFields = useMemo(
    () =>
      (activeDynamicForm?.fields ?? [])
        .filter((field) => field.type !== "device_picker" && isDynamicFieldVisible(field, fieldValues))
        .map((field) =>
          fieldWithRequesterContextOptions(field, {
            departments: registryOptionsQuery.data?.departments ?? [],
            locations: registryOptionsQuery.data?.locations ?? [],
            devices,
            services,
          }),
        ),
    [activeDynamicForm, devices, fieldValues, registryOptionsQuery.data?.departments, registryOptionsQuery.data?.locations, services],
  );
  const visiblePayload = useMemo(() => collectVisiblePayload(activeDynamicForm, fieldValues), [activeDynamicForm, fieldValues]);
  const requestTitle = useMemo(
    () => requestTitleFromForm(contextualFields, visiblePayload, selectedForm, selectedOffering),
    [contextualFields, selectedForm, selectedOffering, visiblePayload],
  );
  const requestDescription = useMemo(
    () => requestDescriptionFromForm(contextualFields, visiblePayload, requestTitle),
    [contextualFields, requestTitle, visiblePayload],
  );
  const missingFieldDetails = useMemo(() => missingRequiredFieldDetails(activeDynamicForm, fieldValues), [activeDynamicForm, fieldValues]);
  const missingFields = useMemo(() => missingRequiredFields(activeDynamicForm, fieldValues), [activeDynamicForm, fieldValues]);
  const valueValidation = useMemo(() => validateDynamicFormValues(activeDynamicForm, fieldValues), [activeDynamicForm, fieldValues]);
  const onBehalfMissingRequired =
    Boolean(onBehalfActive && onBehalfPolicy?.affected_person_required && !selectedOnBehalfPerson) ||
    Boolean(onBehalfActive && onBehalfPolicy?.reason_required && !onBehalfReason.trim());
  const canPreview = Boolean(
    selectedForm &&
      (selectedFormAvailability?.availableForSelf || onBehalfActive) &&
      !missingFields.length &&
      !valueValidation.issues.length &&
      !onBehalfMissingRequired,
  );
  const onBehalfAffectedPersonError =
    validationAttempted && onBehalfActive && onBehalfPolicy?.affected_person_required && !selectedOnBehalfPerson
      ? "Выберите сотрудника, за которого создается обращение."
      : null;
  const onBehalfReasonError =
    validationAttempted && onBehalfActive && onBehalfPolicy?.reason_required && !onBehalfReason.trim()
      ? "Укажите причину обращения за другого сотрудника."
      : null;

  useEffect(() => {
    setSelectedCategoryKey((current) => {
      if (current && categoryOptions.some((option) => option.key === current)) {
        return current;
      }
      return autoSelectCategoryKey ?? "";
    });
  }, [autoSelectCategoryKey, categoryOptions]);

  useEffect(() => {
    setFieldValues((current) => {
      const next = mergeContextPrefillValues(selectedForm, current, previousPrefill, requestFormPrefill);
      setPreviousPrefill(buildDefaultFieldValues(selectedForm, requestFormPrefill));
      return next;
    });
  }, [requestFormPrefill, selectedForm]);

  useEffect(() => {
    setPreviewResult(null);
  }, [
    fieldValues,
    selectedCategoryKey,
    selectedForm?.key,
    selectedOffering?.full_code,
    selectedService?.service_code,
    onBehalfReason,
    selectedOnBehalfPerson?.person_id,
  ]);

  useEffect(() => {
    if (!requestDraftStorageKey || restoredDraftRef.current || !formPackQuery.data || catalogQuery.isLoading || !categoryOptions.length) {
      return;
    }
    restoredDraftRef.current = true;
    const draft = readNewRequestDraft(requestDraftStorageKey);
    if (!draft || draft.intent !== requestIntent) {
      return;
    }
    if (draft.formPackVersion && draft.formPackVersion !== formPackQuery.data.version) {
      removeNewRequestDraft(requestDraftStorageKey);
      return;
    }
    if (draft.selectedCategoryKey && !categoryOptions.some((option) => option.key === draft.selectedCategoryKey)) {
      removeNewRequestDraft(requestDraftStorageKey);
      return;
    }
    // A stale draft must never redirect an explicit public catalog link.
    if ((linkedOffering || linkedForm) && draft.selectedCategoryKey !== autoSelectCategoryKey) return;
    setSelectedCategoryKey(draft.selectedCategoryKey ?? "");
    setFieldValues(draft.fieldValues ?? {});
    setOnBehalfEnabled(Boolean(draft.onBehalfEnabled));
    setOnBehalfQuery(draft.onBehalfQuery ?? "");
    setSelectedOnBehalfPerson(draft.selectedOnBehalfPerson ?? null);
    setOnBehalfReason(draft.onBehalfReason ?? "");
    setPreviewResult(null);
    setFieldServerErrors({});
    setCategoryError(null);
    setError(null);
  }, [categoryOptions, formPackQuery.data, catalogQuery.isLoading, requestDraftStorageKey, requestIntent, linkedOffering, linkedForm, autoSelectCategoryKey]);

  useEffect(() => {
    if (!requestDraftStorageKey || !formPackQuery.data || !restoredDraftRef.current) {
      return;
    }
    const hasDraftData =
      Boolean(selectedCategoryKey) ||
      Object.keys(fieldValues).length > 0 ||
      onBehalfEnabled ||
      Boolean(onBehalfQuery.trim()) ||
      Boolean(onBehalfReason.trim()) ||
      Boolean(selectedOnBehalfPerson);
    if (!hasDraftData) {
      removeNewRequestDraft(requestDraftStorageKey);
      return;
    }
    writeNewRequestDraft(requestDraftStorageKey, {
      fieldValues,
      formPackVersion: formPackQuery.data.version,
      intent: requestIntent,
      onBehalfEnabled,
      onBehalfQuery,
      onBehalfReason,
      selectedCategoryKey,
      selectedOnBehalfPerson,
      status: "draft",
      updated_at: new Date().toISOString(),
    });
  }, [
    fieldValues,
    formPackQuery.data,
    onBehalfEnabled,
    onBehalfQuery,
    onBehalfReason,
    requestDraftStorageKey,
    requestIntent,
    selectedCategoryKey,
    selectedOnBehalfPerson,
  ]);

  async function runOnBehalfSearch() {
    if (!selectedForm || !onBehalfQuery.trim()) {
      return;
    }
    setError(null);
    try {
      const result = await searchRequesterOnBehalfPeople({
        form_key: selectedForm.key,
        q: onBehalfQuery.trim(),
        request_template_key: selectedOffering?.request_template_key ?? selectedForm.key,
        form_pack_key: formPackQuery.data?.pack_key,
        form_pack_version: formPackQuery.data?.version,
      });
      setOnBehalfPeople(result.people ?? []);
    } catch (exc) {
      setError(requesterErrorMessage(exc, "Не удалось найти сотрудника", { domain: "profile" }));
    }
  }

  function clearFieldServerError(fieldKey: string) {
    setFieldServerErrors((current) => {
      if (!current[fieldKey]) {
        return current;
      }
      const next = { ...current };
      delete next[fieldKey];
      return next;
    });
  }

  function localValidationMessage(): string | null {
    if (!selectedForm) {
      return "Выберите категорию обращения.";
    }
    if (!missingFieldDetails.length && !valueValidation.issues.length && !onBehalfMissingRequired) {
      return null;
    }
    if (valueValidation.issues[0]?.message) {
      return valueValidation.issues[0].message;
    }
    const missingLabels = [...missingFields];
    if (onBehalfActive && onBehalfPolicy?.affected_person_required && !selectedOnBehalfPerson) {
      missingLabels.push("сотрудника");
    }
    if (onBehalfActive && onBehalfPolicy?.reason_required && !onBehalfReason.trim()) {
      missingLabels.push("причину обращения за другого сотрудника");
    }
    return `Заполните: ${missingLabels.filter(Boolean).join(", ")}.`;
  }

  function focusFirstInvalidField() {
    window.requestAnimationFrame(() => {
      if (!selectedForm) {
        categorySelectRef.current?.focus();
        return;
      }
      const firstMissingKey = missingFieldDetails[0]?.key ?? valueValidation.issues[0]?.path.replace(/^fields\./, "");
      if (firstMissingKey) {
        fieldRefs.current[firstMissingKey]?.focus();
      }
    });
  }

  function applyRequesterInlineError(exc: unknown, fallback: string, operation: "preview" | "create") {
    const details = requesterFieldValidationDetails(exc, contextualFields);
    setFieldServerErrors(details.fieldErrors);
    const message = details.messages.length
      ? details.messages.join(" ")
      : requesterErrorMessage(exc, fallback, { operation });
    setError(message);
    const firstFieldKey = Object.keys(details.fieldErrors)[0];
    if (firstFieldKey) {
      window.requestAnimationFrame(() => fieldRefs.current[firstFieldKey]?.focus());
    }
  }

  async function previewTicketBeforeCreate(): Promise<ServiceCatalogSafePreview | null> {
    if (!canPreview) {
      return null;
    }
    setPreviewSubmitting(true);
    setError(null);
    try {
      const result = await previewRequesterTicket(buildCreatePayload());
      setPreviewResult(result);
      return result;
    } catch (exc) {
      setPreviewResult(null);
      applyRequesterInlineError(exc, "Не удалось проверить обращение", "preview");
      return null;
    } finally {
      setPreviewSubmitting(false);
    }
  }

  function selectCategoryKey(key: string) {
    // Reselecting the current form must retain even a pre-release base-URL draft.
    if (key === selectedCategoryKey && !selectedSearchEntry) return;
    const option = categoryOptions.find(item => item.key === key);
    if (option) {
      if(selectedCategoryKey&&key!==selectedCategoryKey)recordCatalogEvent('service_changed');
      const parameters = new URLSearchParams(location.search);
      parameters.delete("entry");
      parameters.delete("offering");
      parameters.delete("form");
      if (option?.offering) parameters.set("offering", option.offering.full_code);
      else if (option) parameters.set("form", option.form.key);
      navigate({ pathname: location.pathname, search: parameters.toString() }, { state: { requestDeviceId: selectedDeviceId, installationComputer } });
      return;
    }
  }

  function openCatalogEntrance(offeringCode: string, entry?: string, guideInput?: CatalogGuideInput) {
    const option = categoryOptions.find(item => item.offering?.full_code === offeringCode);
    if (!option) return;
    if (!option.offering?.guided_scenario_enabled) {
      selectCategoryKey(option.key);
      return;
    }
    if(selectedCategoryKey&&selectedOffering?.full_code!==offeringCode)recordCatalogEvent('service_changed');
    const parameters = new URLSearchParams(location.search);
    parameters.delete("form");
    parameters.set("offering", offeringCode);
    if (entry) parameters.set("entry", entry);
    else parameters.delete("entry");
    const state: NewRequestLocationState = { requestDeviceId: selectedDeviceId, installationComputer };
    if (guideInput && entry && owner) {
      state.catalogGuideLaunch = { owner, offering: offeringCode, entry, input: guideInput };
    }
    navigate({ pathname: location.pathname, search: parameters.toString() }, { state });
  }

  async function createTicket() {
    if (submitting || previewSubmitting) {
      return;
    }
    setValidationAttempted(true);
    setFieldServerErrors({});
    setCategoryError(null);
    setPreviewResult(null);
    const localError = localValidationMessage();
    if (localError) {
      if (!selectedForm) {
        setCategoryError(localError);
      }
      setError(localError);
      focusFirstInvalidField();
      return;
    }
    const preview = await previewTicketBeforeCreate();
    if (!preview) {
      return;
    }
    const previewBlockers = preview.blockers ?? [];
    if (!preview.ok || previewBlockers.length) {
      setError(previewBlockers.length ? null : "Нельзя создать обращение: проверка формы нашла блокирующее условие.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const actor = session?.user_login || "";
      const result = await createRequesterTicket(buildCreatePayload(), pendingCreateKey(actor, requestIntent));
      recordCatalogEvent('submitted');
      clearCreateKey(actor, requestIntent);
      setCreateConflict(false);
      removeNewRequestDraft(requestDraftStorageKey);
      const ticketRouteParam = requesterTicketRouteParam({
        ticket_id: result.ticket?.ticket_id ?? result.ticket_id,
        ticket_code: result.ticket?.ticket_code ?? result.ticket_code,
      });
      await requesterInvalidations.afterTicketMutation(queryClient, ticketRouteParam);
      if (!ticketRouteParam) {
        navigate("/app/requester/tickets");
        return;
      }
      navigate(`/app/requester/tickets/${encodeURIComponent(ticketRouteParam)}`);
    } catch (exc) {
      setCreateConflict(exc instanceof RequesterApiError && exc.code === "CREATE_REQUEST_CONFLICT");
      applyRequesterInlineError(exc, "Не удалось создать обращение", "create");
    } finally {
      setSubmitting(false);
    }
  }

  function buildCreatePayload(): RequesterTicketCreatePayload {
    const ticketContext =
      onBehalfActive && selectedOnBehalfPerson
        ? {
            affected_person_id: selectedOnBehalfPerson.person_id,
            on_behalf_reason: onBehalfReason.trim() || undefined,
            affected_person_lookup: onBehalfQuery.trim() || undefined,
          }
        : undefined;
    return {
      ...(primaryDevice?.device_id ? { device_id: primaryDevice.device_id } : { device_scope: "none" as const }),
      title: requestTitle,
      description: requestDescription,
      form_key: selectedForm?.key,
      form_pack_key: formPackQuery.data?.pack_key,
      form_pack_version: formPackQuery.data?.version,
      form_payload: visiblePayload,
      ticket_type: selectedForm?.request_kind ?? undefined,
      service_code: selectedService?.service_code,
      offering_code: selectedOffering?.offering_code,
      offering_full_code: selectedOffering?.full_code,
      request_template_key: selectedOffering?.request_template_key ?? selectedForm?.key,
      ticket_context: ticketContext,
    };
  }

  const failedLoad = [bootstrapQuery, formPackQuery, catalogQuery].find((query) => !query.data && query.errorUpdateCount > 0);
  if (failedLoad) {
    return <section className="mx-auto max-w-4xl px-4 py-8" role="alert">
      <h1 className="text-2xl font-semibold text-slate-950">Не удалось загрузить форму</h1>
      <p className="mt-2 text-sm text-slate-600">{requesterErrorMessage(failedLoad.error, "Не удалось получить данные для обращения. Повторите загрузку.")}</p>
      <button type="button" className="mt-4 rounded-panel bg-brand-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60"
        disabled={failedLoad.isFetching} onClick={() => { void failedLoad.refetch(); }}>Повторить загрузку</button>
    </section>;
  }
  if (bootstrapQuery.isLoading || formPackQuery.isLoading || catalogQuery.isLoading) {
    return <div className="mx-auto max-w-4xl px-4 py-8 text-sm text-slate-600">Загружаем форму...</div>;
  }

  if (!categoryOptions.length) {
    if (!profileAllowsCreate) {
      return (
        <div className="mx-auto max-w-4xl px-4 py-8">
          <h1 className="text-2xl font-semibold text-slate-950">Сначала заполните профиль</h1>
          <p className="mt-2 text-sm text-slate-600">После этого можно будет создать обычное обращение.</p>
          <a className="mt-4 inline-flex rounded-panel bg-brand-700 px-4 py-2 text-sm font-semibold text-white" href={bootstrap?.profile_completion?.setup_path || "/app/requester/profile/setup"}>
            Заполнить профиль
          </a>
        </div>
      );
    }
    return (
      <div className="mx-auto max-w-4xl px-4 py-8">
        <h1 className="text-2xl font-semibold text-slate-950">Нет доступной формы</h1>
        <p className="mt-2 text-sm text-slate-600">Для вашего профиля пока нет подходящего типа обращения.</p>
      </div>
    );
  }

  return (
    <div className="mx-auto grid max-w-5xl gap-5 px-4 py-6 lg:grid-cols-[minmax(0,1fr)_280px]">
      <RequestWizardShell
        draftStatusLabel="Черновик"
        error={error}
      >
        {!profileAllowsCreate ? <p className="rounded-panel border border-amber-200 bg-amber-50 p-3 text-sm text-slate-800">
          Для обычных обращений заполните профиль. Формы помощи доступны ниже. <Link className="underline" to={bootstrap?.profile_completion?.setup_path || "/app/requester/profile/setup"}>Заполнить профиль</Link>
        </p> : null}
        {createConflict ? (
          <div className="rounded-panel border border-amber-300 bg-amber-50 p-4 text-sm text-slate-900">
            <p>Предыдущий запрос мог создать обращение. Проверьте список перед созданием отдельного обращения.</p>
            <Link className="mr-4 underline" to="/app/requester/tickets">Проверить обращения</Link>
            <button type="button" className="mt-3 underline" onClick={() => {
              try {
                clearCreateKey(session?.user_login || "", requestIntent);
                setCreateConflict(false);
                setError(null);
              } catch {
                setError("Не удалось начать отдельное обращение. Проверьте доступ к хранилищу браузера.");
              }
            }}>Начать отдельное обращение</button>
          </div>
        ) : null}
        <CatalogSearch key={JSON.stringify([selectedSearchEntry ?? null])} categories={categoryOptions.map(option=>({key:option.key,title:option.label,supplemental:!option.offering,
          offeringFullCode:option.offering?.full_code,items:option.offering?.guided_scenario_enabled ? option.offering.catalog_items ?? [] : []}))}
          selectedKey={selectedCategoryKey} selectedTitle={selectedCategory?.label} onCategorySelect={selectCategoryKey} onBrowsingChange={setCatalogBrowsing}
          error={categoryError} inputRef={element=>{categorySelectRef.current=element;}}
          availableOfferings={categoryOptions.flatMap(option => option.offering ? [option.offering.full_code] : [])}
          guide={catalogGuide}
          guideIntakeOpen={Boolean(catalogGuide && selectedOffering?.full_code === catalogGuide.offering_full_code && selectedSearchEntry === catalogGuide.entry_point_key)}
          onGuideFallback={catalogGuide && categoryOptions.some(option => option.offering?.full_code === catalogGuide.offering_full_code && option.offering.guided_scenario_enabled)
            ? input => openCatalogEntrance(catalogGuide.offering_full_code, catalogGuide.entry_point_key, input) : undefined}
          fallbackOffering={categoryOptions.find(option => option.offering?.full_code === catalogQuery.data?.fallback?.full_code)?.offering?.full_code}
          fallbackEntryPointKey={catalogQuery.data?.fallback?.entry_point_key ?? undefined}
          onSelect={openCatalogEntrance} />
        <div hidden={catalogBrowsing}>
        {selectedCategory && !selectedOffering?.guided_scenario_enabled ? <button type="button" className="mb-3 text-left underline" onClick={()=>categorySelectRef.current?.focus()}>Другой пункт каталога</button> : null}
        {selectedOffering?.guided_scenario_enabled ? <>
          <ScenarioEntrances key={`${selectedOffering.full_code}:${selectedSearchEntry ?? "default"}`} initialEntryPointKey={selectedSearchEntry}
            initialPrefill={catalogGuidePrefill}
            onSelectEntry={entry=>openCatalogEntrance(selectedOffering.full_code, entry)}
            onBrowse={()=>{
              if (selectedSearchEntry) openCatalogEntrance(selectedOffering.full_code);
              else categorySelectRef.current?.focus();
            }} offering={selectedOffering} owner={owner} deviceId={primaryDevice?.device_id || ""} />
        </> : <DetailsStepPanel
          clearFieldServerError={clearFieldServerError}
          contextualFields={contextualFields}
          createTicket={createTicket}
          fieldRefs={fieldRefs}
          fieldServerErrors={fieldServerErrors}
          fieldValues={fieldValues}
          missingFieldDetails={missingFieldDetails}
          missingFields={missingFields}
          onBehalfActive={onBehalfActive}
          onBehalfAffectedPersonError={onBehalfAffectedPersonError}
          onBehalfMissingRequired={onBehalfMissingRequired}
          onBehalfPeople={onBehalfPeople}
          onBehalfPolicy={onBehalfPolicy}
          onBehalfQuery={onBehalfQuery}
          onBehalfReason={onBehalfReason}
          onBehalfReasonError={onBehalfReasonError}
          previewResult={previewResult}
          previewSubmitting={previewSubmitting}
          requiresOnBehalfForAvailability={requiresOnBehalfForAvailability}
          runOnBehalfSearch={runOnBehalfSearch}
          selectedForm={selectedForm}
          selectedOnBehalfPerson={selectedOnBehalfPerson}
          setError={setError}
          setFieldValues={setFieldValues}
          setOnBehalfEnabled={setOnBehalfEnabled}
          setOnBehalfQuery={setOnBehalfQuery}
          setOnBehalfReason={setOnBehalfReason}
          setSelectedOnBehalfPerson={setSelectedOnBehalfPerson}
          submitting={submitting}
          validationAttempted={validationAttempted}
          valueValidation={valueValidation}
        />}
        </div>
      </RequestWizardShell>
      <RequestSummaryAside
        bootstrap={bootstrap}
        primaryDevice={primaryDevice}
        devices={devices}
        selectedDeviceId={selectedDeviceId}
        onDeviceChange={setSelectedDeviceId}
        selectedCategory={selectedCategory}
        selectedService={selectedService}
      />
    </div>
  );
}
