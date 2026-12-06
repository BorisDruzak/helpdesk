import { useState } from "react";
import { Button } from "../../components/ui/button";
import {Select} from "../../components/ui/select";
import { useSession } from "../auth/session-provider";
import { SupportBootstrapApiError } from "../queues/api";
import { orderedToolInputs } from "./api";
import { useEndpointTools } from "./use-endpoint-tools";
import { ToolForm } from "./tool-form";
import { EndpointToolResult } from "./tool-result";
import { reasonText, type ToolRun } from "./types";
import { ContextBatchPanel } from "./context-batch-panel";
import { ModuleBatchPanel, type DraftRecipe } from "./module-batch-panel";
import { useToolAttachment } from "./use-tool-attachment";
function Workspace({ticketId}:{ticketId:string}) {
  const state=useEndpointTools(ticketId);
  const [selected,setSelected]=useState<string|null>(null);
  const [draft,setDraft]=useState<{device:string;recipes:DraftRecipe[]}>();
  const [openedGroup,setOpenedGroup]=useState<{device:string;id:string}>();
  const catalog = state.catalog.data;
  const tools = catalog?.enabled && catalog.device_ref === state.device ? catalog : undefined;
  const canRun = state.catalog.isSuccess && !!tools?.can_run;
  const catalogError = state.catalog.error;
  const allowReplay = !!tools?.can_run && !!catalogError &&
    (!(catalogError instanceof SupportBootstrapApiError) || catalogError.status >= 500);
  const attachment=useToolAttachment(ticketId,state.device);
  const tool=tools?.items.find(t=>`${t.module_key}:${t.version}`===selected);
  const recipes = draft?.device === state.device ? draft.recipes : [];
  const updateDraft = (next: DraftRecipe[]) => setDraft({device:state.device,recipes:next});
  const addRecipe = (inputs: Record<string, string | number>) => {
    if (!canRun || !tool) return;
    const recipe = {module_key:tool.module_key,version:tool.version,title:tool.title,inputs:orderedToolInputs(inputs)};
    setDraft(current => {
      const currentRecipes = current?.device === state.device ? current.recipes : [];
      if (currentRecipes.length >= 6 || currentRecipes.some(existing => existing.module_key === recipe.module_key &&
          existing.version === recipe.version && JSON.stringify(existing.inputs) === JSON.stringify(recipe.inputs))) return current;
      return {device: state.device, recipes: [...currentRecipes, recipe]};
    });
  };
  const openRun = (run: ToolRun) => {
    state.chooseRun(run);
    if (run.module_key) setSelected(`${run.module_key}:${run.version}`);
    if (run.kind === "module" && run.batch_id) setOpenedGroup({device:state.device,id:run.batch_id});
  };
  return <section aria-label="Инструменты Endpoint" className="endpoint-tools-container min-w-0 space-y-5">
    <div className="flex flex-wrap items-start justify-between gap-2"><div><h2 className="text-base font-semibold text-slate-950">Инструменты Endpoint</h2><p className="text-xs text-slate-500">Проверки на компьютере заявителя</p></div><Button size="sm" variant="outline" onClick={()=>void state.catalog.refetch()}>Обновить</Button></div>
    {state.catalog.isPending && <p role="status">Загружаем доступные инструменты…</p>}
    {catalogError && <p role="alert">Не удалось получить инструменты Endpoint. {catalogError.message}</p>}
    {catalog && !catalog.enabled && <p role="status">Рабочее пространство пока выключено</p>}
    {tools && <>
      <label className="block space-y-1"><span className="text-sm font-medium">Инструмент Endpoint</span><Select value={selected??""} onChange={event=>{setSelected(event.target.value||null);state.chooseRun(null);}}><option value="">Выберите инструмент…</option>{tools.items.map(item=><option key={`${item.module_key}:${item.version}`} value={`${item.module_key}:${item.version}`}>{item.title} · {item.version}{item.availability!=="available"?` · ${reasonText(item.reason_code)}`:""}</option>)}</Select></label>
      {state.catalog.isSuccess && !tools.items.length && <p>Для этого компьютера нет опубликованных инструментов.</p>}
      {state.catalog.isSuccess && tools.next_cursor && <Button variant="outline" size="sm" onClick={()=>state.setCursor(tools.next_cursor)}>Следующая страница</Button>}
    </>}
    {!state.accessLost && (tools || state.selection) && <div className={tools ? "endpoint-tools-columns grid min-w-0 gap-4" : "min-w-0"}>
      {tools && <section className="min-w-0 rounded-xl border border-border bg-white p-4" aria-label="Параметры инструмента">
        {tool ? <ToolForm key={`${state.device}:${tool.module_key}:${tool.version}`} tool={tool} canRun={canRun}
          canReplay={allowReplay ? inputs => state.hasPendingRun(tool, inputs) : undefined}
          pending={state.create.isPending} onRun={inputs=>state.create.mutate({tool,inputs,selectionVersion:state.selectionVersion(),replayOnly:!canRun})}
          onAdd={addRecipe} groupFull={recipes.length>=6}/>
          : <p className="text-sm text-slate-500">Выберите доступный инструмент</p>}
        {state.create.isError && <p role="alert" className="mt-3 text-sm text-rose-700">{state.create.error.message}</p>}
      </section>}
      <div className="min-w-0 rounded-xl border border-border bg-white p-4">{state.run.isError?<p role="alert">Не удалось прочитать выбранный результат. {state.run.error.message}</p>:state.selection&&state.run.isPending?<p role="status">Загружаем выбранный запуск…</p>:state.run.data?<EndpointToolResult run={state.run.data} onAttach={attachment.canAttach?attachment.attach:undefined} attaching={attachment.mutation.isPending} attachedSteps={[...new Set([...(state.run.data.attached_steps??[]),...Array.from({length:8},(_,i)=>i).filter(i=>attachment.known(state.run.data!.run_id,i))])]}/>:<p className="text-sm text-slate-500">Результат выбранной проверки появится здесь</p>}</div>
    </div>}
    {attachment.mutation.isError&&<p role="alert">Не удалось приложить выбранный результат: {attachment.mutation.error.message}</p>}
    {state.device && <ModuleBatchPanel key={state.device} ticketId={ticketId} device={state.device} canRun={canRun} allowReplay={allowReplay}
      recipes={recipes} tools={tools?.items ?? []} selectedRunId={state.selection?.run_id}
      openedBatchId={openedGroup?.device === state.device ? openedGroup.id : null}
      onRemove={index=>updateDraft(recipes.filter((_,i)=>i!==index))} onStart={()=>setOpenedGroup(undefined)}
      onAccepted={submitted=>setDraft(current=>current?.device===state.device
        ? {...current,recipes:current.recipes.filter(recipe=>!submitted.includes(recipe))} : current)} onSelectRun={openRun}/>}
    {state.device && <ContextBatchPanel key={`${state.account}:${ticketId}:${state.device}`} ticketId={ticketId} deviceRef={state.device} canRun={canRun}/>}
    <details className="rounded-xl border border-border bg-white p-3"><summary className="cursor-pointer text-sm font-medium">История запусков</summary>{state.accessLost||state.history.isError?<p role="alert">История временно недоступна</p>:<div className="mt-3 space-y-2">{state.history.data?.items.filter(run=>run.ticket_id===ticketId && run.device_ref===state.device).map(run=><button className="block w-full rounded-lg border border-border p-2 text-left text-sm" type="button" key={run.run_id} onClick={()=>openRun(run)}>{run.module_key??run.profile??"Диагностика"} · {new Date(run.created_at).toLocaleString("ru-RU")}</button>)}</div>}</details>
  </section>;
}
export function EndpointToolsPanel({ticketId}:{ticketId:string}) {const {session}=useSession();return <Workspace key={`${session?.user_login??""}:${ticketId}`} ticketId={ticketId}/>;}
