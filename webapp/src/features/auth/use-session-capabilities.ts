import { useEffect, useState } from "react";
import { fetchSessionCapabilities, type WebSessionCapabilities } from "./api";

type CapabilityState =
  | { status: "loading" | "error"; capabilities: null }
  | { status: "ready"; capabilities: WebSessionCapabilities };

export function useSessionCapabilitiesStatus() {
  const [state, setState] = useState<CapabilityState>({ status: "loading", capabilities: null });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    void fetchSessionCapabilities().then(
      (capabilities) => { if (active) setState({ status: "ready", capabilities }); },
      () => { if (active) setState({ status: "error", capabilities: null }); },
    );
    return () => { active = false; };
  }, [attempt]);

  function retry() {
    setState({ status: "loading", capabilities: null });
    setAttempt((current) => current + 1);
  }

  return { ...state, retry };
}

export function useSessionCapabilities(): WebSessionCapabilities | null {
  const { status, capabilities } = useSessionCapabilitiesStatus();
  if (status === "error") {
    return { self_registration_enabled: false, sso_enabled: false };
  }
  return capabilities;
}
