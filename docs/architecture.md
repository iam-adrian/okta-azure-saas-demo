# Architecture decisions

This document records the key design decisions in this identity integration project and the rationale behind each. Written from the perspective of a Cloud Engineer onboarding a portfolio company into a centralised identity stack.

---

## Decision 1: Okta and Entra ID as bidirectional peers, not a hierarchy

**Context:** Many organisations choose one primary IdP and make the other subordinate. However, enterprises with both a Microsoft ecosystem (Entra ID, Exchange, Teams) and a multi-SaaS footprint benefit from leveraging both.

**Decision:** Configure Okta and Entra ID as bidirectional federation peers:
- Entra ID → Okta (inbound via OIDC): corp users authenticate with Microsoft credentials, land in Okta with a federated session
- Okta → Entra ID (outbound via SAML): Azure enterprise apps authenticate via Okta as the upstream IdP

**Rationale:**
- Okta is the best-in-class integration hub for SaaS apps (OIN catalogue, SCIM support across 7,000+ apps)
- Entra ID is the natural home for Microsoft 365, Azure RBAC, and Conditional Access
- Bidirectional trust means neither platform is a single point of failure for authentication
- Separates concerns: Okta owns SaaS SSO, Entra ID owns Azure and M365 access controls

---

## Decision 2: SCIM for all provisioning (not manual or AD sync)

**Decision:** All user lifecycle management flows through SCIM provisioning from Okta.

**Rationale:**
- SCIM is the industry standard for automated JML (Joiner-Mover-Leaver) lifecycle management
- Eliminates manual account creation in each SaaS app — one group assignment in Okta cascades to Jira, Confluence, GitHub, and Datadog
- Deprovisioning is instant and auditable — critical for security and compliance
- Prefer "Suspend" over "Delete" on offboarding to preserve audit history and enable clean reactivation for returning employees

---

## Decision 3: SAML 2.0 for Jira/Confluence, OIDC for GitHub, SAML for Datadog

**Context:** Multiple SSO protocols exist. The choice depends on the SP's support and the use case.

| App | Protocol | Reason |
|-----|----------|--------|
| Jira + Confluence | SAML 2.0 | Atlassian Cloud OIN app uses SAML; SCIM provisioning available |
| GitHub | SAML 2.0 | GitHub Enterprise Managed Users requires SAML; SCIM for team sync |
| Datadog | SAML 2.0 | Native Okta app in OIN; JIT provisioning via SAML attributes |

**General rule applied:**
- SAML 2.0 for mature enterprise SaaS with existing OIN apps
- OIDC preferred for new integrations and mobile/API-first apps (lighter, JSON-based, easier to debug)

---

## Decision 4: Conditional Access in Entra ID, sign-on policies in Okta

**Decision:** Security controls are enforced at both layers, with each handling what it knows best.

- **Okta**: sign-on policies with MFA enforcement, network zone restrictions, device trust
- **Entra ID**: Conditional Access for Azure and M365 resources, legacy auth blocking, privileged role protection

**Rationale:** Defence in depth. A user accessing Jira via Okta is controlled by Okta's policies. A user accessing Azure portal is controlled by Entra CA. For resources behind both, both layers apply.

---

## Decision 5: Datadog as the observability layer for identity events

**Decision:** Okta system log events are ingested into Datadog via the Datadog-Okta integration.

**Rationale:**
- Centralises identity event monitoring alongside infrastructure monitoring
- Enables correlation: a spike in failed logins alongside a spike in API errors may indicate a credential-stuffing attack
- Datadog dashboards and monitors can alert on identity anomalies (failed login rate, new country of origin, unusual provisioning events) without requiring a separate SIEM
- Supports the compliance logging requirement with a queryable, retained log store

---

## Security controls summary

| Control | Implementation | Where enforced |
|---------|---------------|----------------|
| MFA for all users | Okta sign-on policy | Okta |
| No legacy auth | CA policy: block "Other clients" | Entra ID |
| MFA for privileged roles | CA policy: require MFA for Global Admin | Entra ID |
| Network zone restriction | Okta network zone allow-list | Okta |
| Least privilege | RBAC in Entra ID; scoped service accounts | Entra ID |
| Access reviews | Monthly group export + disabled account flag | PowerShell script |
| Audit logging | Okta System Log + Entra ID sign-in logs | Both |
| Cost visibility | Azure budgets + billing alerts | Azure Cost Management |
