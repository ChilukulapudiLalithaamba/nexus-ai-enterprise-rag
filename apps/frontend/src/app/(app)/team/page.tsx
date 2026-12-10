"use client";

import { useState } from "react";

import { useAuth } from "@/components/providers/auth-provider";
import { useToast } from "@/components/providers/toast-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import type { Role } from "@/lib/api/types";
import { formatDate, titleCase } from "@/lib/format";
import { errorMessage, useResource } from "@/lib/hooks";

const ROLES: Role[] = ["org_admin", "workspace_admin", "member", "viewer"];

export default function TeamPage() {
  const { api, hasPermission, profile } = useAuth();
  const { push } = useToast();
  const members = useResource(() => api.listMembers(), { key: "members" });
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [role, setRole] = useState<Role>("member");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const canManage = hasPermission("org:manage_members");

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

  return (
    <div className="space-y-6">
      <PageHeader
        title="Team"
        description="People in this organization and the role that decides what they can do."
      />

      {canManage ? (
        <Card>
          <CardHeader>
            <CardTitle>Add a member</CardTitle>
            <CardDescription>
              Email delivery is not configured in this foundation. Set an initial password to let the
              member sign in immediately; otherwise the account stays inactive.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={invite} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5 lg:items-end">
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
                  {ROLES.map((option) => (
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
              <Button type="submit" loading={submitting} className="lg:mb-0">
                Add member
              </Button>
            </form>
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardContent className="pt-5 text-xs text-muted-foreground">
            Your role ({profile ? titleCase(profile.membership.role) : "member"}) cannot add members.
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
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {members.data?.map((member) => (
                    <tr key={member.membership.id} className="hover:bg-muted/30">
                      <td className="px-5 py-3">
                        <p className="font-medium">
                          {member.user.full_name}
                          {member.user.id === profile?.user.id ? (
                            <span className="ml-1 text-[11px] text-muted-foreground">(you)</span>
                          ) : null}
                        </p>
                        <p className="text-[11px] text-muted-foreground">{member.user.email}</p>
                      </td>
                      <td className="px-3 py-3">
                        <Badge variant="outline">{titleCase(member.membership.role)}</Badge>
                      </td>
                      <td className="px-3 py-3">
                        <Badge variant={member.user.is_active ? "success" : "secondary"}>
                          {member.user.is_active ? "active" : "inactive"}
                        </Badge>
                      </td>
                      <td className="whitespace-nowrap px-3 py-3 text-muted-foreground">
                        {formatDate(member.membership.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
