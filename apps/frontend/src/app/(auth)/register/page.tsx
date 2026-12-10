"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/providers/auth-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input } from "@/components/ui/input";
import { errorMessage } from "@/lib/hooks";

interface FormState {
  full_name: string;
  email: string;
  password: string;
  organization_name: string;
  workspace_name: string;
}

const INITIAL: FormState = {
  full_name: "",
  email: "",
  password: "",
  organization_name: "",
  workspace_name: "",
};

export default function RegisterPage() {
  const { register, status } = useAuth();
  const router = useRouter();
  const [form, setForm] = useState<FormState>(INITIAL);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (status === "authenticated") router.replace("/dashboard");
  }, [status, router]);

  const update = (key: keyof FormState) => (event: React.ChangeEvent<HTMLInputElement>) =>
    setForm((current) => ({ ...current, [key]: event.target.value }));

  const validate = (): boolean => {
    const problems: Record<string, string> = {};
    if (form.full_name.trim().length < 2) problems.full_name = "Enter your full name.";
    if (!form.email.includes("@")) problems.email = "Enter a valid email address.";
    if (form.password.length < 12) problems.password = "Use at least 12 characters.";
    if (form.organization_name.trim().length < 2)
      problems.organization_name = "Enter an organization name.";
    if (form.workspace_name.trim().length < 2)
      problems.workspace_name = "Enter a workspace name.";
    setFieldErrors(problems);
    return Object.keys(problems).length === 0;
  };

  const onSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    if (!validate()) return;
    setSubmitting(true);
    try {
      await register({
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        password: form.password,
        organization_name: form.organization_name.trim(),
        workspace_name: form.workspace_name.trim(),
      });
      router.replace("/dashboard");
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Create your organization</CardTitle>
        <CardDescription>
          You become the organization admin. Password needs 12+ characters, an uppercase
          letter, a lowercase letter and a digit.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <Field label="Full name" htmlFor="full_name" error={fieldErrors.full_name}>
            <Input id="full_name" value={form.full_name} onChange={update("full_name")} autoComplete="name" />
          </Field>
          <Field label="Work email" htmlFor="email" error={fieldErrors.email}>
            <Input id="email" type="email" value={form.email} onChange={update("email")} autoComplete="email" />
          </Field>
          <Field label="Password" htmlFor="password" error={fieldErrors.password} hint="Minimum 12 characters">
            <Input
              id="password"
              type="password"
              value={form.password}
              onChange={update("password")}
              autoComplete="new-password"
            />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Organization" htmlFor="organization_name" error={fieldErrors.organization_name}>
              <Input
                id="organization_name"
                value={form.organization_name}
                onChange={update("organization_name")}
                placeholder="Acme Knowledge"
              />
            </Field>
            <Field label="First workspace" htmlFor="workspace_name" error={fieldErrors.workspace_name}>
              <Input
                id="workspace_name"
                value={form.workspace_name}
                onChange={update("workspace_name")}
                placeholder="Policies"
              />
            </Field>
          </div>

          {error ? (
            <p role="alert" className="rounded-md border border-destructive/30 bg-destructive/5 p-2 text-xs text-destructive">
              {error}
            </p>
          ) : null}

          <Button type="submit" className="w-full" loading={submitting}>
            Create account
          </Button>
        </form>

        <p className="mt-4 text-center text-xs text-muted-foreground">
          Already registered?{" "}
          <Link href="/login" className="font-medium text-primary hover:underline">
            Sign in
          </Link>
        </p>
      </CardContent>
    </Card>
  );
}
