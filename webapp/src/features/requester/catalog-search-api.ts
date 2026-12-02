export type CatalogSearchResult = {
  title: string;
  description: string;
  category: string;
  offering_full_code: string;
  offering_title?: string;
  entry_point_key: string | null;
  help_mode: "guided" | "request";
  match_reason: string;
  result_kind?: "service" | "problem";
};

export type CatalogSearchResponse = {
  results: CatalogSearchResult[];
  suggestions: string[];
  corrected_query: string | null;
};

export async function searchRequesterCatalog(query: string, area: string, symptom: string, signal: AbortSignal): Promise<CatalogSearchResponse> {
  const parameters = new URLSearchParams();
  if (query) parameters.set("q", query);
  if (area) parameters.set("area", area);
  if (symptom) parameters.set("symptom", symptom);
  const response = await fetch(`/api/service-catalog/current?${parameters}`, {
    credentials: "same-origin", signal,
  });
  if (!response.ok) throw new Error("Не удалось выполнить поиск");
  const payload = await response.json() as { status: string; search?: CatalogSearchResponse };
  if (payload.status !== "ok" || !payload.search) throw new Error("Не удалось выполнить поиск");
  return payload.search;
}
