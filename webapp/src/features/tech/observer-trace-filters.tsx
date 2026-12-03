import { useState } from "react";

import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";

const fields = [
  { name: "source", label: "Источник" },
  { name: "eventType", label: "Тип события" },
  { name: "errorCode", label: "Код ошибки" },
  { name: "route", label: "Маршрут API" },
] as const;

export type ObserverTraceFilters = Partial<Record<(typeof fields)[number]["name"], string>>;

export function ObserverTraceFilterForm({
  values,
  onApply,
}: {
  values: ObserverTraceFilters;
  onApply: (values: ObserverTraceFilters) => void;
}) {
  const [draft, setDraft] = useState<ObserverTraceFilters>(values);
  const activeCount = Object.values(values).filter(Boolean).length;
  return (
    <details className="rounded-lg border border-border bg-white px-4 py-3">
      <summary className="cursor-pointer text-sm font-medium text-slate-700">
        Дополнительные фильтры{activeCount > 0 ? ` (${activeCount})` : ""}
      </summary>
      <form
        className="mt-4 space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          onApply(Object.fromEntries(fields.map(({ name }) => [name, draft[name]?.trim() ?? ""])));
        }}
        onReset={(event) => {
          event.preventDefault();
          setDraft({});
          onApply({});
        }}
      >
        <div className="grid gap-3 sm:grid-cols-2 2xl:grid-cols-4">
          {fields.map(({ name, label }) => (
            <label className="grid gap-1 text-sm font-medium text-slate-700" key={name}>
              {label}
              <Input
                className="w-full"
                maxLength={200}
                name={name}
                onChange={(event) => setDraft({ ...draft, [name]: event.target.value })}
                value={draft[name] ?? ""}
              />
            </label>
          ))}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" type="submit">Применить фильтры</Button>
          <Button size="sm" type="reset" variant="outline">Сбросить</Button>
        </div>
      </form>
    </details>
  );
}
