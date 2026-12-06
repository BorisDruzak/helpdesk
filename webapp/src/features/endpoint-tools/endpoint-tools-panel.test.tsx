import { QueryClient,QueryClientProvider } from "@tanstack/react-query";
import { fireEvent,render,screen,waitFor } from "@testing-library/react";
import { afterEach,expect,it,vi } from "vitest";
vi.mock("../auth/session-provider",()=>({useSession:()=>({status:"authenticated",session:{user_login:"operator",actor_role:"support",permissions:["ticket.tool.run"]}})}));
const item={module_key:"helpdesk.dns",version:"1.0.0",title:"Проверка DNS",availability:"available",reason_code:null,
  input_controls:[{name:"target",value_type:"string",minimum:null,maximum:null,enum_values:null}],
  fixed_settings:[{step_id:"dns",parameter:"family",value:"ipv4"}],capabilities:["dns.resolve"]};
function response(data:unknown){return new Response(JSON.stringify({status:"success",data}),{headers:{"content-type":"application/json"}});}
afterEach(()=>{vi.restoreAllMocks();sessionStorage.clear();});
it("renders literal settings and does not enable an unavailable published tool",async()=>{
  const module=await import("./endpoint-tools-panel").catch(()=>null);
  expect(module).not.toBeNull();
  vi.stubGlobal("fetch",vi.fn(async(input)=>String(input).endsWith("/runs")?response({schema_version:"endpoint_tool_run_history_v1",items:[]}):response({schema_version:"endpoint_tool_catalog_v1",ticket_id:"ticket",device_ref:"device",enabled:true,can_run:true,observed_at:"2026-10-12T10:00:00Z",items:[item,{...item,module_key:"helpdesk.ping",title:"Проверка связи",availability:"unknown",reason_code:"agent_facts_missing"}],next_cursor:null,profiles:[]})));
  const query=new QueryClient({defaultOptions:{queries:{retry:false},mutations:{retry:false}}});
  const Panel=module!.EndpointToolsPanel;
  render(<QueryClientProvider client={query}><Panel ticketId="ticket"/></QueryClientProvider>);
  fireEvent.change(await screen.findByRole("combobox",{name:"Инструмент Endpoint"}),{target:{value:"helpdesk.dns:1.0.0"}});
  expect(await screen.findByText(/IPv4/)).toBeInTheDocument();
  fireEvent.change(screen.getByRole("combobox",{name:"Инструмент Endpoint"}),{target:{value:"helpdesk.ping:1.0.0"}});
  expect(screen.getByRole("button",{name:"Запустить проверку"})).toBeDisabled();
});

it("keeps selected run B when an older response for A arrives",async()=>{
  const {EndpointToolsPanel}=await import("./endpoint-tools-panel");
  const now="2026-10-12T10:00:00Z";
  const run=(id:string,target:string)=>({schema_version:"endpoint_tool_run_v1",run_id:id,ticket_id:"ticket",device_ref:"device",kind:"module",module_key:id==="A"?"helpdesk.dns.a":"helpdesk.dns.b",version:"1.0.0",profile:null,inputs:{target},status:"succeeded",remote_ref:id,error_code:null,created_at:now,batch_id:null,
    safe_result:{schema_version:"endpoint_module_operation_v1",operation_id:id,device_id:"device",module_key:item.module_key,version:"1.0.0",status:"succeeded",created_at:now,deadline_at:now,expected_step_count:1,steps:[{sequence:0,capability:"dns.resolve",status:"succeeded",safe_result:{schema_version:"dns_resolve_result_v1",target,status:"succeeded",collected_at:now,addresses:[],address_count:0}}]}});
  let resolveA!:(value:Response)=>void;
  const fetcher=vi.fn(async(input:RequestInfo|URL)=>{
    const url=String(input);
    if(url.endsWith("/runs/A")) return new Promise<Response>(resolve=>{resolveA=resolve;});
    if(url.endsWith("/runs/B")) return response(run("B","b.example.test"));
    if(url.endsWith("/runs")) return response({schema_version:"endpoint_tool_run_history_v1",items:[run("A","a.example.test"),run("B","b.example.test")]});
    return response({schema_version:"endpoint_tool_catalog_v1",ticket_id:"ticket",device_ref:"device",enabled:true,can_run:true,observed_at:now,items:[item],next_cursor:null,profiles:[]});
  });
  vi.stubGlobal("fetch",fetcher);
  const query=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={query}><EndpointToolsPanel ticketId="ticket"/></QueryClientProvider>);
  fireEvent.click(await screen.findByText("История запусков"));
  fireEvent.click(await screen.findByRole("button",{name:/helpdesk.dns.a/}));
  await waitFor(()=>expect(resolveA).toBeDefined());
  fireEvent.click(screen.getByRole("button",{name:/helpdesk.dns.b/}));
  await screen.findByText("b.example.test");
  resolveA(response(run("A","a.example.test")));
  await waitFor(()=>expect(screen.queryByText("a.example.test")).not.toBeInTheDocument());
  expect(screen.getByText("b.example.test")).toBeInTheDocument();
});

it("opens a persisted run while the catalog is unavailable on first load", async () => {
  const {EndpointToolsPanel} = await import("./endpoint-tools-panel");
  const now = "2026-12-04T10:00:00Z";
  const run = {
    schema_version: "endpoint_tool_run_v1", run_id: "saved", ticket_id: "ticket", device_ref: "device", kind: "module",
    module_key: item.module_key, version: item.version, profile: null, inputs: {target: "stored.example.test"}, status: "succeeded",
    remote_ref: "remote", error_code: null, created_at: now, batch_id: null,
  };
  let catalogStatus = 503;
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith("/runs")) return response({schema_version: "endpoint_tool_run_history_v1", items: [run]});
    if (url.endsWith("/runs/saved")) return response({...run, safe_result: null});
    return new Response(null, {status: catalogStatus});
  }));
  const query = new QueryClient();
  render(<QueryClientProvider client={query}><EndpointToolsPanel ticketId="ticket"/></QueryClientProvider>);
  await screen.findByText(/Не удалось получить инструменты Endpoint/, {}, {timeout: 3000});
  fireEvent.click(screen.getByText("История запусков"));
  fireEvent.click(await screen.findByRole("button", {name: /helpdesk\.dns/}, {timeout: 3000}));
  expect(await screen.findByText(/stored\.example\.test/, {}, {timeout: 3000})).toBeVisible();
  expect(screen.queryByRole("button", {name: "Запустить проверку"})).not.toBeInTheDocument();

  catalogStatus = 403;
  fireEvent.click(screen.getByRole("button", {name: "Обновить"}));
  await screen.findByText("История временно недоступна", {}, {timeout: 3000});
  expect(screen.queryByText(/stored\.example\.test/)).not.toBeInTheDocument();
});

it("replays only the previously submitted group when catalog refresh fails", async () => {
  const {EndpointToolsPanel} = await import("./endpoint-tools-panel");
  const observed = "2026-12-04T10:00:00Z";
  const requests: string[] = [];
  let offline = false;
  const modules = {schema_version: "endpoint_tool_catalog_v1", ticket_id: "ticket", device_ref: "device",
    enabled: true, can_run: true, observed_at: observed, items: [item], next_cursor: null, profiles: []};
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith("/runs")) return response({schema_version: "endpoint_tool_run_history_v1", items: []});
    if (url.endsWith("/module-batches") && init?.method === "POST") {
      requests.push(String(init.body));
      return new Response(null, {status: 503});
    }
    return offline ? new Response(null, {status: 503}) : response(modules);
  }));
  const query = new QueryClient();
  render(<QueryClientProvider client={query}><EndpointToolsPanel ticketId="ticket"/></QueryClientProvider>);
  fireEvent.change(await screen.findByRole("combobox", {name: "Инструмент Endpoint"}), {target: {value: "helpdesk.dns:1.0.0"}});
  const target = screen.getByRole("textbox", {name: /Адрес или имя/});
  const add = screen.getByRole("button", {name: "Добавить в группу"});
  for (const host of ["first.example.test", "second.example.test"]) {
    fireEvent.change(target, {target: {value: host}});
    fireEvent.click(add);
  }

  const refresh = screen.getByRole("button", {name: "Обновить"});
  offline = true;
  fireEvent.click(refresh);
  await screen.findByText(/Не удалось получить инструменты Endpoint/);
  const launch = () => screen.getByRole("button", {name: "Запустить группу (2)"});
  expect(launch()).toBeDisabled();
  expect(add).toBeDisabled();
  expect(screen.getByRole("button", {name: "Собрать общий контекст"})).toBeDisabled();
  expect(requests).toHaveLength(0);

  offline = false;
  fireEvent.click(refresh);
  await waitFor(() => expect(launch()).toBeEnabled());
  fireEvent.click(launch());
  await screen.findByText("Не удалось связаться с Endpoint");
  offline = true;
  fireEvent.click(refresh);
  await screen.findByText(/Не удалось получить инструменты Endpoint/);
  expect(launch()).toBeEnabled();
  expect(screen.getByRole("button", {name: "Запустить проверку"})).toBeDisabled();
  fireEvent.click(launch());
  await waitFor(() => expect(requests).toHaveLength(2));
  expect(requests[1]).toBe(requests[0]);
});

it("keeps distinct inputs for runs of one recipe in the same draft group", async () => {
  const {EndpointToolsPanel} = await import("./endpoint-tools-panel");
  const fetcher = vi.fn(async (input: RequestInfo | URL) => String(input).endsWith("/runs")
    ? response({schema_version: "endpoint_tool_run_history_v1", items: []})
    : response({schema_version: "endpoint_tool_catalog_v1", ticket_id: "ticket", device_ref: "device", enabled: true,
        can_run: true, observed_at: "2026-12-04T10:00:00Z", items: [item], next_cursor: null, profiles: []}));
  vi.stubGlobal("fetch", fetcher);
  const query = new QueryClient();
  render(<QueryClientProvider client={query}><EndpointToolsPanel ticketId="ticket"/></QueryClientProvider>);
  fireEvent.change(await screen.findByRole("combobox", {name: "Инструмент Endpoint"}), {target: {value: "helpdesk.dns:1.0.0"}});
  const target = screen.getByRole("textbox", {name: /Адрес или имя/});
  const add = screen.getByRole("button", {name: "Добавить в группу"});
  fireEvent.change(target, {target: {value: "first.example.test"}});
  fireEvent.click(add);
  fireEvent.click(add);
  expect(screen.getByRole("button", {name: "Запустить группу (1)"})).toBeDisabled();
  fireEvent.change(target, {target: {value: "second.example.test"}});
  fireEvent.click(add);
  expect(screen.getByRole("button", {name: "Запустить группу (2)"})).toBeEnabled();
  expect(screen.getByText("target: first.example.test")).toBeVisible();
  expect(screen.getByText("target: second.example.test")).toBeVisible();
  fireEvent.click(screen.getAllByRole("button", {name: "Убрать из группы: Проверка DNS"})[0]);
  expect(screen.queryByText("target: first.example.test")).not.toBeInTheDocument();
  expect(screen.getByRole("button", {name: "Запустить группу (1)"})).toBeDisabled();
});
