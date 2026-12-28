import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Building2, Plus, Save, SlidersHorizontal, User } from "lucide-react";
import { Button, Card, Input, Label, Select } from "@/components/ui";
import { apiClient } from "@/lib/apiClient";
import { useRegisterPageReady } from "@/registry/useRegisterPageReady";
import { useUIStore } from "@/stores/uiStore";
import type { CollegeDTO, MutualRuleType, NetworkingSettingsDTO, PaginatedResponse, ProfileDTO } from "@/types/domain";

export function SettingsPage() {
  useRegisterPageReady("/settings");
  const queryClient = useQueryClient();
  const { activeSettingsTab, setSettingsTab, openModal, showToast } = useUIStore();

  const profileQ = useQuery({
    queryKey: ["profile"],
    queryFn: async () => (await apiClient.get<ProfileDTO>("/me")).data,
  });
  const settingsQ = useQuery({
    queryKey: ["settings"],
    queryFn: async () => (await apiClient.get<NetworkingSettingsDTO>("/me/settings")).data,
  });
  const collegesQ = useQuery({
    queryKey: ["colleges"],
    queryFn: async () => (await apiClient.get<PaginatedResponse<CollegeDTO>>("/colleges?limit=100")).data,
  });

  const [fullName, setFullName] = useState("");
  const [collegeName, setCollegeName] = useState("");
  const [department, setDepartment] = useState("");
  const [gradYear, setGradYear] = useState("");
  const [linkedinUrl, setLinkedinUrl] = useState("");

  const [ruleType, setRuleType] = useState<MutualRuleType>("UNCONFIGURED");
  const [minMutual, setMinMutual] = useState("");

  // Colleges & Aliases tab form state
  const [newCollegeName, setNewCollegeName] = useState("");
  const [newShortCode, setNewShortCode] = useState("");
  const [newCity, setNewCity] = useState("");
  const [aliasInputs, setAliasInputs] = useState<Record<string, string>>({});

  useEffect(() => {
    if (profileQ.data) {
      setFullName(profileQ.data.full_name ?? "");
      setCollegeName(profileQ.data.college_name ?? "");
      setDepartment(profileQ.data.department ?? "");
      setGradYear(profileQ.data.graduation_year ? String(profileQ.data.graduation_year) : "");
      setLinkedinUrl(profileQ.data.linkedin_profile_url ?? "");
    }
  }, [profileQ.data]);

  useEffect(() => {
    if (settingsQ.data) {
      setRuleType(settingsQ.data.mutual_rule_type);
      setMinMutual(settingsQ.data.min_mutual_connections != null ? String(settingsQ.data.min_mutual_connections) : "");
    }
  }, [settingsQ.data]);

  const saveProfileMut = useMutation({
    mutationFn: async () =>
      (
        await apiClient.patch<ProfileDTO>("/me", {
          full_name: fullName.trim() || null,
          college_name: collegeName.trim(),
          department: department.trim() || null,
          graduation_year: gradYear ? Number(gradYear) : null,
          linkedin_profile_url: linkedinUrl.trim() || null,
        })
      ).data,
    onSuccess: (updated) => {
      setCollegeName(updated.college_name ?? "");
      queryClient.invalidateQueries({ queryKey: ["profile"] });
      queryClient.invalidateQueries({ queryKey: ["colleges"] });
      showToast("success", "Profile and college saved.");
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const saveSettingsMut = useMutation({
    mutationFn: async () =>
      (
        await apiClient.patch("/me/settings", {
          mutual_rule_type: ruleType,
          min_mutual_connections: ruleType === "MINIMUM_COUNT" ? Number(minMutual || 0) : null,
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["settings"] });
      showToast("success", "Mutual-connection rule saved.");
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const createCollegeMut = useMutation({
    mutationFn: async () =>
      (
        await apiClient.post<CollegeDTO>("/colleges", {
          canonical_name: newCollegeName.trim(),
          short_code: newShortCode.trim() || null,
          city: newCity.trim() || null,
        })
      ).data,
    onSuccess: () => {
      setNewCollegeName("");
      setNewShortCode("");
      setNewCity("");
      queryClient.invalidateQueries({ queryKey: ["colleges"] });
      showToast("success", "College added.");
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const addAliasMut = useMutation({
    mutationFn: async ({ collegeId, aliasName }: { collegeId: string; aliasName: string }) =>
      (
        await apiClient.post(`/colleges/${collegeId}/aliases`, {
          alias_name: aliasName.trim(),
          source: "user_approved",
        })
      ).data,
    onSuccess: (_data, vars) => {
      setAliasInputs((prev) => ({ ...prev, [vars.collegeId]: "" }));
      queryClient.invalidateQueries({ queryKey: ["colleges"] });
      showToast("success", "College alias added.");
    },
    onError: (err: Error) => showToast("error", err.message),
  });

  const colleges = collegesQ.data?.items ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Settings</h1>
          <p className="text-sm text-slate-500">
            Manage your profile, college aliases for Priority-1 matching, and mutual-connection rules.
          </p>
        </div>

        <Button variant="outline" size="sm" onClick={() => openModal("notifications-modal")}>
          <Bell className="h-3.5 w-3.5" /> Notifications
        </Button>
      </div>

      <div className="flex flex-wrap gap-2 border-b border-slate-200">
        {[
          { id: "profile", label: "Profile", icon: User },
          { id: "colleges", label: "Colleges & Aliases", icon: Building2 },
          { id: "networking", label: "Mutual-Connection Rule", icon: SlidersHorizontal },
        ].map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            onClick={() => setSettingsTab(id)}
            className={`inline-flex items-center gap-2 border-b-2 px-4 py-2.5 text-sm font-medium transition ${activeSettingsTab === id
                ? "border-blue-600 text-blue-600"
                : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
          >
            <Icon className="h-4 w-4" />
            {label}
          </button>
        ))}
      </div>

      {activeSettingsTab === "profile" && (
        <Card className="max-w-2xl p-6">
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              saveProfileMut.mutate();
            }}
          >
            <div>
              <Label>Email (verified via Supabase Auth)</Label>
              <Input value={profileQ.data?.email ?? ""} disabled />
            </div>
            <div>
              <Label>Full Name</Label>
              <Input value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Your name" />
            </div>
            <div>
              <Label>College Name (auto-creates canonical entry if new)</Label>
              <Input
                list="colleges-datalist"
                value={collegeName}
                onChange={(e) => setCollegeName(e.target.value)}
                placeholder="e.g. RV College of Engineering"
              />
              <datalist id="colleges-datalist">
                {colleges.map((c) => (
                  <option key={c.id} value={c.canonical_name} />
                ))}
              </datalist>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <Label>Department / Branch</Label>
                <Input value={department} onChange={(e) => setDepartment(e.target.value)} placeholder="e.g. ISE" />
              </div>
              <div>
                <Label>Graduation Year</Label>
                <Input type="number" value={gradYear} onChange={(e) => setGradYear(e.target.value)} placeholder="2026" />
              </div>
            </div>
            <div>
              <Label>Your LinkedIn Profile URL</Label>
              <Input
                value={linkedinUrl}
                onChange={(e) => setLinkedinUrl(e.target.value)}
                placeholder="https://www.linkedin.com/in/..."
              />
            </div>
            <Button type="submit" disabled={saveProfileMut.isPending}>
              <Save className="h-4 w-4" /> Save Profile
            </Button>
          </form>
        </Card>
      )}

      {activeSettingsTab === "colleges" && (
        <div className="space-y-5 max-w-3xl">
          <Card className="p-5">
            <h2 className="text-sm font-semibold text-slate-900">Add Canonical College</h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Add your college once, then attach abbreviations/aliases (like <code>RVCE</code> or <code>R.V. College of Engineering</code>) for accurate Priority-1 matching.
            </p>
            <form
              className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-4"
              onSubmit={(e) => {
                e.preventDefault();
                if (newCollegeName.trim()) createCollegeMut.mutate();
              }}
            >
              <div className="sm:col-span-2">
                <Label>Canonical Name</Label>
                <Input
                  required
                  value={newCollegeName}
                  onChange={(e) => setNewCollegeName(e.target.value)}
                  placeholder="RV College of Engineering"
                />
              </div>
              <div>
                <Label>Short Code</Label>
                <Input value={newShortCode} onChange={(e) => setNewShortCode(e.target.value)} placeholder="RVCE" />
              </div>
              <div>
                <Label>City</Label>
                <Input value={newCity} onChange={(e) => setNewCity(e.target.value)} placeholder="Bengaluru" />
              </div>
              <div className="sm:col-span-4">
                <Button type="submit" size="sm" disabled={createCollegeMut.isPending}>
                  <Plus className="h-3.5 w-3.5" /> Add College
                </Button>
              </div>
            </form>
          </Card>

          {colleges.length === 0 ? (
            <Card className="p-6 text-center text-xs text-slate-500">
              No colleges added yet. Add one above or type it directly in your Profile tab.
            </Card>
          ) : (
            <div className="space-y-3">
              {colleges.map((c) => (
                <Card key={c.id} className="p-5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="text-sm font-semibold text-slate-900">
                        {c.canonical_name} {c.short_code ? `(${c.short_code})` : ""}
                      </p>
                      <p className="text-[11px] text-slate-500">
                        normalized: <code>{c.normalized_name}</code> {c.city ? `• ${c.city}` : ""}
                      </p>
                    </div>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {c.aliases.length === 0 ? (
                      <span className="text-[11px] text-slate-400">No aliases yet</span>
                    ) : (
                      c.aliases.map((a) => (
                        <span
                          key={a.id}
                          className="rounded-full border border-blue-200 bg-blue-50 px-2.5 py-0.5 text-[11px] font-medium text-blue-700"
                        >
                          {a.alias_name}
                        </span>
                      ))
                    )}
                  </div>
                  <form
                    className="mt-3 flex gap-2"
                    onSubmit={(e) => {
                      e.preventDefault();
                      const val = (aliasInputs[c.id] ?? "").trim();
                      if (val) addAliasMut.mutate({ collegeId: c.id, aliasName: val });
                    }}
                  >
                    <Input
                      value={aliasInputs[c.id] ?? ""}
                      onChange={(e) => setAliasInputs((prev) => ({ ...prev, [c.id]: e.target.value }))}
                      placeholder="Add alias (e.g. RVCE, R.V. College of Engineering)"
                      className="max-w-sm"
                    />
                    <Button type="submit" variant="outline" size="sm" disabled={addAliasMut.isPending}>
                      <Plus className="h-3.5 w-3.5" /> Add Alias
                    </Button>
                  </form>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}

      {activeSettingsTab === "networking" && (
        <Card className="max-w-2xl p-6">
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              saveSettingsMut.mutate();
            }}
          >
            <div>
              <Label>Mutual-Connection Validation Rule</Label>
              <Select value={ruleType} onChange={(e) => setRuleType(e.target.value as MutualRuleType)}>
                <option value="UNCONFIGURED">UNCONFIGURED (require manual review)</option>
                <option value="AT_LEAST_ONE">AT_LEAST_ONE (must have &gt;= 1 mutual connection)</option>
                <option value="MINIMUM_COUNT">MINIMUM_COUNT (specify exact threshold N)</option>
                <option value="MANUAL_VERIFY">MANUAL_VERIFY (user verifies manually)</option>
                <option value="BYPASS_WITH_CONFIRMATION">BYPASS_WITH_CONFIRMATION</option>
              </Select>
            </div>
            {ruleType === "MINIMUM_COUNT" && (
              <div>
                <Label>Minimum Mutual Connections (N &gt;= 1)</Label>
                <Input
                  type="number"
                  min={1}
                  required
                  value={minMutual}
                  onChange={(e) => setMinMutual(e.target.value)}
                  placeholder="Enter your chosen minimum count"
                />
              </div>
            )}
            <Button type="submit" disabled={saveSettingsMut.isPending}>
              <Save className="h-4 w-4" /> Save Rule
            </Button>
          </form>
        </Card>
      )}

    </div>
  );
}
