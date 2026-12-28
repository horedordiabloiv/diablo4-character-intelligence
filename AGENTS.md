# Repository instructions
Revision 1.1 • Diablo IV Character Intelligence System

## Start here
Read README.md, the applicable Issue, authorized scope and relevant tests. A short launch points to the authoritative Issue. Before execution verify the objective, authorized role and operations, scope and exclusions, exact base, required inputs, tests, acceptance criteria, deliverables and review requirements. For review confirm the exact accessible candidate and development evidence. Retrieve missing context from authorized records. Pause affected work if a material gap remains. Resolve ambiguities that affect safety, scope or correctness before proceeding. These instructions guide work. They confer no permission to publish or merge and provide no security boundary.

## Preserve the standalone application
- Prioritize character creation, import, editing, saving, retrieval, recalculation and manual comparison. The application must work without AI. Future search and optimization should reuse the same deterministic evaluation path.
- Separate Manager persistence, Builder drafts, versioned character inputs, shared engine logic, versioned mechanics definitions, class implementations and external validation. Preserve originals, revision checks and reproducible reset. Keep derived totals out of source inputs.
- Never embed a particular character, class default or patch coefficients in shared calculations. Select compatible data and explicit class capabilities. Preserve shared calculations for unsupported classes. Label missing rules and affected outputs. Never silently substitute zero, another class or another release.
- Preserve units, precision, conditions, provenance, typed dependencies and forward and reverse traces. Distinguish observed, calculated, assumed, provisional, inactive, unknown and verified results. Keep receipts independent of later edits. Test changed inputs and explain downstream holds.
- For authorized definition changes follow README.md, review mechanics.json, version the data and affected character references together and update the SHA-256 pin in builder_v11.py deliberately. Never disable the check. Examples are synthetic. Regression success cannot validate live gameplay.

## Build and test
Use Python 3.12 from the repository root. The public path requires only the standard library, a modern browser and loopback. No private inputs, accounts, extensions or external services are required.

```sh
python -m unittest -v
python builder_server_v11.py
```

Run the suite to completion and confirm successful exit and a nonzero test count. Start the server for application checks, open http://127.0.0.1:8765/ and stop with Ctrl+C. Use one local server per checkout. Use disposable local saves for tests. Do not overwrite user data. For Builder changes reproduce the README Training build comparison, reset and save-copy behavior. Exercise unsupported inputs and add focused regression tests for changed behavior. Preserve the public CI workflow and required checks.

## Work and review
- Developers may implement, diagnose, test and correct within scope. Avoid unrelated changes. Keep a recoverable checkpoint for substantial work. Report exact candidate commit or package digest, base, changed behavior, commands, test counts, failures, omissions and remaining uncertainty. Identify any uncommitted differences. A commit alone cannot identify a dirty tree.
- Independent Reviewers work separately against the exact candidate. Confirm identity, inspect the change and reproduce risk-relevant results in isolation. Leave the candidate unchanged. Report severity, reproduction steps, evidence, limitations and recommendation. Return corrections to development. Recheck changed candidates.
- Keep private saves, restricted data, original evidence, private references, credentials and unapproved binaries out of all public history, Issues, PRs, logs and artifacts. Inspect the full outgoing change and history before authorized publication. Stop affected work on uncertain rights, unsafe exposure or identity mismatch. Report safely and preserve recoverable work.
- For assignments under private project instructions, retrieve those instructions through the authorized private channel. Substantive deliverables, independent reports and corrective assignments inherit persistent private delivery and stored verification even if omitted from the prompt. Confirm assignment registration before execution. Use the approved role-specific client for controlled submission and retrieval. Bind evidence to the Issue, task, exact candidate and report revision. Verify stored identity, access and integrity. Do not count a direct upload as controlled delivery. Reconcile uncertain writes before retry. The project lead verifies required evidence separately. These controls do not establish Owner acceptance. Report missing evidence as incomplete privately. Ordinary public contributions require no private access.
- Public pushes and PRs require authority. Use the protected PR path for main. Require current passing checks, resolved threads, applicable independent verification and explicit Owner acceptance of the exact candidate before authorized integration. Changes require renewed verification and acceptance. Never bypass controls or claim unperformed tests, delivery, approval or integration.
