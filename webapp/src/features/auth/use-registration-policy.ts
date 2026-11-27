import { useSessionCapabilitiesStatus } from "./use-session-capabilities";

export function useRegistrationPolicy() {
  const policy = useSessionCapabilitiesStatus();
  return { ...policy, enabled: policy.capabilities?.self_registration_enabled === true };
}
