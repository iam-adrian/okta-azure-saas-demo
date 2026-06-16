# Troubleshooting guide

Covers common failure scenarios across the identity stack — Okta, Entra ID, SCIM provisioning, SaaS SSO, and scripting. Organised by difficulty. Each scenario includes symptoms, diagnosis steps, and resolution.

---

## Easy — configuration mistakes and first-time setup errors

---

### E1 · SAML assertion fails: "400 Bad Request" on login redirect

**Symptom:** User clicks an app tile in Okta, browser redirects to the SP, then immediately returns a 400 or "SAML configuration error" page.

**Likely cause:** ACS URL or Entity ID mismatch between Okta and the service provider.

**Diagnosis:**
1. In Okta Admin → Applications → [App] → Sign On tab → View SAML Setup Instructions. Note the SSO URL and Entity ID.
2. Compare with what's configured in the SP's SSO settings.
3. Use a browser SAML tracer extension (SAML-tracer for Firefox/Chrome) to inspect the raw assertion — check `Destination` and `Issuer` fields.

**Resolution:**
- Copy the ACS URL and Entity ID from the SP's metadata exactly — no trailing slash differences.
- Ensure the SP's metadata URL is loaded into Okta, not typed manually.
- If using SP-initiated SSO, verify the SP's relay state is correctly configured.

**Reference:** [Okta SAML troubleshooting](https://help.okta.com/en-us/content/topics/apps/apps-saml-troubleshoot.htm)

---

### E2 · Okta SCIM provisioning: user not created in target app

**Symptom:** User assigned to app in Okta, but no account appears in Jira / Confluence / GitHub.

**Likely cause:** SCIM API integration not enabled, or API token expired.

**Diagnosis:**
1. Okta Admin → Applications → [App] → Provisioning tab → check "API Integration" is enabled and shows a green status.
2. Click "Test API Credentials" — if it fails, the token is invalid or the SCIM endpoint URL is wrong.
3. Check the provisioning log: Applications → [App] → Provisioning → Import / Push tabs for error detail.

**Resolution:**
- Re-generate the API token in the target app and update it in Okta.
- Confirm the SCIM base URL matches exactly — for Atlassian it's typically `https://api.atlassian.com/scim/directory/{directoryId}`.
- Verify the user has the required attributes mapped (email is usually mandatory).

---

### E3 · Conditional Access blocks all admin access after policy creation

**Symptom:** Created a CA policy requiring MFA, now locked out of the Entra ID admin portal.

**Prevention (do this first):** Always exclude at least one break-glass admin account from every CA policy before enabling it. Use "Report-only" mode first and review sign-in logs.

**Recovery:**
1. If you have another admin account not covered by the policy — use it to disable the policy.
2. If fully locked out: open an Azure support ticket via the billing portal (accessible without Entra ID auth) or use the Azure CLI with a service principal that has emergency credentials stored separately.
3. After recovery, scope the policy to a test group first, verify, then expand.

**Reference:** [Plan CA deployment — Microsoft Learn](https://learn.microsoft.com/en-us/entra/identity/conditional-access/plan-conditional-access)

---

### E4 · Python script fails: `401 Unauthorized` against Okta API

**Symptom:** Script runs, immediately returns `401 Unauthorized`.

**Diagnosis:**
```bash
# Test the token manually
curl -H "Authorization: SSWS $OKTA_TOKEN" \
     -H "Accept: application/json" \
     "$OKTA_DOMAIN/api/v1/users?limit=1"
```

**Likely causes and fixes:**
- Token not loaded from `.env` — add `from dotenv import load_dotenv; load_dotenv()` at the top of the script.
- Token has been revoked — regenerate in Okta Admin → Security → API → Tokens.
- `OKTA_DOMAIN` missing the `https://` prefix — must be `https://dev-xxx.okta.com`, not `dev-xxx.okta.com`.

---

### E5 · PowerShell: `Connect-MgGraph` succeeds but `Get-MgUser` returns empty

**Symptom:** Connection works, but all cmdlets return no results.

**Likely cause:** Insufficient scopes requested at connection time.

**Fix:**
```powershell
# Disconnect and reconnect with the correct scopes
Disconnect-MgGraph
Connect-MgGraph -Scopes "User.Read.All","Group.Read.All","AuditLog.Read.All"
```

If you've already consented to fewer scopes in the tenant, you may need to revoke consent in Entra ID → Enterprise Applications → Microsoft Graph PowerShell → Permissions, then reconnect.

---

## Medium — federation and provisioning issues

---

### M1 · OIDC federation: "User not found in Okta" after Entra ID login

**Symptom:** User authenticates to Entra ID successfully, but Okta returns "User not found" or redirects to an error page.

**Cause:** Okta can't match the incoming OIDC claim to an existing Okta user profile. The `sub` claim or email from Entra ID doesn't match any Okta user's login or email attribute.

**Diagnosis:**
1. Okta Admin → Reports → System Log → filter for `user.authentication.auth_via_inbound_idp` events.
2. Expand the event — look at `debugContext.debugData.requestedProvider` and the claim values received.
3. Compare with the actual user's Okta profile: Users → [User] → Profile tab.

**Resolution:**
- In Okta, go to Security → Identity Providers → [Entra ID entry] → Edit. Under "IdP username", ensure the mapping expression matches your Entra ID claim. Common fix: change from `idpuser.externalId` to `idpuser.email`.
- If using JIT provisioning, verify the profile mapping is configured: Identity Providers → [Entra ID] → Mappings.
- If not using JIT, the user must pre-exist in Okta with a matching email.

---

### M2 · SCIM provisioning partial failure: some users created, some not

**Symptom:** Bulk assignment of an Okta group to an app — 80% of users provisioned, 20% show "Error" in the provisioning log.

**Diagnosis:**
1. Okta Admin → Applications → [App] → Provisioning → Push Groups or Users tab.
2. Find the failed users — expand each error. Common error codes:
   - `409 Conflict` — user already exists in the target with a different identifier.
   - `422 Unprocessable Entity` — required attribute missing or invalid format.
   - `403 Forbidden` — SCIM token lacks permission to create in that org/directory.

**Resolution by error type:**
- **409:** In Okta, use "Link User" instead of "Create User" to match the existing account.
- **422:** Check attribute mapping — often `userName` format doesn't match what the SP expects (e.g., SP expects UPN format `user@domain.com`, but Okta is sending just `username`).
- **403:** Re-check the SCIM API token scope — for Atlassian it needs `write:user-configuration:confluence`.

---

### M3 · Okta sign-on policy: MFA prompt not appearing for specific app

**Symptom:** MFA policy is set, but users access a specific app without being challenged.

**Cause:** App-level authentication policy overrides the global policy, or the user's session is being re-used from another app that already satisfied MFA.

**Diagnosis:**
1. Okta Admin → Applications → [App] → Sign On tab → Scroll to "Sign On Policy". A per-app policy here overrides the global one.
2. Check if the user already has an MFA-satisfied session from another app in the same browser.
3. System Log → search for `policy.evaluate_sign_on` events for the affected user.

**Resolution:**
- Set the per-app sign-on policy explicitly to require MFA, don't rely on the global policy inheritance.
- To force re-authentication even with an active session: set "Re-authentication frequency" in the app's sign-on policy to "Every sign-in" or a time window.

---

### M4 · GitHub SAML: users can log in but team membership not synced

**Symptom:** SAML SSO works, users can authenticate — but GitHub team assignments are wrong or empty.

**Cause:** SCIM provisioning is not enabled, or Okta groups are not configured for group push.

**Diagnosis:**
1. In Okta → [GitHub app] → Provisioning tab → confirm "Push Groups" is active.
2. In the app → Push Groups tab — verify your Okta groups appear and show status "Active".
3. In GitHub org → Settings → SAML SSO → confirm "Require SAML SSO" is not blocking SCIM API access.

**Resolution:**
- Add the Okta group to "Push Groups" in the app.
- In GitHub, go to Your org → Teams → verify the team name matches the Okta group name exactly (case-sensitive).
- Re-push groups manually: Push Groups tab → Force Sync.

**Reference:** [GitHub SCIM + Okta](https://docs.github.com/en/enterprise-cloud@latest/admin/managing-iam/provisioning-user-accounts-with-scim/configuring-scim-provisioning-with-okta)

---

### M5 · Datadog not receiving Okta system log events

**Symptom:** Okta integration is configured in Datadog, but no Okta events appear in Log Management.

**Diagnosis:**
1. In Datadog → Integrations → Okta tile → check the API key or OAuth credentials are valid.
2. In Okta Admin → Security → API → Tokens — confirm the token used by Datadog is still active (tokens expire if unused).
3. Check Datadog's integration status: use the Datadog API to test log ingestion directly.

**Resolution:**
- Rotate the Okta API token and update it in the Datadog Okta tile.
- If using OAuth (the newer method): In Okta → Applications → API Services Integrations → Datadog → verify the client credentials are current.
- Verify Okta events are actually being generated: Okta System Log → confirm events exist for the time window you're checking in Datadog.

**Reference:** [Datadog Okta integration](https://docs.datadoghq.com/integrations/okta/)

---

### M6 · Jira REST API pagination: script only returns first 50 issues

**Symptom:** JQL query returns 1,000+ issues in the Jira UI, but the Python script only retrieves 50.

**Cause:** Jira REST API paginates at `maxResults` (default 50, max 100). Must paginate using `startAt`.

**Fix:**
```python
def get_all_issues(jql, fields="summary,status,assignee,priority"):
    all_issues = []
    start_at = 0
    page_size = 100
    while True:
        r = requests.get(
            f"{JIRA_URL}/rest/api/3/search",
            auth=(JIRA_EMAIL, JIRA_TOKEN),
            params={"jql": jql, "startAt": start_at,
                    "maxResults": page_size, "fields": fields}
        )
        r.raise_for_status()
        data = r.json()
        all_issues.extend(data["issues"])
        if start_at + page_size >= data["total"]:
            break
        start_at += page_size
    return all_issues
```

---

## Advanced — architectural and security scenarios

---

### A1 · Okta pagination silently drops users in large tenants

**Symptom:** Script claims to have processed all users, but the count is lower than the Okta admin dashboard shows. No errors thrown.

**Cause:** Okta's Users API uses cursor-based pagination via the `Link` response header, not `startAt`. If you're using `offset`-style pagination or ignoring the `Link` header, you silently stop at the first page.

**Correct pattern:**
```python
url = f"{OKTA_DOMAIN}/api/v1/users?filter=status+eq+%22ACTIVE%22&limit=200"
all_users = []

while url:
    r = requests.get(url, headers=headers)
    r.raise_for_status()
    all_users.extend(r.json())

    # Parse the Link header for the next page cursor
    url = None
    link_header = r.headers.get("Link", "")
    for part in link_header.split(","):
        if 'rel="next"' in part:
            url = part.strip().split(";")[0].strip().strip("<>")
```

**Why it matters:** In a 10,000+ user tenant, offset pagination breaks silently past a certain page. Cursor-based pagination is the only reliable method for large result sets.

**Reference:** [Okta API paging](https://developer.okta.com/docs/reference/core-okta-api/#pagination)

---

### A2 · SAML clock skew: intermittent authentication failures ("assertion expired")

**Symptom:** SSO works most of the time but fails intermittently for some users with a "SAML assertion has expired" or "NotOnOrAfter" error. Reloading fixes it temporarily.

**Cause:** SAML assertions have a validity window (typically 5 minutes). If the SP's system clock is out of sync with the IdP's clock by more than that window, assertions are rejected. Intermittent because it depends on when exactly in the window the assertion is validated.

**Diagnosis:**
1. Use SAML-tracer to capture a failing assertion. Look at the `<Conditions NotBefore="..." NotOnOrAfter="...">` element.
2. Compare those timestamps with the current time on the SP server.
3. A difference of more than 2–3 minutes indicates clock skew.

**Resolution:**
- On the SP server, verify NTP is configured and syncing: `timedatectl status` (Linux) or `w32tm /query /status` (Windows).
- In the Okta app settings, some SPs allow you to extend the assertion validity window — check the SP's documentation.
- As a temporary measure, increase the clock skew tolerance in the SP's SSO configuration if it exposes that setting.

---

### A3 · Conditional Access: legacy auth bypass via SMTP/IMAP protocols

**Symptom:** CA policy blocks legacy auth, but audit logs still show successful sign-ins using BasicAuth from mail clients. Policy appears to be not working.

**Cause:** CA policies targeting "All cloud apps" may not cover Exchange ActiveSync or SMTP AUTH, which use separate authentication paths. Some legacy mail clients bypass modern auth entirely.

**Diagnosis:**
1. Entra ID → Sign-in logs → filter by "Client app" column. Look for "Exchange ActiveSync", "SMTP", "IMAP", "POP3" entries with successful sign-ins after your policy was enabled.
2. Check if the CA policy explicitly includes "Exchange ActiveSync clients" under "Client apps" condition.

**Resolution:**
- In the CA policy → Conditions → Client apps → ensure "Exchange ActiveSync clients" and "Other clients" are both checked, not just "Browser" and "Mobile apps and desktop clients".
- Separately, disable SMTP AUTH at the tenant level in Exchange admin: `Set-TransportConfig -SmtpClientAuthenticationDisabled $true` — this is more reliable than CA for this protocol.
- Use Entra ID's Authentication Methods policy to block legacy auth at the directory level as a belt-and-suspenders control.

**Reference:** [Block legacy authentication — Microsoft Learn](https://learn.microsoft.com/en-us/entra/identity/conditional-access/block-legacy-authentication)

---

### A4 · Federated identity loop: Okta and Entra ID bouncing the authentication request

**Symptom:** User clicks an app, gets redirected between Okta and Entra ID repeatedly until the browser shows "too many redirects" or a loop error.

**Cause:** Routing rules in Okta are misconfigured to send all users to Entra ID, including users who originated from Entra ID. Creates a circular authentication dependency.

**Diagnosis:**
1. Okta Admin → Security → Identity Providers → Routing Rules. Check the order and conditions.
2. A rule like "All users → Entra ID" with no domain restriction will catch federated users returning from Entra ID.
3. Capture the redirect chain in browser DevTools → Network tab to confirm the loop.

**Resolution:**
- Scope the routing rule to a specific domain: "If user's email domain is `@yourcompany.com` → route to Entra ID". This excludes users already authenticated via another path.
- Add an explicit "IDP-authenticated" exception rule above the catch-all rule, or restrict the rule to "unauthenticated users only".
- Test with a private/incognito window after each routing rule change.

---

### A5 · SCIM race condition: user deprovisioned and reprovisioned loses group memberships

**Symptom:** A user was offboarded (deprovisioned via SCIM), then rejoined the company and was re-provisioned. Their Jira / GitHub access is restored but specific group/team memberships are missing.

**Cause:** SCIM deprovisioning suspends or deletes the account. On re-provisioning, Okta creates a new SCIM user object. The SP may create a new internal user record rather than reactivating the old one, losing historical group associations.

**Diagnosis:**
1. In the target app (e.g. Atlassian), check if the returning user has a new internal user ID vs. the original.
2. In Okta provisioning log, look for "Create" vs "Reactivate" events on the second provisioning.

**Resolution:**
- In Okta app settings → Provisioning → "Deprovisioning" tab: prefer "Suspend" over "Delete/Deactivate" for offboarding. Suspended accounts can be reactivated in place, preserving the SP's internal user record and group memberships.
- If deletion already occurred: in the SP, locate the old (deleted) user record and merge it with the new one before re-provisioning. Process varies by app — Atlassian has a user merge tool in the admin console.
- Going forward, document a "boomerang employee" runbook that checks for existing suspended accounts before triggering a fresh provision.

---

### A6 · Graph API throttling: PowerShell export fails silently on large tenants

**Symptom:** `Get-MgGroupMember` export script runs, produces a CSV, but the member count is lower than expected. No errors — the loop just stops.

**Cause:** Microsoft Graph throttles API requests at high volume. When throttled, the API returns `429 Too Many Requests` with a `Retry-After` header. PowerShell's `Get-Mg*` cmdlets may silently handle some throttling, but not always consistently across versions.

**Detection:**
```powershell
# Test for throttle responses manually
$response = Invoke-MgGraphRequest -Method GET `
    -Uri "https://graph.microsoft.com/v1.0/groups" `
    -OutputType HttpResponseMessage
$response.StatusCode  # 429 = throttled
$response.Headers["Retry-After"]  # seconds to wait
```

**Resolution:**
```powershell
# Add retry logic with exponential backoff
function Get-MgGroupMemberWithRetry {
    param([string]$GroupId)
    $retries = 0
    while ($retries -lt 5) {
        try {
            return Get-MgGroupMember -GroupId $GroupId -All
        } catch {
            if ($_.Exception.Response.StatusCode -eq 429) {
                $wait = [int]($_.Exception.Response.Headers["Retry-After"] ?? (2 * [Math]::Pow(2,$retries)))
                Write-Warning "Throttled. Waiting ${wait}s..."
                Start-Sleep -Seconds $wait
                $retries++
            } else { throw }
        }
    }
}
```

**Reference:** [Graph API throttling — Microsoft Learn](https://learn.microsoft.com/en-us/graph/throttling)

---

## Quick reference: error codes

| Code | Source | Meaning | First thing to check |
|------|--------|---------|---------------------|
| `400` | SAML SP | Bad request — malformed assertion | ACS URL / Entity ID mismatch |
| `401` | Okta API | Invalid token | Token not loaded from env, or revoked |
| `403` | SCIM | Insufficient permissions | SCIM token scope |
| `409` | SCIM | Resource already exists | Use Link instead of Create |
| `422` | SCIM | Invalid attribute value | Attribute mapping format |
| `429` | Graph API | Throttled | Add retry + backoff logic |
| `500` | Any | Server error | Retry after 30s; check SP status page |
| `AADSTS50076` | Entra ID | MFA required | CA policy triggered correctly — expected |
| `AADSTS50079` | Entra ID | MFA setup required | User has no MFA method registered |
| `AADSTS700016` | Entra ID | App not found in tenant | Enterprise app not added or wrong tenant ID |
