import { afterEach,expect,it,vi } from "vitest";
import { pendingToolKey,createRun,getRun,createBatch,createModuleBatch } from "./api";
afterEach(()=>{vi.restoreAllMocks();sessionStorage.clear();});
it("never allocates a fresh identity for replay-only dispatch", () => {
  expect(() => pendingToolKey("operator", "ticket", "device", {target: "example.test"}, {replayOnly: true})).toThrow();
  expect(sessionStorage).toHaveLength(0);
});

it("prevents dispatch when a replay identity cannot be saved",()=>{
  vi.spyOn(Storage.prototype,"setItem").mockImplementation(()=>{throw new Error("blocked");});
  expect(()=>pendingToolKey("operator","ticket","device",["dns","1.0.0",{target:"example.test"}])).toThrow(/безопасного повтора/);
});
it("does not read a foreign run into the selected query",async()=>{
  vi.stubGlobal("fetch",vi.fn(async()=>new Response(JSON.stringify({status:"success",data:{schema_version:"endpoint_tool_run_v1",run_id:"other",ticket_id:"ticket"}}),{status:200,headers:{"content-type":"application/json"}})));
  await expect(getRun("ticket","selected")).rejects.toThrow();
});
it("rejects a created context batch owned by another ticket",async()=>{
  vi.stubGlobal("fetch",vi.fn(async()=>new Response(JSON.stringify({status:"success",data:{schema_version:"endpoint_tool_batch_v1",batch_id:"batch",ticket_id:"other",runs:[]}}),{status:200,headers:{"content-type":"application/json"}})));
  await expect(createBatch("ticket","request-key","device")).rejects.toThrow();
});

it("rejects a group receipt that swaps inputs between runs of the same version", async () => {
  const recipes = ["first.example.test", "second.example.test"].map(target => ({
    module_key: "helpdesk.dns", version: "1.0.0", inputs: {target},
  }));
  const runs = [...recipes].reverse().map((recipe, index) => ({
    ...recipe, run_id: `run-${index}`, kind: "module", ticket_id: "ticket", device_ref: "device", batch_id: "group",
  }));
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({
    status:"success", data:{schema_version:"endpoint_tool_module_batch_v1", batch_id:"group", ticket_id:"ticket", status:"running", runs},
  }), {status:200})));
  await expect(createModuleBatch("ticket", "device", "request-key", recipes)).rejects.toThrow(/выбранными проверками/);
});
