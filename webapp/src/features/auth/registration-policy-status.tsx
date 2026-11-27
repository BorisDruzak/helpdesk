import { Button } from "../../components/ui/button";

type Props = {
  status: "loading" | "ready" | "error";
  retry: () => void;
};

export function RegistrationPolicyStatus({ status, retry }: Props) {
  if (status === "error") {
    return (
      <div className="space-y-2">
        <p role="alert">Не удалось проверить доступность регистрации.</p>
        <Button type="button" size="sm" variant="outline" onClick={retry}>
          Повторить проверку
        </Button>
      </div>
    );
  }
  return (
    <p role="status">
      {status === "loading"
        ? "Проверяем доступность регистрации…"
        : "Самостоятельная регистрация недоступна. Обратитесь к администратору."}
    </p>
  );
}
