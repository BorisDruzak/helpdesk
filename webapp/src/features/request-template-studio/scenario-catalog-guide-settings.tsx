import { Button } from "../../components/ui/button";
import { Select } from "../../components/ui/select";
import type { ScenarioDraftDefinition, ScenarioField } from "./scenario-contract";
import { defaultCatalogAreas, defaultCatalogSymptoms } from "./scenario-catalog-facets";

const unknown = { value: "unknown", label: "Не знаю" };
const guideFields: ScenarioField[] = [
  { key: "catalog_area", type: "radio", label: "Где возникла проблема?", options: [...defaultCatalogAreas, unknown] },
  { key: "catalog_symptom", type: "radio", label: "Что происходит?", options: [...defaultCatalogSymptoms, unknown] },
  { key: "problem_details", type: "textarea", label: "Что ещё важно сообщить?" },
];

export function ScenarioCatalogGuideSettings({ definition, onChange }: {
  definition: ScenarioDraftDefinition;
  onChange: (value: ScenarioDraftDefinition) => void;
}) {
  const selectedKey = definition.catalog_guide_entry_key ?? "";
  const entries = (definition.entry_points ?? []).filter(entry => entry.enabled !== false && (!entry.visibility || entry.visibility === "public"));
  const selectedEntry = entries.find(entry => entry.key === selectedKey);
  const page = definition.blocks?.find(block => block.id === selectedEntry?.target_block_id);
  const form = page?.kind === "form_page" ? page : undefined;
  const missing = guideFields.filter(field => !form?.fields.some(existing => existing.key === field.key));
  const usedElsewhere = new Set((definition.blocks ?? []).flatMap(block => block.kind === "form_page" && block.id !== form?.id ? block.fields.map(field => field.key) : []));
  const canAdd = missing.filter(field => !usedElsewhere.has(field.key));
  const invalidQuestions = form?.fields.filter(field => (field.key === "catalog_area" || field.key === "catalog_symptom")
    && (![ "select", "radio" ].includes(field.type) || field.visible_when || !field.options?.length));

  return <fieldset className="space-y-2">
    <legend className="font-medium">Схема «Не знаю, в чём проблема»</legend>
    <p className="text-sm text-slate-500">Схема подбирает опубликованные услуги по ответам. Если сотрудник продолжит здесь, карта проведёт его к отправке общего обращения.</p>
    <label className="block">
      Вход в схему «Не знаю, в чём проблема»
      <Select disabled={!selectedKey && !entries.length} value={selectedKey} onChange={event => onChange({ ...definition, catalog_guide_entry_key: event.target.value || null })}>
        <option value="">Не использовать эту карту для подбора</option>
        {selectedKey && !selectedEntry && <option value={selectedKey}>Выбранный вход недоступен</option>}
        {entries.map(entry => <option key={entry.key} value={entry.key}>{entry.title}</option>)}
      </Select>
    </label>
    {!entries.length && <p className="text-sm text-slate-500">Чтобы назначить схему, добавьте на карте доступный сотрудникам вход к странице вопросов.</p>}
    {selectedEntry && !form && <p role="status" className="text-sm text-amber-800">Подключите этот вход к странице вопросов и добавьте варианты ответов для подбора.</p>}
    {form && <>
      <p className="text-sm text-slate-500">На странице «{form.title}» оставьте вопросы об области и проявлении проблемы видимыми всегда. Используйте список или выбор одного ответа. Код каждого варианта связывает ответ с метками услуг.</p>
      {missing.some(field => usedElsewhere.has(field.key)) && <p role="status" className="text-sm text-amber-800">Некоторые вопросы подбора уже находятся на других страницах карты. Первой должна быть страница с вопросами об области и проявлении проблемы.</p>}
      {!!invalidQuestions?.length && <p role="status" className="text-sm text-amber-800">Проверьте типы ответов и видимость вопросов подбора. Для каждого нужен хотя бы один вариант ответа.</p>}
      {canAdd.length > 0 && (form.fields.length + canAdd.length > 100
        ? <p role="status" className="text-sm text-amber-800">Освободите место для вопросов подбора. На странице допустимо до 100 вопросов.</p>
        : <Button variant="outline" size="sm" onClick={() => {
          const fields = [...form.fields, ...canAdd];
          const layout = form.layout === "single" && fields.length > 1 ? "group" : form.layout;
          onChange({ ...definition, blocks: definition.blocks?.map(block => block.id === form.id ? { ...form, layout, fields } : block) });
        }}>Добавить вопросы для подбора</Button>)}
    </>}
  </fieldset>;
}
