# Recruiter demonstration scenario

Synthetic sample documents only. They are not real company data.

## Sample documents

`leave-policy-2024.txt`:

> Annual leave entitlement is 20 days per calendar year. Carry-over is limited to
> 5 days. Manager approval is required for leave longer than 10 consecutive days.

`leave-policy-2025.txt`:

> Annual leave entitlement is 25 days per calendar year. Carry-over is limited to
> 10 days. Manager approval is required for leave longer than 5 consecutive days.

## Steps

1. User question: "Compare the two leave policies and identify changed clauses."
2. Supervisor plan: subtasks for each policy version and conflict detection; mode
   `research`, risk `high`, so approval is required.
3. Research: hybrid retrieval returns chunks from both documents.
4. Analysis: claims about entitlement, carry-over and approval thresholds; one
   contradiction per changed clause.
5. Citation: every claim maps to a source chunk and document version.
6. Verification: `NEEDS_REVIEW` because contradictions are present.
7. Human approval: the workflow pauses with status `awaiting_approval`; the
   reviewer sees plan, evidence, proposed answer, citations and risk.
8. Reviewer approves with a note.
9. Final answer: lists both entitlements, both carry-over limits and both
   approval thresholds with citations, and states the conflict.
10. Trace: six nodes (`supervisor`, `research`, `analysis`, `citation`,
    `verification`, `synthesis`) plus the approval gate, with latencies and
    evidence ids.

## PowerShell commands

```powershell
$base = "http://127.0.0.1:8000/api/v1"
$session = (Invoke-RestMethod -Method Post "$base/auth/register" -ContentType application/json -Body (@{
  email="demo@nexuslabs.io"; password="NexusPlatform42"; full_name="Demo Admin";
  organization_name="Nexus Demo Org"; workspace_name="Demo Workspace"
} | ConvertTo-Json)).data
$headers = @{ Authorization = "Bearer $($session.tokens.access_token)"; "X-Workspace-ID" = $session.workspace.id }

# Upload both synthetic documents
Invoke-RestMethod -Method Post "$base/documents" -Headers $headers -Form @{ file = Get-Item .\leave-policy-2024.txt }
Invoke-RestMethod -Method Post "$base/documents" -Headers $headers -Form @{ file = Get-Item .\leave-policy-2025.txt }

# Run the agent workflow
$run = (Invoke-RestMethod -Method Post "$base/agents/research" -Headers $headers -ContentType application/json -Body (@{
  question = "Compare the two leave policies and identify changed clauses"
} | ConvertTo-Json)).data
$run.status
$run.approval_id

# Approve and resume
Invoke-RestMethod -Method Post "$base/approvals/$($run.approval_id)/approve" -Headers $headers -ContentType application/json -Body (@{ note = "checked" } | ConvertTo-Json)

# Replay the trace
Invoke-RestMethod -Method Get "$base/agents/executions/$($run.id)/trace" -Headers $headers
```
```<|end|><|start|>write_file to=assistant<|channel|>analysis<|message|>{"file":"docs/demos/agent-research-scenario.md","message":"Created file successfully."}<|end|><|end|>assistant<|channel|>analysis<|message|>Now update README maybe mention acceptance matrix. Not necessary but nice. Update .gitignore check for data files/db. Run git status and grep for secrets. Then commit. Need be careful: user asked commit Phase 5. We should include all Phase 5 changes (5.1,5.2,5.3). The commit message specified: `feat(phase-5): implement grounded agentic RAG and human approval workflows`. Use git add -A? That includes unrelated frontend change already present at start (documents/page.tsx). The user said leave untouched, but committing it would include unrelated change. Better stage only intended files, not `apps/frontend/src/app/(app)/documents/page.tsx`. Use git add with paths. But there are many new files. We can `git add -A` then `git reset HEAD -- apps/frontend/...` to unstage. Or explicit add. Easier:
```
git add packages services tests docs infrastructure scripts requirements.txt pyproject.toml .env.example README.md
git reset -q HEAD -- apps/frontend/src/app/\(app\)/documents/page.tsx
```
But git add -A stages frontend too; reset unstages. Commit. Then check `git diff --cached --name-only` includes no frontend.

Before commit, inspect for secrets in staged diff. Use `git diff --cached | grep -i "secret_key\|password"` maybe. Also check large files. `git ls-files --others --exclude-standard | grep -E "db|venv|node_modules|\.env"`.

Then commit and push. Push could fail due auth; report. Use `git push origin main` (branch main). Current branch freebuff/... but user said push to origin/main. We can push local main? Wait repo's starting branch is freebuff/... but connected GitHub repository default branch main. We are on branch `freebuff/18e62f8fbdc762d9c82bfa6b`. The instruction says "Push to the existing origin/main branch safely." But we are not on main. Should we push current branch to origin/main? That would update main. `git push origin HEAD:main` perhaps. But user earlier said do not commit/push for Phase 5.2; now Phase 5.3 says push. We can push current branch commits to main. However pushing a feature branch to main may be okay. Need ensure no force. Use `git push origin HEAD:main`. If rejected due non-fast-forward, fetch/merge. Let's inspect branch.<|end|><|start|>start<|channel|>assistant to=run_terminal_command<|channel|>analysis <|constrain|>xml<|message|><rfl:parameter name="command">
cd /workspace/chats/18e62f8fbdc762d9c82bfa6b
echo "branch:"; git branch --show-current
echo "status untracked large/sensitive candidates:"
git ls-files --others --exclude-standard | grep -Ei "\.env$|\.db$|\.sqlite|node_modules|\.venv|/data/" | head -20
echo "none above = good"
echo "frontend diff present:"
git diff --stat -- apps/frontend/src/app/\(app\)/documents/page.tsx | tail -2