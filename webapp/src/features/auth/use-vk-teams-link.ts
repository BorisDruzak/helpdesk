import { useQuery } from "@tanstack/react-query";
import { useSession } from "./session-provider";
import { fetchVkTeamsLink } from "./vk-teams-login";

export function useVkTeamsLink() {
  const { session } = useSession();
  return useQuery({
    queryKey: ["requester", "vk-teams-link"],
    queryFn: ({ signal }) => fetchVkTeamsLink(signal),
    enabled: session?.vk_teams_enabled === true,
    retry: false,
  });
}
