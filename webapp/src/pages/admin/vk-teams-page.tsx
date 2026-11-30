import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { RefreshCcw } from "lucide-react";

import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { PageHeading } from "../../components/ui/page-heading";
import { fetchVkTeamsDashboard } from "../../features/auth/vk-teams-login";

const activityLabels: Record<string, string> = {
  account_linked: "Привязка аккаунта", account_revoked: "Отзыв привязки", browser_login: "Вход в Helpdesk",
  delivery: "Отправка сообщения", poll: "Получение событий",
  conversation: "Обработка сценария", notification: "Уведомление об обращении",
};
const dateFormat = new Intl.DateTimeFormat("ru-RU", { dateStyle: "short", timeStyle: "short" });

function formattedDate(value?: string | null) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : dateFormat.format(date);
}

export function AdminVkTeamsPage() {
  const [accountsPage, setAccountsPage] = useState(0);
  const [activityPage, setActivityPage] = useState(0);
  const query = useQuery({
    queryKey: ["admin", "vk-teams", accountsPage, activityPage],
    queryFn: ({ signal }) => fetchVkTeamsDashboard(accountsPage, activityPage, signal),
    refetchInterval: 15_000, retry: false,
  });
  const data = query.data;
  const freshPoll = data?.last_poll_at ? Date.now() - new Date(data.last_poll_at).getTime() < 120_000 : false;

  return <section className="space-y-5">
    <PageHeading eyebrow="Администрирование" title="Бот VK Teams" description="Привязки аккаунтов, входы и ошибки бота." actions={
      <Button size="sm" variant="outline" disabled={query.isFetching} leadingIcon={<RefreshCcw className="h-4 w-4" />}
        onClick={() => void query.refetch()}>Обновить</Button>
    } />
    {query.isPending ? <p role="status">Загружаем данные бота…</p> : null}
    {query.isError ? <p role="alert" className="text-sm text-rose-700">Не удалось загрузить данные бота.</p> : null}
    {data && !data.enabled ? <p>Бот VK Teams отключён в настройках сервера.</p> : null}
    {data?.enabled ? <>
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <Badge tone={data.last_error_code ? "danger" : freshPoll ? "success" : "neutral"}>
          {data.last_error_code ? "Ошибка" : freshPoll ? "Получает события" : "Ожидает связи"}
        </Badge>
        <span>ID бота {data.bot_id}</span>
        <span>Последняя проверка {formattedDate(data.last_poll_at)}</span>
      </div>
      <Card>
        <CardHeader><CardTitle>Подключённые аккаунты</CardTitle></CardHeader>
        <CardContent className="overflow-x-auto">
          {data.accounts.length ? <table className="w-full text-left text-sm">
            <thead><tr><th className="pr-3">Логин</th><th className="pr-3">Привязка</th><th className="pr-3">Последний вход</th><th>Состояние</th></tr></thead>
            <tbody>{data.accounts.map(account => <tr className="border-t border-border" key={account.id}>
              <td className="py-2 pr-3 font-medium">{account.user_login}</td><td className="pr-3">{formattedDate(account.linked_at)}</td>
              <td className="pr-3">{formattedDate(account.last_login_at)}</td><td>{account.revoked_at ? "Отозвана" : "Активна"}</td>
            </tr>)}</tbody>
          </table> : <p>Пока никто не подключился.</p>}
          <PageControls page={accountsPage} setPage={setAccountsPage} label="Страницы аккаунтов" more={data.more_accounts} />
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Последние события</CardTitle></CardHeader>
        <CardContent className="overflow-x-auto">
          {data.activity.length ? <table className="w-full text-left text-sm">
            <thead><tr><th className="pr-3">Время</th><th className="pr-3">Действие</th><th className="pr-3">Логин</th><th>Результат</th></tr></thead>
            <tbody>{data.activity.map(event => <tr className="border-t border-border" key={event.id}>
              <td className="py-2 pr-3">{formattedDate(event.at)}</td><td className="pr-3">{activityLabels[event.action] ?? event.action}</td>
              <td className="pr-3">{event.user_login ?? "—"}</td><td>{event.error_code ?? (event.outcome === "success" ? "Успешно" : event.outcome)}</td>
            </tr>)}</tbody>
          </table> : <p>Журнал пуст.</p>}
          <PageControls page={activityPage} setPage={setActivityPage} label="Страницы журнала" more={data.more_activity} />
        </CardContent>
      </Card>
    </> : null}
  </section>;
}

function PageControls({ page, setPage, label, more }: {
  page: number; setPage: (page: number) => void; label: string; more?: boolean;
}) {
  if (!page && !more) return null;
  return <nav aria-label={label} className="mt-3 flex items-center gap-3">
    <Button size="sm" variant="outline" disabled={page === 0} onClick={() => setPage(page - 1)}>Назад</Button>
    <span className="text-sm">Страница {page + 1}</span>
    <Button size="sm" variant="outline" disabled={!more} onClick={() => setPage(page + 1)}>Далее</Button>
  </nav>;
}
