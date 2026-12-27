import { createContext, useContext } from "react";

export const WorkspaceActive = createContext(true);

export function useWorkspaceActive() {
  return useContext(WorkspaceActive);
}
