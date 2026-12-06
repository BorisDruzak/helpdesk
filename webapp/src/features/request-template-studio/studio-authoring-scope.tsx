import { createContext, useContext } from "react";
import { fetchHelpdeskModelRegistry } from "../forms-builder/api";
import { scenarioRequest, type StudioAuthoringOptions } from "./scenario-api";

export const StudioAuthoringScope = createContext<"standard" | "manager">("standard");

export function useScopedStudioAuthoring() {
  return useContext(StudioAuthoringScope) === "manager";
}

export function fetchStudioAuthoringOptions(scoped: boolean): Promise<StudioAuthoringOptions> {
  return scoped ? scenarioRequest<StudioAuthoringOptions>("/authoring-options") : fetchHelpdeskModelRegistry();
}
