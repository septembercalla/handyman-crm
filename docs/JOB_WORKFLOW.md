# Job workflow patch — local review

## What changed
- Create Job defaults to inline customer name/phone/email. The contact persists with the job. It is excluded from the Customers directory unless Save to customer list is checked, or Save customer is clicked on the saved job. Existing customer selection remains available.
- Office users can queue job photos/video before creation or attach them on the saved job. Partial upload failures preserve the job and identify files to retry. Photos: JPG/PNG/WEBP, 10 MB. Videos: MP4/MOV/WEBM, 50 MB. MP4 is recommended for iPhone compatibility.
- Assigned technicians can list and open private media in the updated mobile app. Video loads on demand, uses byte ranges and releases the player on close. No bearer tokens in URLs or persisted media metadata.
- Administrator: Team > View profile > App access > enter email and a password of at least 12 characters > Create account. The linked technician signs into the mobile app with those credentials. A dispatcher can create a worker profile but cannot provision login credentials.
- Text areas grow with their content; dialogs and menus respect viewport dimensions. Long descriptions preserve line breaks and wrap links.

## Released 2026-11-21
The user explicitly approved deploying the patch and applying these migrations ("да только аккуратно"). CRM source commit 61929e8 was pushed to main. Backend deployment 58080c4d-663c-474a-9c1b-9e3272f80ee0 and frontend deployment 3a196457-0792-4b06-a42a-80f1084c80b6 both reached SUCCESS.

Railway skipped the repository preDeployCommand on this deployment. The two additive migrations below were therefore explicitly applied inside the backend container with /opt/venv/bin/python -m alembic upgrade head. Verified production revision: fc2933d4eb03 (head). Do not assume repository preDeployCommand is honored for future deployments; inspect actual Railway service configuration.

MATERIAL_RECEIPTS_ENABLED=true and JOB_MEDIA_ENABLED=true are enabled. Verified health, both capabilities, test dispatcher login, customer/task listing and both attachment list routes on an existing job. The new inline customer schema was checked using a nonexistent handyman: the request returned Handyman not found before any job/contact creation. Private R2 write/read/delete passed using a unique temporary synthetic file, removed immediately. No production jobs or customer contacts were created for deployment checks. Mobile commit 6a6bd67 still needs a new native build/TestFlight submission for installed clients.

Applied migration chain:
1. fb1822c3da02_task_receipts.py: creates private materials receipt history.
2. fc2933d4eb03_job_media_saved_customers.py: adds customers.is_saved (existing customers default to saved) and task_media with an index and restrictive task FK.

The one-off customer model requires customers.is_saved before deploying this backend, even with media flags off. Both migrations have now been applied with explicit approval.

Remaining mobile release: build and submit a new TestFlight build; installed build 5 does not contain this patch. Device checks below remain necessary.

## Synthetic acceptance walkthrough (after release)
1. Administrator creates a synthetic worker in Team, sets a known payout percentage and provisions App access on that worker profile. Use a test email and unique password. Sign in on the phone as that technician.
2. Dispatcher opens Create Job, types a synthetic one-off customer, leaves Save to customer list unchecked, assigns this worker, and adds a small synthetic image and MP4. Save once.
3. Verify the job retains contact details but Customers does not list this contact. Click Save customer on the job; verify it now appears in the directory and in Use saved customer on a second draft job.
4. On the phone refresh jobs, open the assigned job and open both attachments. Close video and reopen it. A different technician must not see this job or its files.
5. Start the job; enter a synthetic agreed price and materials amount. Choose Add later explicitly, then verify the web receipt history records this choice. After completion add a synthetic receipt photo and verify it is available to office users while the earlier deferral remains recorded.
6. Check weekly total, materials and technician earnings against the saved percentage. Example: total 500, materials 100, share 60% => technician earnings 240. Verify separately any reimbursement already supported by payroll.
7. Sign out on the phone, sign in again and verify no redirect loop. Reload the web page to confirm persistence.

Verification in this patch uses in-memory synthetic API fixtures; no real customer photos or new production accounts. iPhone camera, video codec compatibility and responsive browser appearance still need a device/manual pass.
