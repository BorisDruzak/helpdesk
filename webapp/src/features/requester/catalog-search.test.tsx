import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { CatalogSearch } from "./catalog-search";
import { CatalogFunnel } from "./catalog-funnel";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const result = { title: "Принтер не печатает", description: "Проверим подключение и печать",
  category: "Оборудование", offering_full_code: "workplace.print", entry_point_key: "no_print",
  service_code: "workplace", help_mode: "guided", match_reason: "Возможно, в запросе опечатка" };

const guide = {
  offering_full_code: "general.unknown", entry_point_key: "not_found", description_field_key: "details",
  questions: [
    { key: "catalog_area", label: "Где возникла проблема?", options: [{value: "printer", label: "Принтер"}, {value: "unknown", label: "Не могу определить"}] },
    { key: "catalog_symptom", label: "Что происходит?", options: [{value: "not_working", label: "Не работает"}] },
  ],
} as const;

function mount(onSelect = vi.fn(), fallbackOffering: string | undefined = "general.unknown") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><CatalogSearch onSelect={onSelect}
    availableOfferings={["workplace.print"]} fallbackOffering={fallbackOffering} fallbackEntryPointKey="not_found"
    categories={[{key:"print",title:"Печать",offeringFullCode:"workplace.print",items:[{key:"no_print",title:"Принтер не печатает",entry_point_key:"no_print"}]}]}
    onCategorySelect={()=>{}} /></QueryClientProvider>);
  return onSelect;
}

it("suggests a published problem across the catalog and opens only the selected entrance", async () => {
  const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: "ok", search: {
    results: [result, { ...result, title: "Unavailable", offering_full_code: "restricted.secret" }],
    suggestions: [result.title], corrected_query: null,
  } }), { headers: { "Content-Type": "application/json" } }));
  vi.stubGlobal("fetch", fetchMock);
  const onSelect = mount();
  expect(fetchMock).not.toHaveBeenCalled();
  fireEvent.change(screen.getByRole("searchbox", { name: "Найти проблему во всём каталоге" }), { target: { value: "принтр не печатает" } });
  await screen.findByRole("button", { name: /Принтер не печатает/ });
  expect(screen.getByText(/Оборудование · Пошаговая помощь/)).toBeInTheDocument();
  expect(screen.queryByText("Unavailable")).not.toBeInTheDocument();
  expect(onSelect).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: /Принтер не печатает/ }));
  expect(onSelect).toHaveBeenCalledWith("workplace.print", "no_print");
});

it("opens categories from the only search field and starts only an explicit problem", () => {
  vi.stubGlobal("fetch",vi.fn());
  const select=mount();
  const input=screen.getByRole("searchbox");
  fireEvent.focus(input);
  fireEvent.click(screen.getByRole("button",{name:"Печать"}));
  expect(select).not.toHaveBeenCalled();
  expect(screen.getAllByRole("searchbox")).toHaveLength(1);
  fireEvent.click(screen.getByRole("button",{name:"Принтер не печатает"}));
  expect(select).toHaveBeenCalledWith("workplace.print","no_print");
});

it("identifies different services for equally worded symptom results", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: "ok", search: {
    results: [{ ...result, title: "Не запускается", offering_title: "Принтеры и МФУ" },
      { ...result, title: "Не запускается", offering_title: "Офисные программы", offering_full_code: "workplace.print", entry_point_key: "office" }],
    suggestions: [], corrected_query: null,
  } }), { headers: { "Content-Type": "application/json" } })));
  mount();
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "не запускается" } });
  await screen.findByText(/Принтеры и МФУ · Оборудование/);
  expect(screen.getByText(/Офисные программы · Оборудование/)).toBeVisible();
});

it("shows an empty state and offers the explicit other-problem fallback", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: "ok", search: {
    results: [], suggestions: [], corrected_query: null,
  } }), { headers: { "Content-Type": "application/json" } })));
  const onSelect = mount();
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "неизвестная проблема" } });
  await screen.findByText(/Услуга или проблема не найдена/);
  fireEvent.click(screen.getByRole("button", { name: "Не знаю / моей услуги нет в списке" }));
  expect(onSelect).toHaveBeenCalledWith("general.unknown", "not_found");
});

it("keeps direct search and optional filters on the same results and opens the exact entrance", async () => {
  const fetchMock = vi.fn(async (_url: string) => new Response(JSON.stringify({ status: "ok", search: {
    results: [result], suggestions: [], corrected_query: null,
  } }), { headers: { "Content-Type": "application/json" } }));
  vi.stubGlobal("fetch", fetchMock);
  const onSelect = vi.fn();
  render(<QueryClientProvider client={new QueryClient()}><CatalogSearch onSelect={onSelect}
    availableOfferings={["workplace.print", "general.unknown"]} guide={guide} /></QueryClientProvider>);
  const input = screen.getByRole("searchbox");
  const area = screen.getByRole("combobox", { name: "Где возникла проблема?" });
  const symptom = screen.getByRole("combobox", { name: "Что происходит?" });
  expect(area).toHaveValue("");
  expect(symptom).toHaveValue("");
  expect(fetchMock).not.toHaveBeenCalled();
  fireEvent.change(area, { target: { value: "printer" } });
  await screen.findByRole("button", { name: /Принтер не печатает/ });
  expect(fetchMock.mock.calls.map(([url]) => url)).toContain("/api/service-catalog/current?area=printer");
  fireEvent.change(input, { target: { value: "бумага" } });
  fireEvent.change(symptom, { target: { value: "not_working" } });
  await waitFor(() => expect(fetchMock.mock.calls.map(([url]) => url)).toContain("/api/service-catalog/current?q=%D0%B1%D1%83%D0%BC%D0%B0%D0%B3%D0%B0&area=printer&symptom=not_working"));
  fireEvent.change(area, { target: { value: "" } });
  await waitFor(() => expect(fetchMock.mock.calls.map(([url]) => url)).toContain("/api/service-catalog/current?q=%D0%B1%D1%83%D0%BC%D0%B0%D0%B3%D0%B0&symptom=not_working"));
  expect(onSelect).not.toHaveBeenCalled();
  fireEvent.click(await screen.findByRole("button", { name: /Принтер не печатает/ }));
  expect(onSelect).toHaveBeenCalledWith("workplace.print", "no_print");
});

it("offers the dedicated fallback without a query and carries unknown answers without filtering on them", () => {
  const fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
  const onSelect = vi.fn();
  const onGuideFallback = vi.fn();
  render(<QueryClientProvider client={new QueryClient()}><CatalogSearch onSelect={onSelect}
    onGuideFallback={onGuideFallback} availableOfferings={["general.unknown"]} guide={guide} /></QueryClientProvider>);
  const fallback = screen.getByRole("button", { name: "Не знаю, в чём проблема" });
  fireEvent.change(screen.getByRole("combobox", { name: "Где возникла проблема?" }), { target: { value: "unknown" } });
  expect(fetchMock).not.toHaveBeenCalled();
  expect(onGuideFallback).not.toHaveBeenCalled();
  fireEvent.click(fallback);
  expect(onGuideFallback).toHaveBeenCalledWith({ answers: { catalog_area: "unknown" }, description: "" });
  expect(onSelect).not.toHaveBeenCalled();
});

it("does not suggest an unavailable fallback for a restricted catalog", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: "ok", search: {
    results: [], suggestions: [], corrected_query: null,
  } }), { headers: { "Content-Type": "application/json" } })));
  mount(vi.fn(), "");
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "ЕИС" } });
  await screen.findByText(/Услуга или проблема не найдена/);
  expect(screen.queryByText(/Выберите «Не знаю»/)).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Не знаю / моей услуги нет в списке" })).not.toBeInTheDocument();
});

it("opens the problems of a matching service without starting a remembered scenario", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: "ok", search: {
    results: [{ ...result, title: "Печать", result_kind: "service", entry_point_key: null }], suggestions: [], corrected_query: null,
  } }), { headers: { "Content-Type": "application/json" } })));
  const select = mount();
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "печать" } });
  fireEvent.click(await screen.findByRole("button", { name: "Все проблемы услуги" }));
  expect(select).not.toHaveBeenCalled();
  expect(screen.getByRole("button", { name: "Принтер не печатает" })).toBeVisible();
});

it("does not turn a network failure into no matches and can retry", async () => {
  const fetchMock = vi.fn().mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce(new Response(JSON.stringify({
    status: "ok", search: { results: [result], suggestions: [], corrected_query: null },
  }), { headers: { "Content-Type": "application/json" } }));
  vi.stubGlobal("fetch", fetchMock);
  mount();
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "принтер" } });
  await screen.findByRole("alert");
  expect(screen.queryByText(/Подходящих проблем не найдено/)).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Повторить поиск" }));
  await waitFor(() => expect(screen.getByText(result.title)).toBeInTheDocument());
});
it("closes search results with Escape and reopens the same query on focus", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: "ok", search: {
    results: [result], suggestions: [], corrected_query: null,
  } }), { headers: { "Content-Type": "application/json" } })));
  mount();
  const input = screen.getByRole("searchbox");
  fireEvent.change(input, { target: { value: "принтер" } });
  await screen.findByRole("button", { name: /Принтер не печатает/ });
  fireEvent.keyDown(input, { key: "Escape" });
  expect(input).toHaveAttribute("aria-expanded", "false");
  expect(screen.queryByRole("button", { name: /Принтер не печатает/ })).not.toBeInTheDocument();
  fireEvent.focus(input);
  expect(screen.getByRole("button", { name: /Принтер не печатает/ })).toBeVisible();
});
it("allows pointer users to close the catalog without selecting a different service", () => {
  vi.stubGlobal("fetch", vi.fn());
  const select = mount();
  const input = screen.getByRole("searchbox");
  fireEvent.focus(input);
  fireEvent.click(screen.getByRole("button", { name: "Закрыть каталог" }));
  expect(input).toHaveAttribute("aria-expanded", "false");
  expect(screen.queryByRole("button", { name: "Печать" })).not.toBeInTheDocument();
  expect(select).not.toHaveBeenCalled();
});

it("offers a visible all-services action before focusing the search field", () => {
  vi.stubGlobal("fetch", vi.fn());
  mount();
  fireEvent.click(screen.getByRole("button", { name: "Все услуги" }));
  expect(screen.getByRole("button", { name: "Печать" })).toBeVisible();
});

it("groups matching problems under their service and removes repetitive descriptions and match diagnostics", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: "ok", search: {
    results: [{ ...result, description: result.title, offering_title: "Печать" },
      { ...result, title: "Бумага застряла", offering_title: "Печать", entry_point_key: "paper" }], suggestions: [], corrected_query: null,
  } }), { headers: { "Content-Type": "application/json" } })));
  mount();
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "принтер" } });
  const group = await screen.findByRole("region", { name: "Печать" });
  expect(group).toHaveTextContent("Бумага застряла");
  expect(screen.getAllByText(result.title)).toHaveLength(1);
  expect(screen.queryByText(result.match_reason)).not.toBeInTheDocument();
});

it("records an initial ordinary form selection without including its identity", () => {
  const fetchMock=vi.fn().mockResolvedValue({ok:true});vi.stubGlobal("fetch",fetchMock);
  const onCategorySelect=vi.fn();
  const client=new QueryClient();
  render(<QueryClientProvider client={client}><CatalogFunnel><CatalogSearch availableOfferings={[]} onSelect={()=>{}}
    categories={[{key:"legacy-private-key",title:"Обычная форма",items:[]}]} onCategorySelect={onCategorySelect}/></CatalogFunnel></QueryClientProvider>);
  fireEvent.click(screen.getByRole("button",{name:"Все услуги"}));
  fireEvent.click(screen.getByRole("button",{name:"Обычная форма"}));
  expect(onCategorySelect).toHaveBeenCalledWith("legacy-private-key");
  const events=fetchMock.mock.calls.map(([,init])=>JSON.parse(init.body));
  expect(events.map(event=>event.event)).toEqual(["opened","catalog_selected"]);
  expect(JSON.stringify(events)).not.toContain("legacy-private-key");
});
