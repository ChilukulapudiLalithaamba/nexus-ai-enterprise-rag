"use client";

import { useState } from "react";

import { useAuth } from "@/components/providers/auth-provider";
import { useToast } from "@/components/providers/toast-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Field, Input, Select } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import type { InvitationRead, Role } from "@/lib/api/types";
import { formatDate, titleCase } from "@/lib/format";
import { errorMessage, useResource } from "@/lib/hooks";

const ASSIGNABLE_ROLES: Role[] = ["org_admin", "workspace_admin", "member", "viewer"];

export default function TeamPage() {
  const { api, hasPermission, profile, organizationId } = useAuth();
  const { push } = useToast();
  const members = useResource(() => api.listMembers(), { key: "members" });
  const invitations = useResource(() => api.listInvitations(), { key: "invitations" });

  const canManage = hasPermission("org:manage_members");

  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [role, setRole] = useState<Role>("member");
  const [password, setPassword] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<Role>("member");
  const [inviteDays, setInviteDays] = useState(7);
  const [createdInvitation, setCreatedInvitation] = useState<InvitationRead | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [removing, setRemoving] = useState<{ userId: string; name: string } | null>(null);

  const invite = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!email.includes("@") || fullName.trim().length < 2) {
      push({ title: "Check the form", description: "Email and full name are required.", variant: "error" });
      return;
    }
    if (password && password.length < 12) {
      push({ title: "Password too short", description: "Use at least 12 characters.", variant: "error" });
      return;
    }
    setSubmitting(true);
    try {
      await api.inviteMember({
        email: email.trim(),
        full_name: fullName.trim(),
        role,
        password: password || undefined,
      });
      push({ title: "Member added", description: `${email} joined as ${titleCase(role)}.`, variant: "success" });
      setEmail("");
      setFullName("");
      setPassword("");
      setRole("member");
      await members.reload();
    } catch (caught) {
      push({ title: "Could not add member", description: errorMessage(caught), variant: "error" });
    } finally {
      setSubmitting(false);
    }
  };

  const sendInvitation = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!inviteEmail.includes("@")) {
      push({ title: "Check the form", description: "A valid email is required.", variant: "error" });
      return;
    }
    setSubmitting(true);
    try {
      const invitation = await api.createInvitation({
        organization_id: organizationId ?? undefined,
        email: inviteEmail.trim(),
        role: inviteRole,
        expires_in_days: inviteDays,
      });
      setCreatedInvitation(invitation);
      setInviteEmail("");
      push({ title: "Invitation created", description: `Valid for ${inviteDays} day(s).`, variant: "success" });
      await invitations.reload();
    } catch (caught) {
      push({ title: "Could not create invitation", description: errorMessage(caught), variant: "error" });
    } finally {
      setSubmitting(false);
    }
  };

  const revoke = async (id: string) => {
    setBusyId(id);
    try {
      await api.revokeInvitation(id);
      push({ title: "Invitation revoked", variant: "success" });
      await invitations.reload();
    } catch (caught) {
      push({ title: "Could not revoke", description: errorMessage(caught), variant: "error" });
    } finally {
      setBusyId(null);
    }
  };

  const changeRole = async (userId: string, nextRole: Role) => {
    if (!organizationId) return;
    setBusyId(userId);
    try {
      await api.updateMemberRole(organizationId, userId, nextRole);
      push({ title: "Role updated", description: `The member is now ${titleCase(nextRole)}.`, variant: "success" });
      await members.reload();
    } catch (caught) {
      push({ title: "Could not change role", description: errorMessage(caught), variant: "error" });
    } finally {
      setBusyId(null);
    }
  };

  const removeMember = async () => {
    if (!removing || !organizationId) return;
    setBusyId(removing.userId);
    try {
      await api.removeMember(organizationId, removing.userId);
      push({ title: "Member removed", description: `${removing.name} lost access and all sessions were revoked.`, variant: "success" });
      setRemoving(null);
      await members.reload();
    } catch (caught) {
      push({ title: "Could not remove member", description: errorMessage(caught), variant: "error" });
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Team"
        description="People in this organization and the role that decides what they can do."
      />

      {canManage ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Invite by email</CardTitle>
              <CardDescription>
                Creates a single-use invitation. Email delivery is not configured, so the token is shown
                here for the recipient. The token is also stored in the API response only when the
                deployment allows it.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={sendInvitation} className="grid gap-3 sm:grid-cols-2">
                <Field label="Email" htmlFor="invite_email">
                  <Input
                    id="invite_email"
                    type="email"
                    value={inviteEmail}
                    onChange={(event) => setInviteEmail(event.target.value)}
                  />
                </Field>
                <Field label="Role" htmlFor="invite_role">
                  <Select
                    id="invite_role"
                    value={inviteRole}
                    onChange={(event) => setInviteRole(event.target.value as Role)}
                  >
                    {ASSIGNABLE_ROLES.map((option) => (
                      <option key={option} value={option}>
                        {titleCase(option)}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label="Expires in (days)" htmlFor="invite_days">
                  <Input
                    id="invite_days"
                    type="number"
                    min={1}
                    max={30}
                    value={inviteDays}
                    onChange={(event) => setInviteDays(Number(event.target.value))}
                  />
                </Field>
                <div className="flex items-end">
                  <Button type="submit" loading={submitting}>
                    Create invitation
                  </Button>
                </div>
              </form>
              {createdInvitation ? (
                <div className="mt-3 rounded-md border border-border bg-muted/40 p-3 text-xs">
                  <p className="font-medium">
                    Invitation for {createdInvitation.email} ({titleCase(createdInvitation.role)})
                  </p>
                  <p className="mt-1 break-all font-mono text-[11px]">
                    {createdInvitation.token ?? "The token is not returned by this deployment. Ask the recipient to use the invitation link from email."}
                  </p>
                  <p className="mt-1 text-muted-foreground">
                    Expires {formatDate(createdInvitation.expires_at)}.
                  </p>
                </div>
              ) : null}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Add a member directly</CardTitle>
              <CardDescription>
                Set an initial password to let the member sign in immediately; otherwise the account
                stays inactive until it accepts an invitation.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={invite} className="grid gap-3 sm:grid-cols-2">
                <Field label="Email" htmlFor="member_email">
                  <Input
                    id="member_email"
                    type="email"
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                  />
                </Field>
                <Field label="Full name" htmlFor="member_name">
                  <Input
                    id="member_name"
                    value={fullName}
                    onChange={(event) => setFullName(event.target.value)}
                  />
                </Field>
                <Field label="Role" htmlFor="member_role">
                  <Select
                    id="member_role"
                    value={role}
                    onChange={(event) => setRole(event.target.value as Role)}
                  >
                    {ASSIGNABLE_ROLES.map((option) => (
                      <option key={option} value={option}>
                        {titleCase(option)}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label="Initial password (optional)" htmlFor="member_password">
                  <Input
                    id="member_password"
                    type="password"
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    placeholder="12+ characters"
                  />
                </Field>
                <div className="flex items-end">
                  <Button type="submit" loading={submitting}>
                    Add member
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        </div>
      ) : (
        <Card>
          <CardContent className="pt-5 text-xs text-muted-foreground">
            Your role ({profile ? titleCase(profile.membership.role) : "member"}) cannot manage members.
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Members</CardTitle>
          <CardDescription>{members.data ? `${members.data.length} member(s)` : "Loading"}</CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          {members.loading ? (
            <LoadingState />
          ) : members.error ? (
            <div className="p-5">
              <ErrorState message={members.error} onRetry={members.reload} />
            </div>
          ) : members.data && members.data.length === 0 ? (
            <EmptyState title="No members" description="Add your first teammate above." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-y border-border bg-muted/40 text-[11px] uppercase tracking-wide text-muted-foreground">
                  <tr>
                    <th className="px-5 py-2 font-medium">Member</th>
                    <th className="px-3 py-2 font-medium">Role</th>
                    <th className="px-3 py-2 font-medium">Status</th>
                    <th className="px-3 py-2 font-medium">Joined</th>
                    <th className="px-5 py-2 text-right font-medium">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {members.data?.map((member) => {
                    const isSelf = member.user.id === profile?.user.id;
                    return (
                      <tr key={member.membership.id} className="hover:bg-muted/30">
                        <td className="px-5 py-3">
                          <p className="font-medium">
                            {member.user.full_name}
                            {isSelf ? (
                              <span className="ml-1 text-[11px] text-muted-foreground">(you)</span>
                            ) : null}
                          </p>
                          <p className="text-[11px] text-muted-foreground">{member.user.email}</p>
                        </td>
                        <td className="px-3 py-3">
                          {canManage && !isSelf ? (
                            <Select
                              aria-label={`Role for ${member.user.email}`}
                              className="h-8 w-40 text-xs"
                              value={member.membership.role}
                              disabled={busyId === member.user.id}
                              onChange={(event) =>
                                void changeRole(member.user.id, event.target.value as Role)
                              }
                            >
                              {ASSIGNABLE_ROLES.concat(
                                member.membership.role === "super_admin"
                                  ? (["super_admin"] as Role[])
                                  : [],
                              ).map((option) => (
                                <option key={option} value={option}>
                                  {titleCase(option)}
                                </option>
                              ))}
                            </Select>
                          ) : (
                            <Badge variant="outline">{titleCase(member.membership.role)}</Badge>
                          )}
                        </td>
                        <td className="px-3 py-3">
                          <Badge variant={member.user.is_active ? "success" : "secondary"}>
                            {member.user.is_active ? "active" : "inactive"}
                          </Badge>
                        </td>
                        <td className="whitespace-nowrap px-3 py-3 text-muted-foreground">
                          {formatDate(member.membership.created_at)}
                        </td>
                        <td className="px-5 py-3 text-right">
                          {canManage && !isSelf ? (
                            <Button
                              variant="ghost"
                              size="sm"
                              className="text-destructive"
                              disabled={busyId === member.user.id}
                              onClick={() =>
                                setRemoving({ userId: member.user.id, name: member.user.full_name })
                              }
                            >
                              Remove
                            </Button>
                          ) : null}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {canManage ? (
        <Card>
          <CardHeader>
            <CardTitle>Invitations</CardTitle>
            <CardDescription>Pending invitations for this organization</CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            {invitations.loading ? (
              <LoadingState rows={2} />
            ) : invitations.error ? (
              <div className="p-5">
                <ErrorState message={invitations.error} onRetry={invitations.reload} />
              </div>
            ) : invitations.data && invitations.data.length === 0 ? (
              <EmptyState title="No invitations" description="Create an invitation above." />
            ) : (
              <ul className="divide-y divide-border">
                {invitations.data?.map((invitation) => (
                  <li key={invitation.id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 text-sm">
                    <div>
                      <p className="font-medium">{invitation.email}</p>
                      <p className="text-[11px] text-muted-foreground">
                        {titleCase(invitation.role)} · expires {formatDate(invitation.expires_at)}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge variant={invitation.status === "pending" ? "warning" : "secondary"}>
                        {invitation.status}
                      </Badge>
                      {invitation.status === "pending" ? (
                        <Button
                          variant="outline"
                          size="sm"
                          loading={busyId === invitation.id}
                          onClick={() => void revoke(invitation.id)}
                        >
                          Revoke
                        </Button>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      ) : null}

      <ConfirmDialog
        open={removing !== null}
        title="Remove this member?"
        description={
          removing
            ? `${removing.name} loses access to this organization and every session is revoked.`
            : undefined
        }
        confirmLabel="Remove member"
        destructive
        loading={busyId === removing?.userId}
        onConfirm={() => void removeMember()}
        onClose={() => setRemoving(null)}
      />
    </div>
  );
}
