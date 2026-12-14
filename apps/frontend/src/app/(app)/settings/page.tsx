"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { useAuth } from "@/components/providers/auth-provider";
import { useTheme } from "@/components/providers/theme-provider";
import { useToast } from "@/components/providers/toast-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Field, Input, Select } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { API_BASE_URL } from "@/lib/api/client";
import { formatDate, titleCase } from "@/lib/format";
import { errorMessage } from "@/lib/hooks";

export default function SettingsPage() {
  const { profile, api, logout } = useAuth();
  const { theme, setTheme } = useTheme();
  const { push } = useToast();
  const router = useRouter();
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmSignOutAll, setConfirmSignOutAll] = useState(false);
  const [signingOutAll, setSigningOutAll] = useState(false);

  const changePassword = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    if (newPassword.length < 12) {
      setError("The new password needs at least 12 characters.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("The new passwords do not match.");
      return;
    }
    setSaving(true);
    try {
      await api.changePassword(currentPassword, newPassword);
      push({
        title: "Password changed",
        description: "All other sessions were revoked. Sign in again with the new password.",
        variant: "success",
      });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      await logout();
      router.replace("/login");
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setSaving(false);
    }
  };

  if (!profile) return null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        description="Your profile, security and workspace configuration for this deployment."
      />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <div>
              <CardTitle>Profile</CardTitle>
              <CardDescription>Read-only values from the identity service</CardDescription>
            </div>
            <Badge variant={profile.user.is_verified ? "success" : "warning"}>
              {profile.user.is_verified ? "verified" : "unverified"}
            </Badge>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            <Row label="Name" value={profile.user.full_name} />
            <Row label="Email" value={profile.user.email} />
            <Row label="Role" value={titleCase(profile.membership.role)} />
            <Row label="Organization" value={profile.organization.name} />
            <Row label="Workspace" value={profile.workspace?.name ?? "—"} />
            <Row label="Member since" value={formatDate(profile.user.created_at)} />
            <Row label="Last login" value={formatDate(profile.user.last_login_at)} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Change password</CardTitle>
            <CardDescription>
              Changing the password revokes every refresh token, including this session.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={changePassword} className="space-y-3" noValidate>
              <Field label="Current password" htmlFor="current_password">
                <Input
                  id="current_password"
                  type="password"
                  value={currentPassword}
                  onChange={(event) => setCurrentPassword(event.target.value)}
                  autoComplete="current-password"
                />
              </Field>
              <Field label="New password" htmlFor="new_password" hint="Minimum 12 characters">
                <Input
                  id="new_password"
                  type="password"
                  value={newPassword}
                  onChange={(event) => setNewPassword(event.target.value)}
                  autoComplete="new-password"
                />
              </Field>
              <Field label="Confirm new password" htmlFor="confirm_password">
                <Input
                  id="confirm_password"
                  type="password"
                  value={confirmPassword}
                  onChange={(event) => setConfirmPassword(event.target.value)}
                  autoComplete="new-password"
                />
              </Field>
              {error ? (
                <p role="alert" className="text-xs text-destructive">
                  {error}
                </p>
              ) : null}
              <Button type="submit" loading={saving}>
                Update password
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Appearance</CardTitle>
            <CardDescription>Light and dark themes are stored in this browser.</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="max-w-xs">
              <Field label="Theme" htmlFor="theme">
                <Select
                  id="theme"
                  value={theme}
                  onChange={(event) => setTheme(event.target.value as "light" | "dark")}
                >
                  <option value="light">Light</option>
                  <option value="dark">Dark</option>
                </Select>
              </Field>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Deployment</CardTitle>
            <CardDescription>Where this dashboard sends requests</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            <Row label="API base URL" value={API_BASE_URL} mono />
            <Row label="Workspace id" value={profile.workspace?.id ?? "—"} mono />
            <Row label="Organization id" value={profile.organization.id} mono />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Effective permissions</CardTitle>
          <CardDescription>
            Computed from your role by the security package. {profile.permissions.length} permission(s)
            granted.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap gap-1.5">
            {profile.permissions.map((permission) => (
              <Badge key={permission} variant="outline" className="font-mono">
                {permission}
              </Badge>
            ))}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Sessions</CardTitle>
          <CardDescription>
            Signing out revokes the refresh token of this session. Access tokens expire within 15
            minutes.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            onClick={async () => {
              await logout();
              router.replace("/login");
            }}
          >
            Sign out of this device
          </Button>
          <Button variant="outline" onClick={() => setConfirmSignOutAll(true)}>
            Sign out of all devices
          </Button>
        </CardContent>
      </Card>

      <ConfirmDialog
        open={confirmSignOutAll}
        title="Sign out of all devices?"
        description="Every refresh token for your account is revoked. You must sign in again on each device."
        confirmLabel="Sign out everywhere"
        destructive
        loading={signingOutAll}
        onClose={() => setConfirmSignOutAll(false)}
        onConfirm={async () => {
          setSigningOutAll(true);
          try {
            await api.logoutAll();
            push({ title: "All sessions revoked", variant: "success" });
            await logout();
            router.replace("/login");
          } catch (caught) {
            push({ title: "Could not revoke sessions", description: errorMessage(caught), variant: "error" });
          } finally {
            setSigningOutAll(false);
            setConfirmSignOutAll(false);
          }
        }}
      />
    </div>
  );
}

function Row({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-border/60 py-1.5 last:border-0">
      <span className="text-xs text-muted-foreground">{label}</span>
      <span className={`max-w-[65%] break-all text-right text-xs ${mono ? "font-mono" : ""}`}>
        {value}
      </span>
    </div>
  );
}
