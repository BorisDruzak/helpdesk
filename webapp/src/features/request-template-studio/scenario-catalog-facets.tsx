import { useState } from "react";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Select } from "../../components/ui/select";
import type { ScenarioCatalogGuide } from "./scenario-api";
import type { ScenarioDraftDefinition } from "./scenario-contract";

type Choice = { value: string; label: string };
type Facets = Pick<ScenarioDraftDefinition, "catalog_areas" | "catalog_symptoms">;
const limit = 20;

export const defaultCatalogAreas: Choice[] = [
  { value: "computer", label: "На компьютере или в программе" },
  { value: "print_scan", label: "Принтер или сканер" },
  { value: "network", label: "Интернет, Wi-Fi или VPN" },
  { value: "online_service", label: "Сайт или рабочая система" },
  { value: "account", label: "Учётная запись или доступ" },
  { value: "communication", label: "Почта, чат или телефония" },
  { value: "signing", label: "Электронная подпись" },
  { value: "security", label: "Подозрительная активность" },
];

export const defaultCatalogSymptoms: Choice[] = [
  { value: "unavailable", label: "Не работает или пропало" },
  { value: "cannot_open", label: "Не открывается" },
  { value: "sign_in", label: "Не удаётся войти" },
  { value: "slow_unstable", label: "Медленно или с перебоями" },
  { value: "setup_request", label: "Нужно установить или настроить" },
  { value: "operation_error", label: "Ошибка при выполнении действия" },
];

function CatalogTags({ label, values = [], options, onChange }: {
  label: string;
  values?: string[];
  options: Choice[];
  onChange: (values: string[]) => void;
}) {
  const [custom, setCustom] = useState("");
  const [error, setError] = useState("");
  const remaining = options.filter(choice => choice.value !== "unknown" && !values.includes(choice.value));
  const full = values.length >= limit;

  function add(raw: string) {
    const code = raw.trim();
    if (full || !code) return;
    if (code === "unknown" || !/^[a-z0-9][a-z0-9_]{0,99}$/.test(code)) {
      setError("Укажите код варианта из схемы. Допустимы строчные латинские буквы, цифры и подчёркивания. Код unknown пропускает фильтр.");
      return;
    }
    if (values.includes(code)) {
      setError("Эта метка уже добавлена.");
      return;
    }
    onChange([...values, code]);
    setCustom("");
    setError("");
  }

  return <div className="min-w-0 space-y-2">
    <label className="block">
      {label}
      <Select value="" disabled={full || !remaining.length} onChange={event => add(event.target.value)}>
        <option value="">{full ? "Добавлено 20 меток" : "Выберите вариант"}</option>
        {remaining.map(choice => <option key={choice.value} value={choice.value}>{choice.label}</option>)}
      </Select>
    </label>
    {values.length > 0 && <ul aria-label={`Выбранные метки «${label}»`} className="flex flex-wrap gap-1">
      {values.map(code => {
        const title = options.find(choice => choice.value === code)?.label ?? code;
        return <li key={code} className="min-w-0 max-w-full">
          <Button size="sm" variant="outline" aria-label={`Убрать метку «${title}»`} title={code} className="h-auto min-h-9 max-w-full whitespace-normal text-left" onClick={() => onChange(values.filter(value => value !== code))}>
            <span className="break-all">{title}</span> <span aria-hidden="true">×</span>
          </Button>
        </li>;
      })}
    </ul>}
    {!full && <details>
      <summary className="cursor-pointer text-sm">Добавить метку по коду</summary>
      <div className="mt-2 flex flex-wrap items-end gap-2">
        <label className="block min-w-0 flex-1">
          Код метки «{label}»
          <Input maxLength={100} value={custom} aria-invalid={!!error} onChange={event => { setCustom(event.target.value); setError(""); }}
            onKeyDown={event => { if (event.key === "Enter") { event.preventDefault(); add(custom); } }} />
        </label>
        <Button size="sm" variant="outline" disabled={!custom.trim()} onClick={() => add(custom)}>Добавить</Button>
      </div>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    </details>}
  </div>;
}

export function ScenarioCatalogFacets({ facets, guide, onChange }: {
  facets: Facets;
  guide?: ScenarioCatalogGuide | null;
  onChange: (patch: Facets) => void;
}) {
  return <div className="space-y-3">
    <CatalogTags label="Область проблемы" values={facets.catalog_areas} options={guide?.areas ?? defaultCatalogAreas}
      onChange={catalog_areas => onChange({ catalog_areas })} />
    <CatalogTags label="Проявление проблемы" values={facets.catalog_symptoms} options={guide?.symptoms ?? defaultCatalogSymptoms}
      onChange={catalog_symptoms => onChange({ catalog_symptoms })} />
  </div>;
}
