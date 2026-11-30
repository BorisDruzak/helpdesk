import { useQuery } from "@tanstack/react-query";
import { fetchVkTeamsLink } from "./vk-teams-login";

export function useVkTeamsLink(enabled = true) {
  return useQuery({
    queryKey: ["requester", "vk-teams-link"],
    queryFn: ({ signal }) => fetchVkTeamsLink(signal),
    enabled,
    retry: false,
  });
}
