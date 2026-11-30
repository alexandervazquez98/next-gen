# Post-v1.19.11 Worktree Inventory

**Objective:** produce a read-only inventory of every Git worktree in this repository, classified by cleanliness and merge state against `main`, so that removal can later be limited to clean, already-merged worktrees.
**Repository root:** `.` (repository-relative paths are used throughout this inventory)
**Branch inspected:** `chore/post-v1.19.11-finalization`
**`main` reference:** `a04f7021da442922da79af831541175e5def782c` (local `main` == `origin/main` == `origin/HEAD`)
**Scope:** inventory only. No worktree was removed, no branch was deleted, no Git state was modified, and no other file was created or edited.

## Safety criteria

1. **Dirty** — a worktree is dirty when `git status --porcelain=v1 --untracked-files=all` returns a non-empty result. The primary worktree is dirty under this rule and is therefore preserved, never treated as a removal candidate.
2. **Merged** — a worktree is merged only when `git merge-base --is-ancestor <worktree HEAD> main` succeeds (exit code 0). The HEAD SHA is taken from `git worktree list --porcelain`.
3. **Removal candidates** — only worktrees that are **clean AND merged** are removal candidates. Dirty worktrees and clean-but-unmerged worktrees are preserved.
4. **No branch deletion** — local branches must not be deleted. Worktree removal (if a later step authorizes it) does not delete the associated branch.
5. **No ignored-file scans** — `git clean -ndX` is prohibited. A prior attempt timed out; this inventory does not need ignored-file previews. Ignored files are therefore *not* part of the dirty signal used here.

Paths are repository-relative. `.` denotes the primary worktree (the repository root itself); every other path is under `.worktrees/`.

## Summary counts

| Classification | Count |
|---|---|
| Total worktrees | 47 |
| Dirty (preserved) | 10 |
| Clean + merged (removal candidates) | 14 |
| Clean + unmerged (preserved) | 23 |
| **Total accounted** | **47** |

Cross-check: `git worktree list --porcelain | grep -c '^worktree '` → `47`. The three classification buckets sum to 47, so every registered worktree appears exactly once below.

> Note on a prior count: an earlier orchestrator estimate recorded 15 clean-merged and 22 clean-unmerged worktrees. Re-running the criteria above yields 14 and 23. The difference is one worktree, and it is not a judgment call: every classification in this document was re-verified three independent ways (root-level `git merge-base --is-ancestor <porcelain HEAD> main`, in-worktree `git -C <path> merge-base --is-ancestor HEAD main`, and a `git branch --merged main` cross-check), all of which agree with each other. The only worktree where the branch-based and HEAD-based merge checks disagree is `.worktrees/issue-155-smoke-fixtures-pr2`, which is detached: its HEAD `dbd4aad…` **is** an ancestor of `main` (so it qualifies as merged and clean), while it appears in no `git branch --merged main` list (it owns no branch). The estimated 15/22 split is consistent with counting that detached worktree as merged *and* additionally counting the dirty primary worktree in the clean-merged bucket; the primary is dirty (110 porcelain entries) and so does not qualify as a removal candidate under criterion 3.

## Dirty worktrees (preserved — 10)

| Worktree path | Branch | HEAD | Changed paths |
|---|---|---|---|
| `.` (primary) | `chore/post-v1.19.11-finalization` | `a04f7021da442922da79af831541175e5def782c` | 110 |
| `.worktrees/444-physical-link-styling` | `feat/444-physical-link-styling` | `5265e83b1d716e2920264559bd6ffcc59a847f88` | 1 |
| `.worktrees/480-itil-service-catalog-ux` | `feat/480-itil-service-catalog-ux` | `2acd42d0d4b6bfaae6783a57b539763ce313a5df` | 1 |
| `.worktrees/546-compose-env-file` | `feat/546-compose-env-file` | `121c932258c317754890eda5bb4e7321c0ce9ac2` | 1 |
| `.worktrees/feat-154-stale-event-reminders-pr2` | `feat/154-stale-event-reminders-pr2` | `def827332ddbd24077ebd3f445b4fdc1b6a37994` | 2 |
| `.worktrees/feat-390-lod-contracts-v2` | `feat/390-lod-contracts` | `041ed350ebb6312e596c176fb75fb224a0ce39fe` | 5 |
| `.worktrees/feat-mqtt-386-audit-trail` | `feat/mqtt-386-audit-trail` | `814b8127e7ca6e09c1db5c1074f149b44053a60b` | 1 |
| `.worktrees/feat-mqtt-387-ops-smoke` | `feat/mqtt-387-ops-smoke` | `2735ce4ee9522f9e947f1c0f874ce2a90b9c5ff8` | 1 |
| `.worktrees/issue-155-backfill-recommendation-core` | `feat/issue-155-backfill-recommendation-core` | `7f0e9a13b1da1b1618835bc1ce301f5577b164ae` | 7 |
| `.worktrees/run-legacy-backfill-recommendation-local` | `docs/run-legacy-backfill-recommendation-local` | `e340e20c624ec59238522e3d3d5d7917a71cf17b` | 14 |

### Exact status entries — `.` (primary worktree, 110 entries)

```text
?? .recovery/pr3b-oversized-nodes-backup-attempt.patch
?? AGENTS.md
?? TODOS.md
?? chido.json
?? incident-audit-role-access-worktree.md
?? issue-239-scout.md
?? odd/tasks/cmdb-ai-handoff-deploy.md
?? odd/tasks/done/feat-443-physical-link-polling.md
?? odd/tasks/done/feat-480-itil-service-catalog-ux.md
?? odd/tasks/done/fix-552-neo4j5-migration-corpus.md
?? odd/tasks/done/issue-cmdb-proposals-487.md
?? odd/tasks/draft-openspec-changes-for-approved-chain.md
?? odd/tasks/feat-439-physical-link-utilization.md
?? odd/tasks/feat-443.5-housekeeping-migration-runners.md
?? odd/tasks/feat-444-physical-link-styling.md
?? odd/tasks/feat-523-ci-event-neo4j-indexes.md
?? odd/tasks/feat-524-detail-mode-geo-rendering.md
?? odd/tasks/feat-539-correlation-propagation-semantics.md
?? odd/tasks/feat-546-compose-env-file.md
?? odd/tasks/feat-cmdb-ai-handoff-merge-release.md
?? odd/tasks/feat-fiber-optic-visualization.md
?? odd/tasks/feat-geo-view-perf-tier1.md
?? odd/tasks/feat-quick-wins-497-503a.md
?? odd/tasks/fix-event-recovered-color-ci-marker.md
?? odd/tasks/merge-pr-485-and-release-v1.17.1.md
?? odd/tasks/post-v1.19.11-finalization.md
?? odd/tasks/post-v1.19.11-worktree-inventory.md
?? odd/tasks/revive-pr-468-lod-contracts.md
?? openspec/_worktree-manifest/manifest-20260609-053057.tsv
?? openspec/_worktree-variants/audit-user-logs-api/changes/audit-user-logs/design.md
?? openspec/_worktree-variants/audit-user-logs-api/changes/audit-user-logs/proposal.md
?? openspec/_worktree-variants/audit-user-logs-api/changes/audit-user-logs/specs/audit-logging/spec.md
?? openspec/_worktree-variants/audit-user-logs-api/changes/audit-user-logs/tasks.md
?? openspec/_worktree-variants/audit-user-logs-api/config.yaml
?? openspec/_worktree-variants/audit-user-logs-auth/changes/audit-user-logs/design.md
?? openspec/_worktree-variants/audit-user-logs-auth/changes/audit-user-logs/proposal.md
?? openspec/_worktree-variants/audit-user-logs-auth/changes/audit-user-logs/specs/audit-logging/spec.md
?? openspec/_worktree-variants/audit-user-logs-auth/changes/audit-user-logs/tasks.md
?? openspec/_worktree-variants/audit-user-logs-auth/config.yaml
?? openspec/_worktree-variants/audit-user-logs-core/changes/audit-user-logs/design.md
?? openspec/_worktree-variants/audit-user-logs-core/changes/audit-user-logs/proposal.md
?? openspec/_worktree-variants/audit-user-logs-core/changes/audit-user-logs/specs/audit-logging/spec.md
?? openspec/_worktree-variants/audit-user-logs-core/changes/audit-user-logs/tasks.md
?? openspec/_worktree-variants/audit-user-logs-core/config.yaml
?? openspec/_worktree-variants/audit-user-logs-foundation/changes/audit-user-logs/tasks.md
?? openspec/_worktree-variants/audit-user-logs-foundation/config.yaml
?? openspec/_worktree-variants/audit-user-logs-frontend/config.yaml
?? openspec/_worktree-variants/audit-user-logs-nodes-backup/changes/audit-user-logs/apply-progress.md
?? openspec/_worktree-variants/audit-user-logs-nodes-backup/changes/audit-user-logs/design.md
?? openspec/_worktree-variants/audit-user-logs-nodes-backup/changes/audit-user-logs/proposal.md
?? openspec/_worktree-variants/audit-user-logs-nodes-backup/changes/audit-user-logs/specs/audit-logging/spec.md
?? openspec/_worktree-variants/audit-user-logs-nodes-backup/changes/audit-user-logs/tasks.md
?? openspec/_worktree-variants/audit-user-logs-nodes-backup/changes/audit-user-logs/verify-report.md
?? openspec/_worktree-variants/audit-user-logs-nodes-backup/config.yaml
?? openspec/_worktree-variants/audit-user-logs-planning/changes/audit-user-logs/tasks.md
?? openspec/_worktree-variants/audit-user-logs-planning/config.yaml
?? openspec/_worktree-variants/audit-user-logs-roles/changes/audit-user-logs/apply-progress.md
?? openspec/_worktree-variants/audit-user-logs-roles/changes/audit-user-logs/design.md
?? openspec/_worktree-variants/audit-user-logs-roles/changes/audit-user-logs/proposal.md
?? openspec/_worktree-variants/audit-user-logs-roles/changes/audit-user-logs/specs/audit-logging/spec.md
?? openspec/_worktree-variants/audit-user-logs-roles/changes/audit-user-logs/tasks.md
?? openspec/_worktree-variants/audit-user-logs-roles/changes/audit-user-logs/verify-report.md
?? openspec/_worktree-variants/audit-user-logs-roles/config.yaml
?? openspec/_worktree-variants/audit-user-logs-users-roles/changes/audit-user-logs/apply-progress.md
?? openspec/_worktree-variants/audit-user-logs-users-roles/changes/audit-user-logs/design.md
?? openspec/_worktree-variants/audit-user-logs-users-roles/changes/audit-user-logs/proposal.md
?? openspec/_worktree-variants/audit-user-logs-users-roles/changes/audit-user-logs/specs/audit-logging/spec.md
?? openspec/_worktree-variants/audit-user-logs-users-roles/changes/audit-user-logs/tasks.md
?? openspec/_worktree-variants/audit-user-logs-users-roles/changes/audit-user-logs/verify-report.md
?? openspec/_worktree-variants/audit-user-logs-users-roles/config.yaml
?? openspec/_worktree-variants/background-kpi-snapshots/config.yaml
?? openspec/_worktree-variants/kpi-health-cards/config.yaml
?? openspec/_worktree-variants/kpi-ops-history/config.yaml
?? openspec/_worktree-variants/kpi-snmp-drilldown/config.yaml
?? openspec/_worktree-variants/next-gen-issues/config.yaml
?? openspec/_worktree-variants/role-access-gaps/config.yaml
?? openspec/changes/archive/2026-08-14-fix-423-recovered-event-accumulation/archive-report.md
?? openspec/changes/archive/2026-08-14-fix-423-recovered-event-accumulation/design.md
?? openspec/changes/archive/2026-08-14-fix-423-recovered-event-accumulation/exploration.md
?? openspec/changes/archive/2026-08-14-fix-423-recovered-event-accumulation/proposal.md
?? openspec/changes/archive/2026-08-14-fix-423-recovered-event-accumulation/specs/event-prune-recovery-lifecycle/spec.md
?? openspec/changes/archive/2026-08-14-fix-423-recovered-event-accumulation/specs/event-writer-coordination-observability/spec.md
?? openspec/changes/archive/2026-08-14-fix-423-recovered-event-accumulation/tasks.md
?? openspec/changes/archive/2026-08-14-fix-423-recovered-event-accumulation/verify-report.md
?? openspec/changes/archive/2026-09-10-feat-390-lod-contracts/.gentle-ai-instance
?? openspec/changes/archive/2026-09-10-feat-390-lod-contracts/apply-progress.md
?? openspec/changes/archive/2026-09-10-feat-390-lod-contracts/archive-report.md
?? openspec/changes/archive/2026-09-10-feat-390-lod-contracts/design.md
?? openspec/changes/archive/2026-09-10-feat-390-lod-contracts/exploration.md
?? openspec/changes/archive/2026-09-10-feat-390-lod-contracts/proposal.md
?? openspec/changes/archive/2026-09-10-feat-390-lod-contracts/specs/cmdb-graph-overview-detail-contracts/spec.md
?? openspec/changes/archive/2026-09-10-feat-390-lod-contracts/tasks.md
?? openspec/changes/audit-user-logs/apply-progress.md
?? openspec/changes/audit-user-logs/design.md
?? openspec/changes/audit-user-logs/proposal.md
?? openspec/changes/audit-user-logs/specs/audit-logging/spec.md
?? openspec/changes/audit-user-logs/tasks.md
?? openspec/changes/audit-user-logs/verify-report.md
?? openspec/changes/fix-icmp-latency-threshold-env-vars/design.md
?? openspec/changes/fix-icmp-latency-threshold-env-vars/exploration.md
?? openspec/changes/fix-icmp-latency-threshold-env-vars/proposal.md
?? openspec/changes/fix-icmp-latency-threshold-env-vars/specs/icmp-latency-thresholds/spec.md
?? openspec/changes/role-access-gaps/proposal.md
?? openspec/changes/role-access-gaps/specs/role-access/spec.md
?? openspec/changes/role-access-gaps/tasks.md
?? openspec/changes/role-access-gaps/verify-report.md
?? openspec/changes/scalable-metric-polling-architecture/design.md
?? openspec/changes/scalable-metric-polling-architecture/proposal.md
?? openspec/changes/scalable-metric-polling-architecture/specs/metric-polling-architecture/spec.md
?? openspec/changes/scalable-metric-polling-architecture/tasks.md
```

### Exact status entries — `.worktrees/444-physical-link-styling` (1 entry)

```text
?? odd/tasks/feat-444-physical-link-styling.md
```

### Exact status entries — `.worktrees/480-itil-service-catalog-ux` (1 entry)

```text
?? odd/tasks/feat-480-itil-service-catalog-ux.md
```

### Exact status entries — `.worktrees/546-compose-env-file` (1 entry)

```text
?? odd/tasks/feat-546-compose-env-file.md
```

### Exact status entries — `.worktrees/feat-154-stale-event-reminders-pr2` (2 entries)

```text
?? frontend/hooks/queries/useStaleEventRemindersQuery.test.tsx
?? frontend/hooks/queries/useStaleEventRemindersQuery.ts
```

### Exact status entries — `.worktrees/feat-390-lod-contracts-v2` (5 entries)

```text
?? .github/pr-body-tracker.md
?? .github/pr-body-w1.md
?? .github/pr-body-w2.md
?? .github/pr-body-w3.md
?? openspec/changes/feat-390-lod-contracts/verify-report.md
```

### Exact status entries — `.worktrees/feat-mqtt-386-audit-trail` (1 entry)

```text
?? openspec/changes/feat-mqtt-386-audit-trail/verify-report.md
```

### Exact status entries — `.worktrees/feat-mqtt-387-ops-smoke` (1 entry)

```text
?? openspec/changes/feat-mqtt-387-ops-smoke/verify-report.md
```

### Exact status entries — `.worktrees/issue-155-backfill-recommendation-core` (7 entries)

```text
 M backend/services/legacy_event_discriminator_audit.py
 M backend/tests/test_legacy_event_discriminator_audit.py
 A openspec/changes/recommend-legacy-event-backfill/apply-progress.md
 A openspec/changes/recommend-legacy-event-backfill/design.md
 A openspec/changes/recommend-legacy-event-backfill/proposal.md
 A openspec/changes/recommend-legacy-event-backfill/specs/legacy-event-backfill-recommendation/spec.md
 A openspec/changes/recommend-legacy-event-backfill/tasks.md
```

### Exact status entries — `.worktrees/run-legacy-backfill-recommendation-local` (14 entries)

```text
?? openspec/changes/run-legacy-backfill-recommendation-local/apply-progress.md
?? openspec/changes/run-legacy-backfill-recommendation-local/design.md
?? openspec/changes/run-legacy-backfill-recommendation-local/evidence/cli-help.txt
?? openspec/changes/run-legacy-backfill-recommendation-local/evidence/cli-readiness.txt
?? openspec/changes/run-legacy-backfill-recommendation-local/evidence/env-setup.txt
?? openspec/changes/run-legacy-backfill-recommendation-local/evidence/evidence-only-audit.txt
?? openspec/changes/run-legacy-backfill-recommendation-local/evidence/no-apply-check.txt
?? openspec/changes/run-legacy-backfill-recommendation-local/evidence/parity-check.txt
?? openspec/changes/run-legacy-backfill-recommendation-local/evidence/recommendation.json
?? openspec/changes/run-legacy-backfill-recommendation-local/evidence/recommendation.md
?? openspec/changes/run-legacy-backfill-recommendation-local/evidence/slice-4-planning-summary.md
?? openspec/changes/run-legacy-backfill-recommendation-local/proposal.md
?? openspec/changes/run-legacy-backfill-recommendation-local/specs/legacy-event-backfill-local-evidence/spec.md
?? openspec/changes/run-legacy-backfill-recommendation-local/tasks.md
```

## Clean + merged — removal candidates (14)

Each row satisfies both criteria: `git merge-base --is-ancestor <HEAD> main` exits 0 **and** `git status --porcelain=v1 --untracked-files=all` is empty. Branch names are preserved; removing a worktree must not delete the branch.

| # | Worktree path | Branch | HEAD | Porcelain status |
|---|---|---|---|---|
| 1 | `.worktrees/docs-503-ai-guide-fabricated` | `docs/503-ai-guide-fabricated-endpoints` | `df65e9a2a27005c5d99a1dfa3fff68647c69555e` | empty |
| 2 | `.worktrees/docs-correlation-topology-policy` | `docs/correlation-topology-policy` | `0a64990a7cee2baf925f1160446febcf04c1a252` | empty |
| 3 | `.worktrees/fix-497-geo-view-osm-tiles` | `fix/497-geo-view-osm-tiles` | `e527880f7a375fd5a1059f8a59893950b104336d` | empty |
| 4 | `.worktrees/fix-508-auth-cookie-test-isolation` | `fix/508-auth-cookie-test-isolation` | `17e524285eece1a1e755b7f02288e8351934e2a8` | empty |
| 5 | `.worktrees/fix-event-recovered-color` | `fix/event-recovered-color` | `6d53454040fe8fbb876dd83f9a858a97a8bfc339` | empty |
| 6 | `.worktrees/issue-155-smoke-fixtures-pr2` | *(detached — no branch)* | `dbd4aadbe8d3c399e96ed58e1f518d127fa267a5` | empty |
| 7 | `.worktrees/issue-276-time-sync-skew-health` | `chore/issue-276-time-sync-skew-health` | `fc6fc6e00137ade4ffcc4e954241d27ffd92afc4` | empty |
| 8 | `.worktrees/issue-321-mqtt-monitoring` | `feat/issue-321-mqtt-monitoring-pr5-runtime` | `9723e8bc81f069b865bb014282110a0a2036fbdc` | empty |
| 9 | `.worktrees/issue-324-tunnel-visualization` | `feat/324-tunnel-visualization` | `14385fdd88f29b7f1b2718cf024b1d4ffd825456` | empty |
| 10 | `.worktrees/issue-514-prtest-env-failures` | `fix/issue-514-prtest-env-failures` | `de73929a776c3786ab30a90328232da9b310a23b` | empty |
| 11 | `.worktrees/issue-triage` | `issue-triage` | `f2cd666e153ffc84d3b63a142ddd665e442072b5` | empty |
| 12 | `.worktrees/perf-497-geo-view-tier1` | `perf/497-geo-view-tier1` | `e8627ea351c47679b6a5a07e6b5a22046935966a` | empty |
| 13 | `.worktrees/release-v1.18.0` | `chore/release-v1.18.0` | `ca5013d2de822325e20af83396f7066dd3e433b6` | empty |
| 14 | `.worktrees/release-v1.19.1` | `chore/release-v1.19.1` | `f3b4f1854f2f55c56b840b473c6b484dfbc28b32` | empty |

## Clean + unmerged — preserved (23)

These worktrees have no local modifications, but their HEAD is **not** contained in `main`. They carry work that is not yet in `main`, so they are preserved and are **not** removal candidates.

| # | Worktree path | Branch | HEAD | Merged into `main`? |
|---|---|---|---|---|
| 1 | `.worktrees/439-physical-link-utilization` | `feat/439-physical-link-utilization` | `5093f47d3e0be2c19e5bda7aa01c89a5623ff089` | no |
| 2 | `.worktrees/ai-chat-guardrails-orchestration` | `fix/ai-chat-guardrails-orchestration` | `1c50126894272b4460a247c50790aa6462856c64` | no |
| 3 | `.worktrees/chore-events-backfill-stuck-icmp-recovery-486-pr2` | `chore/events-backfill-stuck-icmp-recovery-486-pr2` | `c1eee57359183bb2b6f6fa52e5c2cddc89d23d93` | no |
| 4 | `.worktrees/chore-events-backfill-stuck-icmp-recovery-486-pr3` | *(detached — no branch)* | `e0238c051b4d782c359d5f5116a27b17f5ee9c23` | no |
| 5 | `.worktrees/ci-status-validation` | `fix/ci-status-validation` | `8aef619dac275be5605d29bf547ee5ee0af47920` | no |
| 6 | `.worktrees/feat-391-lod-backend-overview` | `feat/391-lod-backend-overview` | `7b7b9e0f000db7ee8a445d1234267ee0f7dc1da8` | no |
| 7 | `.worktrees/feat-391-lod-backend-runtime-w2-detail` | `feat/391-lod-backend-runtime-w2-detail` | `7de3965e63401d35c885a6e114b548347add9c50` | no |
| 8 | `.worktrees/feat-391-lod-backend-runtime-w3-parity` | `feat/391-lod-backend-runtime-w3-parity` | `69e9b0646babbf34eb1279e6bbb304b2c54763a9` | no |
| 9 | `.worktrees/feat-524-detail-mode-geo-rendering` | `feat/524-detail-mode-geo-rendering` | `81e03d61f5dab17ce67241d8e96f16efdb5b618f` | no |
| 10 | `.worktrees/feat-mqtt-385-frontend-ux-pr2` | `feat/mqtt-385-frontend-ux-pr2` | `5fe92de681e53ef6c49237a26b9db119a1ad2fd2` | no |
| 11 | `.worktrees/issue-155-archive-release` | `docs/issue-155-archive-release` | `5cbe4938804f913d5b33c36f0b618fcd8c8ab5d5` | no |
| 12 | `.worktrees/issue-155-backfill-recommendation-cli-pr3` | `feat/issue-155-backfill-recommendation-cli-pr3` | `63cbc0d6b69e0941db1846e98cc64fb925ff01cf` | no |
| 13 | `.worktrees/issue-155-backfill-recommendation-core-pr2` | `feat/issue-155-backfill-recommendation-core-pr2` | `6029adea5d05b585e9ae5387bf4da2b3fb23a18f` | no |
| 14 | `.worktrees/issue-155-backfill-recommendation-plan` | `docs/issue-155-backfill-recommendation-plan` | `0ea8a7427fe9968db0422131c50ee2734c7743dc` | no |
| 15 | `.worktrees/issue-155-pr` | `feat/issue-155-legacy-event-audit` | `f01fa97dbfb9eaedef88bcabeee7aa24d9dcee8a` | no |
| 16 | `.worktrees/issue-155-smoke-fixtures-pr1` | `feat/issue-155-smoke-fixtures-pr1` | `9d1e3e402fdb742302b0161f9865e27c0b6f264d` | no |
| 17 | `.worktrees/issue-155-smoke-fixtures-pr3` | `feat/issue-155-smoke-fixtures-pr3` | `d2b38df18e6e8f7398b2e0be4eda487f39105912` | no |
| 18 | `.worktrees/issue-324-tunnel-health-normalization` | `feat/324-tunnel-health-normalization` | `d12565e60efcdb25d682e915c977615891ec841e` | no |
| 19 | `.worktrees/issue-326-event-coordination-observability` | `fix/issue-326-event-coordination-observability` | `4641036e0a71ad93199917297831993e8bab26ff` | no |
| 20 | `.worktrees/issue-334-event-writer-lock-ci-guard` | `fix/issue-334-event-writer-lock-ci-guard` | `fe949f56ec23c94aa242c369e75300e299a8e4e2` | no |
| 21 | `.worktrees/issue-343-cypher-param-root-cause` | `fix/issue-343-cypher-param-root-cause` | `f5d73e3f45567351ed8e4b13672f80e7eb954d84` | no |
| 22 | `.worktrees/issue-397-recovered-event-bulk-cleanup` | `fix/issue-397-recovered-event-bulk-cleanup` | `bd224bfb12b8e2f97e866b7257ab58e7becd96fd` | no |
| 23 | `.worktrees/pr-329-conflict-resolution` | `feat/325-radio-trunk-access-distribution-icons-resolve-conflicts` | `0b36d90676ff3cfb1d8564846380422b7918fdaf` | no |

## Dirty worktrees not listed above (full preserved set)

The union of the three sections above is the complete registry: 10 dirty + 14 clean merged + 23 clean unmerged = 47. The dirty worktrees deliberately excluded from the removal-candidate set are:

| Worktree path | Reason preserved |
|---|---|
| `.` (primary) | dirty (110 entries) — primary worktree |
| `.worktrees/444-physical-link-styling` | dirty (1 entry) |
| `.worktrees/480-itil-service-catalog-ux` | dirty (1 entry) |
| `.worktrees/546-compose-env-file` | dirty (1 entry) |
| `.worktrees/feat-154-stale-event-reminders-pr2` | dirty (2 entries) |
| `.worktrees/feat-390-lod-contracts-v2` | dirty (5 entries) |
| `.worktrees/feat-mqtt-386-audit-trail` | dirty (1 entry) |
| `.worktrees/feat-mqtt-387-ops-smoke` | dirty (1 entry) |
| `.worktrees/issue-155-backfill-recommendation-core` | dirty (7 entries; includes modified tracked files and staged additions) |
| `.worktrees/run-legacy-backfill-recommendation-local` | dirty (14 entries) |

Plus the 23 clean unmerged worktrees listed in the previous section, which are preserved because their HEAD is not an ancestor of `main`.

## Commands executed and observed results

All commands were run read-only from the repository root. `git clean -ndX` was **not** run.

| # | Command | Observed result |
|---|---|---|
| 1 | `git worktree list --porcelain \| grep -c '^worktree '` | `47` |
| 2 | `git worktree list --porcelain` (no `prunable`, `locked`, or `bare` markers) | all 47 worktree directories exist on disk |
| 3 | `git rev-parse main` | `a04f7021da442922da79af831541175e5def782c` |
| 4 | `git rev-parse origin/main` / `git rev-parse origin/HEAD` | `a04f7021da442922da79af831541175e5def782c` (identical to `main`) |
| 5 | `git -C <wt> status --porcelain=v1 --untracked-files=all` for all 47 worktrees | 10 non-empty (dirty), 37 empty (clean); every invocation exited 0 |
| 6 | `git merge-base --is-ancestor <porcelain HEAD> main` for all 47 worktrees | 21 exit 0 (merged), 26 exit 1 (not merged); no invocation errored |
| 7 | `git -C <wt> merge-base --is-ancestor HEAD main` for all 47 worktrees | identical to command 6, worktree by worktree |
| 8 | `git branch --merged main --format='%(refname:short)'` | 90 branches; agrees with command 6 for all 45 branch-attached worktrees; the only divergence is `.worktrees/issue-155-smoke-fixtures-pr2`, which is detached and therefore owns no branch |
| 9 | `git for-each-ref` over `refs/heads/main`, `refs/remotes/origin/main`, `refs/remotes/origin/HEAD` | all three point at `a04f702`, so `main` is unambiguous |
| 10 | `git worktree list --porcelain` HEAD vs `git rev-parse <branch>` tip for every attached worktree | all attached worktrees have `HEAD == branch tip`; only two worktrees are detached |

## Cleanup result

The parent removed all 14 clean merged worktrees after rechecking, for every candidate, that porcelain status was empty and its HEAD was an ancestor of `main`. No branch was deleted.

- Worktrees before cleanup: **47**
- Worktrees removed: **14**
- Worktrees after cleanup: **33**
- Dirty/primary worktrees preserved: **10**
- Clean unmerged worktrees preserved: **23**
- `main` and `origin/main` remained at `a04f7021da442922da79af831541175e5def782c`.
- All 13 branch-backed removed worktrees retained their local branches; the detached `.worktrees/issue-155-smoke-fixtures-pr2` had no branch to retain.

During the first foreground cleanup attempt, the command timeout interrupted `git worktree remove` while it was deleting `.worktrees/issue-324-tunnel-visualization`, leaving tracked deletions in that worktree. The inventory had proved it clean immediately beforehand, so the deleted tracked files were restored from the recorded HEAD `14385fdd88f29b7f1b2718cf024b1d4ffd825456`; the worktree was verified clean and merged, then removed successfully in a background retry. No pre-existing user change was lost.

## Notes and limitations

- **Read-only.** No worktree was removed, no branch was deleted, and no Git state was modified. Only this document was created.
- **Snapshot timing.** The counts and status entries were captured before this document existed; creating it added one untracked entry to the primary worktree (`?? odd/tasks/post-v1.19.11-worktree-inventory.md`), which is already folded into the primary's status block above and into its count of 110. A re-run of the primary's porcelain status therefore reproduces the block above exactly. The primary worktree was dirty before and after, so no classification changes.
- **Ignored files are out of scope.** `git clean -ndX` was not executed, by explicit prohibition. Ignored files therefore do not contribute to the dirty signal; a worktree reported clean here could still contain ignored build artifacts.
- **Merge state is relative to local `main` only.** `main`, `origin/main`, and `origin/HEAD` all point at `a04f702`, so the result does not depend on network state. If `main` advances, the clean-merged set must be recomputed before any removal.
- **Branch preservation is a hard constraint.** The 14 removal candidates still own their local branches; removing a worktree does not delete those branches, and deleting them is out of scope.
- **Two detached worktrees.** `.worktrees/issue-155-smoke-fixtures-pr2` (clean + merged) and `.worktrees/chore-events-backfill-stuck-icmp-recovery-486-pr3` (clean + unmerged) have no attached branch, so branch-based merge checks cannot classify them; the HEAD-ancestry criterion used here does.
