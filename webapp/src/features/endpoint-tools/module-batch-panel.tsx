import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "../../components/ui/button";
import { useSession } from "../auth/session-provider";
import { acceptedToolKey, createModuleBatch, getModuleBatch, hasPendingToolKey, pendingToolKey, toolReadAccessLost } from "./api";
import { ApplicationTiming } from "./application-timing";
import { STATUS_LABELS, type ModuleRecipeSelection, type ToolItem, type ToolRun } from "./types";
import { useVisiblePage } from "./use-endpoint-tools";

const GROUP_LABELS = {
  running: "Группа выполняется",
  succeeded: "Группа завершена",
  partial: "Частичный результат",
  failed: "Проверки группы завершились с ошибками",
};

export type DraftRecipe = ModuleRecipeSelection & {readonly title: string};

export function ModuleBatchPanel({ticketId, device, canRun, allowReplay = false, recipes, tools, openedBatchId, selectedRunId,
  onRemove, onStart, onAccepted, onSelectRun}: {
  ticketId: string;
  device: string;
  canRun: boolean;
  allowReplay?: boolean;
  recipes: readonly DraftRecipe[];
  tools: readonly ToolItem[];
  openedBatchId: string | null;
  selectedRunId?: string;
  onRemove: (index: number) => void;
  onStart: () => void;
  onAccepted: (submitted: readonly DraftRecipe[]) => void;
  onSelectRun: (run: ToolRun) => void;
}) {
  const {session, status} = useSession();
  const account = session?.user_login ?? "";
  const visible = useVisiblePage();
  const queries = useQueryClient();
  const [acceptedBatchId, setAcceptedBatchId] = useState<string | null>(null);
  const batchId = openedBatchId ?? acceptedBatchId;
  const scope = ["endpoint-tools", account, ticketId, device];
  const batchKey = (id: string | null) => [...scope, "module-batch", id];
  const selections: ModuleRecipeSelection[] = recipes.map(({module_key, version, inputs}) => ({module_key, version, inputs}));
  const intent = ["module-batch", selections];
  const canLaunch = canRun || (allowReplay && hasPendingToolKey(account, ticketId, device, intent));
  const create = useMutation({
    mutationFn: async (submitted: {draft: readonly DraftRecipe[]; selections: ModuleRecipeSelection[]; replayOnly: boolean}) => {
      const identity = pendingToolKey(account, ticketId, device, ["module-batch", submitted.selections], {replayOnly: submitted.replayOnly});
      const group = await createModuleBatch(ticketId, device, identity.key, submitted.selections);
      acceptedToolKey(identity);
      return group;
    },
    onSuccess: (group, submitted) => {
      queries.setQueryData(batchKey(group.batch_id), group);
      void queries.invalidateQueries({queryKey: [...scope, "history"]});
      setAcceptedBatchId(group.batch_id);
      onAccepted(submitted.draft);
    },
  });
  const query = useQuery({
    queryKey: batchKey(batchId),
    queryFn: ({signal}) => getModuleBatch(ticketId, device, batchId!, signal),
    enabled: !!batchId && !!account && status !== "anonymous" && visible,
    retry: false,
    refetchInterval: result => !toolReadAccessLost(result.state.error) && result.state.data?.status === "running" ? 2000 : false,
    refetchIntervalInBackground: false,
  });
  const accessLost = toolReadAccessLost(query.error);
  const group = accessLost ? undefined : query.data;
  if (!recipes.length && !batchId) return null;

  return <section aria-label="Группа проверок" className="space-y-3 border-t border-border pt-5">
    <h3 className="font-semibold">Группа проверок</h3>
    {!!recipes.length && <>
      <ul className="space-y-2">{recipes.map((recipe, index) => <li key={JSON.stringify(recipe)} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border p-2 text-sm">
        <div className="min-w-0 break-words">
          <p>{recipe.title} · {recipe.version}</p>
          {!!Object.keys(recipe.inputs).length && <p className="text-xs text-slate-500">{Object.entries(recipe.inputs).map(([name,value]) => `${name}: ${value}`).join(" · ")}</p>}
        </div>
        <Button type="button" size="sm" variant="outline" aria-label={`Убрать из группы: ${recipe.title}`} disabled={create.isPending} onClick={() => onRemove(index)}>Убрать</Button>
      </li>)}</ul>
      {recipes.length === 1 && <p className="text-sm text-slate-600">Добавьте ещё одну проверку.</p>}
      <Button type="button" size="sm" disabled={!canLaunch || create.isPending || recipes.length < 2}
        onClick={() => { onStart(); create.mutate({draft: recipes, selections, replayOnly: !canRun}); }}>
        {create.isPending ? "Отправляем…" : `Запустить группу (${recipes.length})`}
      </Button>
    </>}
    {create.isError && <p role="alert" className="text-sm text-rose-700">{create.error.message}</p>}
    {batchId && query.isPending && <output>Загружаем группу…</output>}
    {query.isError && <p role="alert" className="text-sm text-amber-800">{accessLost ? "Доступ к группе закрыт или устройство изменилось." : "Не удалось обновить состояние группы."}</p>}
    {group && <>
      <output className="block text-sm font-semibold">{GROUP_LABELS[group.status]}</output>
      <ul className="space-y-2">{group.runs.map(run => {
        const title = tools.find(tool => tool.module_key === run.module_key && tool.version === run.version)?.title ?? run.module_key;
        const parameters = Object.entries(run.inputs).flatMap(([name, value]) => {
          if (typeof value === "string") return [`${name}: ${value}`];
          if (typeof value === "number") return [`${name}: ${value}`];
          return [];
        }).join(" · ");
        return <li key={run.run_id}><button type="button" aria-pressed={selectedRunId === run.run_id}
          className="flex w-full flex-wrap justify-between gap-2 rounded-lg border border-border p-2 text-left text-sm aria-pressed:border-brand-600"
          onClick={() => onSelectRun(run)}>
          <span>{title} · {run.version}{parameters && ` · ${parameters}`}</span>
          <span>{STATUS_LABELS[run.status]}</span>
        </button></li>;
      })}</ul>
      {group.status !== "running" && <ApplicationTiming group={group} account={account} device={device} />}
    </>}
  </section>;
}
