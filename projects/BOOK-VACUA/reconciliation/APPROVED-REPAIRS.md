# Approved automatic repairs — initial implementation

Scope: BOOK-VACUA only. This installs execution after exact approval, not automatic invention or approval of fixes. Existing diagnostics stay read-only. No current story repair or pending Brain patch is applied by installation.

Approval: KingVacua (GitHub numeric ID 331126179) dispatches the workflow on main with repair_plan (exact JSON) and plan_sha256 (SHA-256 of its exact UTF-8 text). The authenticated dispatch is approval of that plan. Another user or rerun is rejected. The assistant should prepare the plan and digest for review; the owner must not need to reconstruct it. This connector currently exposes no workflow-dispatch tool, so installing the workflow does not imply the assistant can trigger it directly.

Plan format: version=1, project=BOOK-VACUA, base_commit=40-character main commit, changes=[{path,before_blob,after_sha256,content}]. One or two changes; allowed paths are canon/BRAIN.md and projects/BOOK-VACUA/WORKING-BIBLE.md only. No scripts, workflows, permissions or other projects. The after digest covers exact UTF-8 content. Do not put credentials in plans; GitHub stores workflow inputs. A model cannot approve its own repair.

The executor verifies hashes and the installed structural policy, creates a commit with the approved base as its only parent and updates main with force:false. A concurrent main update blocks publication, not auto-rebases it. Both document changes share one ref update. Invalid, stale, duplicate/no-op or already consumed base plans stop; renewed content needs renewed approval. Branch protections remain enforced and may block the push; no bypass token is supplied.

Initial policy is conservative: append-only Bible; preserve existing Brain patch bodies and other sections; only new OPEN/HYBRID project patches. Meaning changes, LOCKED/RETIRED transitions and migrations need a separate reviewed implementation. Passing structure does not prove semantic correctness; the owner's exact-plan approval supplies editorial authorization.

The write-capable job is restricted to owner workflow_dispatch on main, first attempt only. It runs tests before token injection, checks out trusted main code and never executes plan content. GITHUB_TOKEN is supplied only to the apply step. This is broader repository write capability constrained by code, not a cryptographically path-scoped GitHub token; protect workflow and executor changes with independent review. No protected-environment rule is configured here.

Writes use GitHub Git Data API; read-back verifies created blob contents, commit tree/parent and main revision. Failure after the ref update is potentially SAVED UNVERIFIED, never assumed rolled back. Inspect main before retrying. A failed request can leave unreachable blobs/commits. Remote calls have deadlines but no automatic retry. Reports contain status and hashes, not full plan contents or tokens. GITHUB_TOKEN-origin pushes generally do not trigger another workflow, so this executor runs validators/tests itself rather than assuming a follow-on run.

Seven local repair checks passed using reproduced installed structural rules; full live CI and publication remain unverified until deployment execution. The workflow imports the actual installed validator. No Render deployment, background daemon, autonomous repair selection or cross-session synchronization is enabled.

