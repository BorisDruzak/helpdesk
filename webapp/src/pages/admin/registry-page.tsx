import { Navigate, useNavigate, useSearchParams } from "react-router-dom";

import { RegistryWorkspace } from "../../features/admin/registry/registry-workspace";

export function AdminRegistryPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const legacyTab = params.get("tab");
  if (["people", "access_groups", "password_reset", "profile_schema"].includes(legacyTab ?? "")) {
    const target = new URLSearchParams(params);
    const scopedReset = legacyTab === "password_reset" && (params.has("person") || params.has("person_id") || params.has("login"));
    target.set("tab", legacyTab === "access_groups" ? "access" : legacyTab === "people" || scopedReset ? "people" : "settings");
    if (scopedReset) target.set("card_tab", "password_reset");
    else if (legacyTab === "password_reset" || legacyTab === "profile_schema") target.set("operation_tab", legacyTab);
    return <Navigate replace to={`/app/admin/users?${target}`} />;
  }
  return <RegistryWorkspace
    initialTab={legacyTab}
    onOpenPerson={(personId, section) => {
      const target = new URLSearchParams({ person: personId });
      if (section === "profile") target.set("tab", "people");
      else target.set("card_tab", "operations");
      navigate(`/app/admin/users?${target}`);
    }}
    onOpenAccount={login => navigate(`/app/admin/users?login=${encodeURIComponent(login)}`)}
  />;
}
