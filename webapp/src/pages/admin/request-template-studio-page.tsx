import { useDeferredValue, useState, useEffect, useRef } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { OfferingDetails } from "../../features/request-template-studio/offering-details";
import type { AdminServiceCatalogOffering } from "../../features/service-catalog/api";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "../../components/ui/button";
import { PageShell, PageHeader, PageActions, ErrorState, LoadingState } from "../../components/ui-page/page-components";
import { useSession } from "../../features/auth/session-provider";
import { hasManagerStudioAccess } from "../../features/auth/workspace-access";
import { StudioAuthoringScope } from "../../features/request-template-studio/studio-authoring-scope";
import { fetchScenarioCatalog, convertForms, type ScenarioCatalog, type ScenarioCatalogGuide } from "../../features/request-template-studio/scenario-api";
import { ScenarioCatalogExplorer } from "../../features/request-template-studio/scenario-catalog";
import { ScenarioCategoryForm } from "../../features/request-template-studio/scenario-category-form";
import { ScenarioWizard } from "../../features/request-template-studio/scenario-wizard";
import { useScenarioEditor } from "../../features/request-template-studio/use-scenario-editor";
import { useScenarioContext } from "../../features/request-template-studio/use-scenario-context";
import { useScenarioDirtyGuard } from "../../features/request-template-studio/use-scenario-dirty-guard";
import { catalogEntries } from "../../features/request-template-studio/offering-card";
import { createScenarioStarter } from "../../features/request-template-studio/scenario-starter";
import { upgradeScenarioDraft } from "../../features/request-template-studio/scenario-v4-model";
import { ScenarioDocumentPanel } from "../../features/request-template-studio/scenario-document-panel";
import { ScenarioSaveRecovery } from "../../features/request-template-studio/scenario-save-recovery";

export function AdminRequestTemplateStudioPage() {
  const { offeringCode } = useParams();
  const [params] = useSearchParams();
  const { session } = useSession();
  const managerAuthor = hasManagerStudioAccess(session);
  return <StudioAuthoringScope.Provider value={managerAuthor ? "manager" : "standard"}>
    <StudioWorkspace key={[offeringCode ?? "catalog", params.get("service"), params.get("offering"), params.get("template")].join(":")} managerAuthor={managerAuthor} />
  </StudioAuthoringScope.Provider>;
}
type Selection = { kind: "offering"; offering: AdminServiceCatalogOffering } | { kind: "scenario"; id: string } | { kind: "new" };

function StudioWorkspace({ managerAuthor }: { managerAuthor: boolean }) {
  const { session } = useSession();
  const canManageCatalog = session?.actor_role === "admin";
  const canEdit = canManageCatalog || managerAuthor;
  const cache = useQueryClient();
  const { offeringCode } = useParams();
  const [params] = useSearchParams();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("all");
  const [offset, setOffset] = useState(0);
  const [category, setCategory] = useState<string | null>(() => params.get("service") ? `service:${params.get("service")}` : null);
  const [categoryEditor, setCategoryEditor] = useState<string | null>(null);
  const [categoryDirty, setCategoryDirty] = useState(false);
  const [inlineCategoryOpen, setInlineCategoryOpen] = useState(false);
  const [confirm, setConfirm] = useState<"leave" | "archive" | "switch" | null>(null);
  const [pending, setPending] = useState<Selection | null>(null);
  const [entryFocus, setEntryFocus] = useState<string | undefined>();
  const [catalogDirty, setCatalogDirty] = useState(false);
  const [explorerTab, setExplorerTab] = useState<"catalog" | "blocks">("blocks");
  const [selecting, setSelecting] = useState(false);
  const [studioBusy, setStudioBusy] = useState(false);
  const [selectionNotice, setSelectionNotice] = useState("");
  const [chooserData, setChooserData] = useState<ScenarioCatalog | null>(null);
  const [editorCatalog, setEditorCatalog] = useState<ScenarioCatalog | null>(null);
  const deferredQuery = useDeferredValue(query);
  const catalog = useQuery({ queryKey: ["scenario-catalog", offeringCode, deferredQuery, status, offset, category], queryFn: () => offeringCode ? fetchScenarioCatalog("", "all", 0, null, offeringCode) : fetchScenarioCatalog(deferredQuery, status, offset, category), placeholderData: previous => previous });
  const editor = useScenarioEditor(canEdit && !categoryDirty && !inlineCategoryOpen && !selecting && !confirm, false);
  const contextNotice = useScenarioContext(catalog.data, editor, canEdit, createForOffering);
  useScenarioDirtyGuard(editor.dirty || categoryDirty || catalogDirty);
  const createdFromLink=useRef(false);
  useEffect(()=>{if(params.get("create")==="1"&&catalog.data&&canEdit&&!createdFromLink.current){createdFromLink.current=true;newService();}},[catalog.data,canEdit,params]);
  const editing = !!editor.definition;
  const offering = catalog.data?.offerings.find(item => item.full_code === offeringCode);
  function newService() {
    const data = catalog.data;
    if (!data) return;
    const folder = data.categories.find(item=>item.id===category);
    const code = folder?.service_code ?? (category?.startsWith("service:") ? category.slice(8) : data.services.find(item=>item.lifecycle_status==="published"&&item.visibility==="public")?.code ?? "");
    editor.create(upgradeScenarioDraft(createScenarioStarter("Новая услуга","empty",code,folder?.id??null)),false);
    setExplorerTab("blocks");
  }
  async function createForOffering(item:AdminServiceCatalogOffering) {
    setSelecting(true); setSelectionNotice("");
    try {
      const result=(await convertForms(true,item.full_code)).items[0];
      if(result.detail){editor.accept(result.detail);setExplorerTab("blocks");void cache.invalidateQueries({queryKey:["scenario-catalog"]});}
      else setSelectionNotice(result.issues?.map(issue=>issue.message).join(" ")||"Форму нельзя перенести автоматически. Исходная услуга сохранена.");
    } catch {setSelectionNotice("Не удалось перенести форму. Действующая услуга сохранена; повторите проверку.");}
    finally {setSelecting(false);}
  }
  async function select(selection: Selection) {
    setSelectionNotice(""); setChooserData(null);
    if (selection.kind === "new") { newService(); return; }
    if (selection.kind === "scenario") { await editor.open(selection.id); setExplorerTab("blocks"); return; }
    setSelecting(true);
    try {
      const data = await fetchScenarioCatalog("", "all", 0, null, selection.offering.full_code);
      const item = catalogEntries(data).find(card => card.offering.full_code === selection.offering.full_code)?.offering;
      if (!item) { setSelectionNotice("Услуга недоступна. Обновите каталог и выберите другой пункт."); return; }
      setEditorCatalog(data);
      const maps = data.scenarios.filter(map => map.offering_full_code === item.full_code && !map.archived);
      if (maps.length === 1) { await editor.open(maps[0].id); setExplorerTab("blocks"); }
      else if (maps.length > 1) { setChooserData(data); setExplorerTab("catalog"); setSelectionNotice("Для услуги есть несколько карт. Выберите нужную в левой панели."); }
      else if (canEdit && item.request_template_key && item.service_code) { await createForOffering(item); setExplorerTab("blocks"); }
      else { setSelectionNotice(canEdit ? "Для этой услуги сначала нужен шаблон обработки. Откройте настройки услуги в каталоге." : "У услуги пока нет карты. Создание доступно администратору."); setExplorerTab("catalog"); }
    } catch { setSelectionNotice("Не удалось открыть услугу. Повторите выбор в каталоге."); }
    finally { setSelecting(false); }
  }
  function requestSelection(selection: Selection) {
    if (editor.busy || selecting || !!confirm || inlineCategoryOpen) return;
    if (selection.kind === "offering" && selection.offering.full_code === editor.definition?.offering_full_code) { setExplorerTab("blocks"); return; }
    if (selection.kind === "scenario" && selection.id === editor.detail?.scenario.id) { setExplorerTab("blocks"); return; }
    if (editor.dirty || categoryDirty) { setPending(selection); setConfirm("switch"); }
    else void select(selection);
  }
  const workbenchCatalog = catalog.data && editorCatalog ? { ...catalog.data, offerings: [...catalog.data.offerings, ...editorCatalog.offerings.filter(item => !catalog.data!.offerings.some(other => other.full_code === item.full_code))], services: [...catalog.data.services, ...editorCatalog.services.filter(item => !catalog.data!.services.some(other => other.code === item.code))], categories: [...catalog.data.categories, ...editorCatalog.categories.filter(item => !catalog.data!.categories.some(other => other.id === item.id))] } : catalog.data;
  function leave() { setEntryFocus(undefined); if (editor.dirty || categoryDirty) setConfirm("leave"); else editor.close(); }
  async function openGuide(guide: ScenarioCatalogGuide) {
    if (editor.busy || selecting) return;
    setSelectionNotice("");
    await editor.open(guide.identifier, ({ draft: { definition } }) => {
      const entry = definition.entry_points?.find(item => item.key === definition.catalog_guide_entry_key);
      const target = entry?.target_block_id ?? guide.target_block_id;
      setEntryFocus(definition.blocks?.some(block => block.id === target) ? target : undefined);
      setExplorerTab("blocks");
    });
  }
  return <PageShell width="full" className="studio-workspace">
    <div className={editing ? "studio-workspace-heading bg-white/95" : "bg-white/95 pb-3"}>
      <PageHeader title={editing ? "Студия обращений" : "Каталог услуг"} description={editing ? undefined : offeringCode ? "Форма, сценарий и история одной услуги." : "Настраивайте услуги, которые видят сотрудники, и способы помощи для них."} actions={<PageActions>{editing ? offeringCode && <Button variant="ghost" disabled={studioBusy || editor.busy || selecting || !!confirm || inlineCategoryOpen} onClick={leave}>Вернуться к услуге</Button> : offeringCode ? <Link className="inline-flex min-h-11 items-center px-4 text-sm font-semibold underline" to="/app/admin/request-template-studio">Вернуться в каталог</Link> : null}</PageActions>} />
    </div>
    {!canEdit && <p className="text-sm text-slate-500">Режим чтения: изменения доступны администратору.</p>}
    {contextNotice && <p role="status">{contextNotice}</p>}
    {editing && !editor.message && <p role="status" className="studio-save-status">{editor.save.isPending ? "Сохранение черновика…" : editor.conflict ? "Конфликт ревизий — правки остаются в редакторе" : editor.dirty ? "Изменения сохранятся автоматически" : editor.detail ? "Черновик сохранён" : "Выберите услугу или карту в каталоге слева — либо начните новую карту."}</p>}
    {selectionNotice && <p role="status">{selectionNotice}</p>}
    {(editor.loading || selecting) && <p role="status">Открытие карты…</p>}
    {editor.message && <p role="status" className="studio-save-status text-emerald-900">{editor.message}</p>}
    {editor.error && <div role="alert" className="space-y-2 rounded-md bg-amber-50 p-3"><p className="whitespace-pre-line">{editor.error}</p>{editor.accessError && <ScenarioSaveRecovery key={editor.definition?.scenario_key} kind={editor.accessError} actorLogin={session?.user_login} disabled={studioBusy || editor.busy || selecting || !!confirm} onRetry={() => editor.save.mutate()} />}{!editor.accessError && !editor.conflict && <Button variant="outline" disabled={studioBusy || editor.busy || selecting || !!confirm} onClick={() => editor.save.mutate()}>Повторить автосохранение</Button>}{editor.loadId && !editor.accessError && <Button variant="secondary" disabled={studioBusy || editor.busy || selecting || !!confirm} onClick={() => editor.open(editor.loadId!)}>Загрузить серверную версию</Button>}</div>}
    {catalog.isError && catalog.data && <div role="alert">Не удалось обновить каталог. Показана предыдущая версия; локальные настройки сохранены. <Button variant="ghost" onClick={()=>void catalog.refetch()}>Повторить обновление каталога</Button></div>}
    {catalog.isPending ? <LoadingState label="Загрузка Студии" /> : catalog.isError && !catalog.data ? <ErrorState title="Каталог недоступен" message="Не удалось получить сценарии. Проверьте соединение и повторите." onRetry={() => void catalog.refetch()} /> : catalog.data && workbenchCatalog && <>
      {categoryEditor ? <ScenarioCategoryForm key={categoryEditor} catalog={catalog.data} category={catalog.data.categories.find(item => item.id === categoryEditor)} onDirty={setCategoryDirty} onCancel={() => setCategoryEditor(null)} onDone={async () => { await cache.invalidateQueries({ queryKey: ["scenario-catalog"] }); setCategoryEditor(null); }} /> : editing && editor.definition ? <>
        <ScenarioWizard actorIdentity={`${session?.user_login ?? ""}:${session?.actor_role ?? ""}`} ensureSaved={editor.ensureSaved} getDefinition={editor.getDefinition} onBusy={setStudioBusy} onUpgrade={canManageCatalog ? editor.enableV4 : undefined} entryFocus={entryFocus} key={editor.definition.scenario_key} definition={editor.definition} detail={editor.detail} catalog={workbenchCatalog} disabled={!canEdit || editor.upgrading || editor.loading || (!editor.detail && editor.save.isPending) || selecting || !!confirm || editor.archive.isPending || !!editor.detail?.scenario.archived} simulationDisabled={editor.busy || selecting || !!editor.detail?.scenario.archived || !(canEdit || session?.actor_role === "auditor")} dirty={editor.dirty} onChange={editor.change} onAccept={editor.accept} onCatalog={leave} explorerTab={explorerTab} onExplorerTab={setExplorerTab} catalogPanel={{ data: chooserData ?? catalog.data, query, category, status, canEdit, canManageCatalog, busy: editor.busy || selecting || !!confirm || inlineCategoryOpen, selectedOffering: editor.definition.offering_full_code, onQuery: value => { setChooserData(null); setQuery(value); setOffset(0); }, onStatus: value => { setChooserData(null); setStatus(value); setOffset(0); }, onCategory: value => { setChooserData(null); setCategory(value); setOffset(0); }, onOffering: item => requestSelection({ kind: "offering", offering: item }), onScenario: item => requestSelection({ kind: "scenario", id: item.id }), onNew: () => requestSelection({ kind: "new" }), onNewCategory: () => setCategoryEditor("new"), onPage: setOffset, onBack: chooserData ? () => setChooserData(null) : undefined }} onCategoryDirty={setCategoryDirty} onCategoryOpen={setInlineCategoryOpen} onCategoryCreated={async () => { await cache.invalidateQueries({ queryKey: ["scenario-catalog"] }); }} />
        {canManageCatalog && editor.detail && <div className="flex flex-wrap gap-2"><Button variant="ghost" disabled={studioBusy || editor.busy || selecting || !!confirm || editor.dirty || inlineCategoryOpen} onClick={() => editor.create(editor.definition!)}>Создать копию</Button>{!editor.detail.scenario.archived && <Button variant="ghost" disabled={studioBusy || editor.busy || selecting || !!confirm || editor.dirty || inlineCategoryOpen} onClick={() => setConfirm("archive")}>Архивировать сценарий</Button>}</div>}
      </> : <ScenarioCatalogExplorer data={chooserData ?? catalog.data} query={query} status={status} category={category} canEdit={canEdit} canManageCatalog={canManageCatalog} onQuery={value => { setQuery(value); setOffset(0); }} onStatus={value => { setStatus(value); setOffset(0); }} onCategory={value => { setCategory(value); setOffset(0); }} initialOffering={offeringCode} onDirty={setCatalogDirty} onNewMap={newService} onOpen={(item,blockId) => { setEntryFocus(blockId); void editor.open(item.id); }} onOpenGuide={offeringCode ? undefined : openGuide} onCreateForOffering={createForOffering} onEditCategory={setCategoryEditor} onPage={setOffset} />}
    </>}
    {!managerAuthor && editing && editor.definition && <ScenarioDocumentPanel definition={editor.definition} detail={editor.detail} dirty={editor.dirty} disabled={!canEdit||editor.busy||!!editor.detail?.scenario.archived} onChange={editor.change}/>}
    {confirm && <div role="alert" className="rounded-xl border border-amber-300 p-4"><p>{confirm === "leave" ? "Уйти без сохранения локальных изменений?" : confirm === "switch" ? "Переключить карту без сохранения локальных изменений?" : "Архивировать сценарий? Новые пользовательские сеансы будут недоступны."}</p><div className="mt-3 flex flex-wrap gap-2"><Button disabled={studioBusy || editor.busy || selecting} onClick={() => { if (confirm === "leave") editor.close(); else if (confirm === "switch" && pending) { editor.close(); void select(pending); } else editor.archive.mutate(); setPending(null); setConfirm(null); }}>{confirm === "leave" ? "Уйти без сохранения" : confirm === "switch" ? "Переключить без сохранения" : "Подтвердить архивирование"}</Button><Button variant="ghost" onClick={() => { setPending(null); setConfirm(null); }}>Отмена</Button></div></div>}
  </PageShell>;
}
