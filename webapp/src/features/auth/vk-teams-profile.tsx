import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";

import { Button } from "../../components/ui/button";
import { fetchVkTeamsLink, revokeVkTeamsLink, VkTeamsLoginButton } from "./vk-teams-login";

export function VkTeamsProfile() {
  const [confirming, setConfirming] = useState(false);
  const link = useQuery({
    queryKey: ["requester", "vk-teams-link"], queryFn: ({ signal }) => fetchVkTeamsLink(signal), retry: false,
  });
  const revoke = useMutation({
    mutationFn: revokeVkTeamsLink,
    onSuccess: async () => {
      setConfirming(false);
      const result = await link.refetch();
      if (result.isError) window.location.replace("/app/login");
    },
  });
  if (!link.data?.enabled) return null;

  return <section className="surface-panel space-y-3 px-5 py-4" aria-labelledby="vk-teams-profile-title">
    <h2 className="text-lg font-semibold" id="vk-teams-profile-title">VK Teams</h2>
    {link.data.connected ? <>
      <p className="text-sm">Аккаунт подключён. Бот может создавать обращения и присылать обновления в личный чат.</p>
      {confirming ? <>
        <p className="text-sm" role="status">Бот потеряет доступ к обращениям. Сеансы Helpdesk, открытые через VK Teams, завершатся.</p>
        <div className="flex flex-wrap gap-2">
          <Button type="button" variant="outline" disabled={revoke.isPending} onClick={() => setConfirming(false)}>Отмена</Button>
          <Button type="button" disabled={revoke.isPending} onClick={() => revoke.mutate()}>Подтвердить отключение</Button>
        </div>
      </> : <Button type="button" variant="outline" onClick={() => setConfirming(true)}>Отключить VK Teams</Button>}
      {revoke.isError ? <p className="text-sm text-rose-700" role="alert">Не удалось отключить VK Teams. Повторите попытку.</p> : null}
    </> : <div className="max-w-xs"><VkTeamsLoginButton label="Подключить VK Teams" /></div>}
  </section>;
}
