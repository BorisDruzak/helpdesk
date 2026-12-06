import { MailPlus } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { Button } from "../../../components/ui/button";
import { useSessionCapabilities } from "../../auth/use-session-capabilities";
import { InventoryInvitationAdmin } from "./inventory-invitation-admin";

export function InventoryInvitationsAction() {
  const [params, setParams] = useSearchParams();
  const capabilities = useSessionCapabilities();
  const open = params.get("action") === "invitation";

  function setOpen(value: boolean) {
    setParams((current) => {
      const next = new URLSearchParams(current);
      if (value) next.set("action", "invitation");
      else next.delete("action");
      return next;
    }, { replace: true });
  }

  return (
    <>
      {capabilities?.inventory_invitation_enabled ? (
        <Button size="sm" variant="outline" leadingIcon={<MailPlus className="h-4 w-4" />} onClick={() => setOpen(true)}>
          Приглашения
        </Button>
      ) : null}
      {open ? (
        <InventoryInvitationsDialog
          enabled={capabilities === null ? null : Boolean(capabilities.inventory_invitation_enabled)}
          onClose={() => setOpen(false)}
        />
      ) : null}
    </>
  );
}

function InventoryInvitationsDialog({ enabled, onClose }: { enabled: boolean | null; onClose: () => void }) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const opener = document.activeElement;
    const dialog = dialogRef.current;
    dialog?.showModal();
    return () => {
      dialog?.close();
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, []);

  return (
    <dialog
      aria-labelledby="inventory-invitations-title"
      className="m-auto max-h-[90dvh] w-[calc(100%_-_2rem)] max-w-2xl overflow-y-auto rounded-2xl border-0 bg-white p-6 shadow-xl backdrop:bg-slate-950/35"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
      ref={dialogRef}
    >
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold" id="inventory-invitations-title">Приглашения сотрудников</h2>
          <p className="mt-1 text-sm text-slate-600">Выдача и отзыв одноразовых кодов регистрации.</p>
        </div>
        <Button disabled={busy} onClick={onClose} size="sm" variant="outline">Закрыть</Button>
      </header>
      {enabled === null ? <p className="mt-4 text-sm" role="status">Проверяем доступность приглашений…</p> : null}
      {enabled === false ? <p className="mt-4 text-sm" role="status">Приглашения из инвентаризации недоступны.</p> : null}
      {enabled ? <InventoryInvitationAdmin onBusyChange={setBusy} /> : null}
    </dialog>
  );
}
