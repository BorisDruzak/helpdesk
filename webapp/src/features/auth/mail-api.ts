
export async function mailRequest<T = unknown>(path: string, data?: object): Promise<T> {
  const response = await fetch(path, {
    credentials: "same-origin", cache: "no-store", referrerPolicy: "no-referrer",
    ...(data ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) } : {}),
  });
  const result = await response.json().catch(() => null);
  if (!response.ok || result === null) {
    throw new Error(typeof result?.error === "string" ? result.error : "Почта временно недоступна.");
  }
  return result as T;
}
