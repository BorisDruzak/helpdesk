import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";

import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { Input } from "../../components/ui/input";
import { PageHeading } from "../../components/ui/page-heading";
import { Select } from "../../components/ui/select";
import { createManagementService, fetchManagementCatalog } from "../../features/management/api";

const catalogKey = ["management-service-catalog"];
const initialForm = { service_code: "", title: "", description: "" };

export function ManagementServicesPage() {
  const cache = useQueryClient();
  const [form, setForm] = useState(initialForm);
  const draftAttempt = useRef<{ key: string; requestId: string } | undefined>(undefined);
  const catalog = useQuery({ queryKey: catalogKey, queryFn: fetchManagementCatalog });
  const create = useMutation({
    mutationFn: createManagementService,
    onSuccess() {
      setForm(initialForm);
      draftAttempt.current = undefined;
      void cache.invalidateQueries({ queryKey: catalogKey });
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const key = JSON.stringify(form);
    if (draftAttempt.current?.key !== key) {
      draftAttempt.current = { key, requestId: crypto.randomUUID() };
    }
    create.mutate({ ...form, request_id: draftAttempt.current.requestId });
  }

  return (
    <section className="space-y-4">
      <PageHeading eyebrow="Руководитель" title="Услуги"
        description="Подготовьте черновик услуги для публикации администратором в Студии услуг." />
      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
        <Card>
          <CardHeader><CardTitle>Новая услуга</CardTitle></CardHeader>
          <CardContent>
            <form className="grid gap-3" onSubmit={submit}>
              <label className="grid gap-1 text-sm font-medium">
                Раздел каталога
                <Select required value={form.service_code} onChange={event => setForm({ ...form, service_code: event.target.value })}>
                  <option value="">Выберите раздел</option>
                  {catalog.data?.sections.map(section => <option key={section.code} value={section.code}>{section.title}</option>)}
                </Select>
              </label>
              <label className="grid gap-1 text-sm font-medium">
                Название услуги
                <Input required maxLength={300} value={form.title} onChange={event => setForm({ ...form, title: event.target.value })} />
              </label>
              <label className="grid gap-1 text-sm font-medium">
                Описание
                <textarea className="field-base min-h-24 w-full px-3 py-2" maxLength={2000}
                  value={form.description} onChange={event => setForm({ ...form, description: event.target.value })} />
              </label>
              <Button className="justify-self-start" type="submit"
                disabled={!form.service_code || !form.title.trim() || create.isPending || catalog.isError}>
                {create.isPending ? "Создаём черновик…" : "Создать черновик"}
              </Button>
              {create.isError ? <p role="alert" className="text-sm text-rose-700">{create.error.message}</p> : null}
              {create.isSuccess ? <p role="status" className="text-sm text-emerald-700">Черновик услуги «{create.data.title}» создан.</p> : null}
            </form>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Опубликованные услуги и мои черновики</CardTitle></CardHeader>
          <CardContent>
            {catalog.isError ? <p role="alert" className="text-rose-700">Не удалось загрузить каталог услуг.</p>
              : catalog.isPending ? <p className="text-slate-500">Загружаем услуги…</p>
              : catalog.data.services.length ? (
                <ul className="divide-y divide-border">
                  {catalog.data.services.map(service => (
                    <li className="flex flex-wrap items-start justify-between gap-2 py-3" key={service.code}>
                      <div className="min-w-0 break-words"><p className="font-medium">{service.title}</p><p className="text-sm text-slate-500">{service.section}</p></div>
                      <Badge tone={service.status === "draft" ? "warning" : "success"}>{service.status === "draft" ? "Черновик" : "Опубликована"}</Badge>
                    </li>
                  ))}
                </ul>
              ) : <p className="text-slate-500">Услуг пока нет.</p>}
          </CardContent>
        </Card>
      </div>
    </section>
  );
}
