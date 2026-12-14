"use client";

import { useState } from "react";

import { useAuth } from "@/components/providers/auth-provider";
import { useToast } from "@/components/providers/toast-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Field, Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { errorMessage, useResource } from "@/lib/hooks";

export default function OrganizationPage() {
  const { api, profile, hasPermission } = useAuth();
  const { push } = useToast();
  const [workspaceName, setWorkspaceName] = useState("");
  const [creating, setCreating] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingName, setEditingName] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [archiving, setArchiving] = useState<{ id: string; name: string } | null>(null);

  const organizations = useResource(() => api.listOrganizations(), { key: "organizations" });
  const workspaces = useResource(
    () => api.listWorkspaces(profile?.organization.id),
    { key: profile?.organization.id ?? "workspaces" },
  );

  const createWorkspace = async () => {
    if (!workspaceName.trim() || !profile) return;
    setCreating(true);
    try {
      await api.createWorkspace({
        organization_id: profile.organization.id,
        name: workspaceName.trim(),
      });
      push({ title: "Workspace created", variant: "success" });
      setWorkspaceName("");
      await workspaces.reload();
    } catch (caught) {
      push({ title: "Could not create workspace", description: errorMessage(caught), variant: "error" });
    } finally {
      setCreating(false);
    }
  };

  const saveWorkspace = async (id: string) => {
    if (editingName.trim().length < 2) {
      push({ title: "Name too short", description: "Use at least 2 characters.", variant: "error" });
      return;
    }
    setBusyId(id);
    try {
      await api.updateWorkspace(id, { name: editingName.trim() });
      push({ title: "Workspace updated", variant: "success" });
      setEditingId(null);
      await workspaces.reload();
    } catch (caught) {
      push({ title: "Could not update workspace", description: errorMessage(caught), variant: "error" });
    } finally {
      setBusyId(null);
    }
  };

  const archiveWorkspace = async () => {
    if (!archiving) return;
    setBusyId(archiving.id);
    try {
      await api.archiveWorkspace(archiving.id);
      push({ title: "Workspace archived", variant: "success" });
      setArchiving(null);
      await workspaces.reload();
    } catch (caught) {
      push({ title: "Could not archive workspace", description: errorMessage(caught), variant: "error" });
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Organization"
        description="Organization details, workspaces and membership scope."
      />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Organization</CardTitle>
            <CardDescription>Current organization from your session</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Name</span>
              <span className="font-medium">{profile?.organization.name ?? "—"}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Slug</span>
              <span className="font-mono text-xs">{profile?.organization.slug ?? "—"}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Role</span>
              <Badge variant="outline">{profile?.membership.role.replace(/_/g, " ") ?? "—"}</Badge>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Organizations</CardTitle>
            <CardDescription>{organizations.data ? `${organizations.data.length} organization(s)` : "Loading"}</CardDescription>
          </CardHeader>
          <CardContent>
            {organizations.loading ? (
              <LoadingState rows={2} />
            ) : organizations.error ? (
              <ErrorState message={organizations.error} onRetry={organizations.reload} />
            ) : (
              <ul className="space-y-2">
                {organizations.data?.map((organization) => (
                  <li key={organization.id} className="flex items-center justify-between rounded-md border border-border p-3 text-sm">
                    <span className="font-medium">{organization.name}</span>
                    <span className="font-mono text-xs text-muted-foreground">{organization.slug}</span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Workspaces</CardTitle>
          <CardDescription>{workspaces.data ? `${workspaces.data.length} workspace(s)` : "Loading"}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {workspaces.loading ? (
            <LoadingState rows={3} />
          ) : workspaces.error ? (
            <ErrorState message={workspaces.error} onRetry={workspaces.reload} />
          ) : workspaces.data && workspaces.data.length === 0 ? (
            <EmptyState title="No workspaces" description="Create a workspace to organize documents." />
          ) : (
            <ul className="space-y-2">
              {workspaces.data?.map((workspace) => (
                <li key={workspace.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border p-3 text-sm">
                  {editingId === workspace.id ? (
                    <div className="flex flex-1 items-center gap-2">
                      <Input
                        aria-label={`New name for ${workspace.name}`}
                        value={editingName}
                        onChange={(event) => setEditingName(event.target.value)}
                        className="h-8 max-w-xs"
                      />
                      <Button size="sm" loading={busyId === workspace.id} onClick={() => void saveWorkspace(workspace.id)}>
                        Save
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => setEditingId(null)}>
                        Cancel
                      </Button>
                    </div>
                  ) : (
                    <div>
                      <p className="font-medium">{workspace.name}</p>
                      <p className="text-[11px] text-muted-foreground">{workspace.description ?? "No description"}</p>
                    </div>
                  )}
                  <div className="flex items-center gap-2">
                    <Badge variant="outline">{workspace.slug}</Badge>
                    {hasPermission("workspace:update") && editingId !== workspace.id ? (
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => {
                          setEditingId(workspace.id);
                          setEditingName(workspace.name);
                        }}
                      >
                        Rename
                      </Button>
                    ) : null}
                    {hasPermission("workspace:delete") && editingId !== workspace.id ? (
                      <Button
                        variant="ghost"
                        size="sm"
                        className="text-destructive"
                        onClick={() => setArchiving({ id: workspace.id, name: workspace.name })}
                      >
                        Archive
                      </Button>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
          )}

          {hasPermission("org:manage_members") ? (
            <div className="flex flex-col gap-3 border-t border-border pt-4 sm:flex-row sm:items-end">
              <div className="flex-1">
                <Field label="New workspace name" htmlFor="workspace_name">
                  <Input
                    id="workspace_name"
                    value={workspaceName}
                    onChange={(event) => setWorkspaceName(event.target.value)}
                    placeholder="Policies"
                  />
                </Field>
              </div>
              <Button loading={creating} disabled={!workspaceName.trim()} onClick={() => void createWorkspace()}>
                Create workspace
              </Button>
            </div>
          ) : null}
        </CardContent>
      </Card>

      <ConfirmDialog
        open={archiving !== null}
        title="Archive this workspace?"
        description={
          archiving
            ? `"${archiving.name}" becomes read-only for members and disappears from the workspace switcher. Documents stay in storage.`
            : undefined
        }
        confirmLabel="Archive workspace"
        destructive
        loading={busyId === archiving?.id}
        onConfirm={() => void archiveWorkspace()}
        onClose={() => setArchiving(null)}
      />
    </div>
  );
}
