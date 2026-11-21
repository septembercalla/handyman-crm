# Material receipts — review and release notes

Implemented locally in the mobile app and shared CRM source.

- Positive materials costs require a photo or an explicit Add later selection in the new mobile form. Cancelling the picker does not silently count as refusal.
- Costs, receipt metadata and explicit deferral are committed together by POST /api/v1/mobile/tasks/{id}/costs-with-receipt. Failed uploads do not change costs. A database failure cleans the private object up.
- Append-only receipt history includes technician identity, time and the materials amount at the time of the decision. Attaching later preserves the original deferral.
- POST /api/v1/mobile/tasks/{id}/receipts accepts a later photo from the assigned technician, including after job completion. It cannot change job status, prices or payout percentage. Revision checks prevent stale-device writes.
- GET /api/v1/mobile/tasks/{id}/receipts returns status/history for authorized mobile users; only assigned technicians can access their jobs.
- Office GET /api/v1/tasks/{id}/receipts and /{receipt_id}/content are authenticated. The task detail page shows the explicit add-later history and a private Open receipt link.
- JPG, PNG, WEBP only; signature/type validation and a 10 MB cap reuse existing photo validation. Object storage keys are not returned in metadata; file content uses private/no-store and nosniff headers.
- Receipt-bearing jobs cannot be permanently deleted through the existing task delete action; no file deletion endpoint is introduced.
- The old JSON costs/materials endpoints remain compatible with existing installed clients. They do not gain mandatory receipt fields; the new flow uses the atomic multipart endpoint.
- No new native dependency. Existing Expo Go image picker handles camera/library selection. Mock mode persists the same choice/history locally, and never claims to upload a private server file.

## Production status — applied 2026-11-21

The user explicitly approved deployment and both additive migrations. Production revision is fc2933d4eb03, including this receipt migration; MATERIAL_RECEIPTS_ENABLED=true. See JOB_WORKFLOW.md for deployment verification and the remaining mobile TestFlight release. The following gate documents the original release procedure.

Migration file: backend/alembic/versions/fb1822c3da02_task_receipts.py.
It creates one task_receipts table and its index/constraints in the EXISTING CRM database. No data migration, change to existing financial columns, new database or enum alteration.

MATERIAL_RECEIPTS_ENABLED defaults to false. Only turn it on AFTER the table is present and private storage is configured. With the gate off, endpoints return 503 without querying the new table. Existing routes keep working.

IMPORTANT: backend/railway.json runs `alembic upgrade head` as preDeployCommand. Pushing this migration to main can therefore run it in production. The user previously explicitly said "Do not run database migrations"; do not push/release this patch until the user approves this specific additive migration. No production database changes were performed during implementation.

Release sequence after approval:
1. Publish backend/frontend patch; Railway applies the additive migration through its normal deployment.
2. Enable MATERIAL_RECEIPTS_ENABLED=true for the backend after verifying storage/configuration and schema availability. Check public /mobile/capabilities advertises receipts.
3. Use synthetic jobs for post-release checks; no real customer photos for testing.
4. Build and submit a NEW iOS/TestFlight version from mobile. Existing build 5 will not acquire this code automatically.

Verification: mobile typecheck/lint/tests, backend synthetic tests including late upload, cross-worker access, private office download, stale revision and storage/DB failure, web production build, iOS Hermes export. Physical iPhone camera/upload validation remains a TestFlight check. Browser UI verification was blocked by a browser-webview attach timeout in this session.
