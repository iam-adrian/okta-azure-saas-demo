# Identity & Cloud Integration Lab

A consultancy-style project demonstrating enterprise identity architecture using **Okta** and **Microsoft Entra ID** as bidirectional identity peers, with SaaS integrations, security controls, compliance logging, and automation scripts.

Built as a preparation project for a Cloud Engineer role — designed to reflect real-world onboarding of a portfolio company into a centralised identity stack.

---

## Architecture overview

```
┌─────────────────────────────────────────────────────┐
│                      Users                          │
│         Corp employees          External / guests   │
└──────────────┬──────────────────────────┬───────────┘
               │                          │
┌──────────────▼──────────────────────────▼───────────┐
│                   Identity layer                     │
│                                                     │
│   ┌─────────────────┐   SAML/OIDC   ┌────────────┐ │
│   │      Okta        │◄────────────►│  Entra ID  │ │
│   │  Primary IdP     │   token       │  Azure AD  │ │
│   │  SSO · MFA       │   exchange    │  Cond. Acc.│ │
│   │  SCIM prov.      │               │  Dir. sync │ │
│   └────────┬─────────┘               └────────────┘ │
└────────────┼────────────────────────────────────────┘
             │ SAML / OIDC / SCIM
┌────────────▼────────────────────────────────────────┐
│                    SaaS apps                         │
│   Jira · Confluence · GitHub · Datadog              │
└────────────────────────────────────────────────────┘
             │
┌────────────▼────────────────────────────────────────┐
│             Security & compliance                    │
│   Conditional Access · IAM policies · Audit logs    │
└────────────┬────────────────────────────────────────┘
             │
┌────────────▼────────────────────────────────────────┐
│              Automation layer                        │
│   Python: Okta API · Datadog API · Jira REST        │
│   PowerShell: Graph API · access exports            │
└────────────────────────────────────────────────────┘
```

---

## Repository structure

```
.
├── README.md
├── docs/
│   ├── architecture.md          # Full architecture decisions + rationale
│   ├── federation-setup.md      # Okta ↔ Entra ID federation guide
│   ├── saas-integrations.md     # Jira, Confluence, GitHub, Datadog setup
│   ├── security-compliance.md   # Conditional Access, audit logs, cost mgmt
│   └── troubleshooting.md       # Easy / medium / advanced scenarios
├── scripts/
│   ├── python/
│   │   ├── inactive_users.py        # Detect Okta users inactive 30+ days
│   │   ├── okta_security_log.py     # Pull failed auth events from Okta
│   │   └── jira_status_report.py    # Jira issue report by status + assignee
│   └── powershell/
│       ├── Export-GroupMemberships.ps1   # Entra ID groups → CSV
│       └── Get-FailedSignIns.ps1         # Entra ID sign-in anomalies → CSV
└── .github/
    └── CODEOWNERS
```

---

## Setup

### Prerequisites

| Tool | Version | Purpose |
|------|---------|---------|
| Python | 3.9+ | Automation scripts |
| PowerShell | 7.x | Graph API scripts |
| Microsoft.Graph module | latest | PowerShell → Entra ID |
| Okta integrator account | free | Identity provider lab |
| Azure test subscription | free credits | Entra ID tenant |

### Environment variables

Copy `.env.example` to `.env` and fill in your values:

```bash
# Okta
OKTA_DOMAIN=https://dev-xxxxxxx.okta.com
OKTA_TOKEN=your_okta_api_token

# Jira
JIRA_URL=https://yourorg.atlassian.net
JIRA_EMAIL=your@email.com
JIRA_TOKEN=your_atlassian_api_token
```

### Python setup

```bash
pip install requests python-dotenv
```

### PowerShell setup

```powershell
Install-Module Microsoft.Graph -Scope CurrentUser -Force
Connect-MgGraph -Scopes "User.Read.All","Group.Read.All","AuditLog.Read.All"
```

---

## Integrations implemented

| Integration | Protocol | Provisioning | Status |
|------------|----------|--------------|--------|
| Okta → Entra ID (inbound) | OIDC | JIT + SCIM | ✅ |
| Entra ID → Okta (outbound) | SAML 2.0 | — | ✅ |
| Okta → Jira + Confluence | SAML 2.0 | SCIM | ✅ |
| Okta → GitHub | SAML 2.0 | SCIM teams | ✅ |
| Okta → Datadog | SAML 2.0 | JIT | ✅ |
| Datadog ← Okta system logs | API | — | ✅ |

---

## Scripts

### Python

| Script | Description | API used |
|--------|-------------|----------|
| `inactive_users.py` | Lists active Okta users with no login in 30+ days | Okta Users API |
| `okta_security_log.py` | Pulls failed auth events from last 24h | Okta System Log API |
| `jira_status_report.py` | Groups open Jira issues by status + assignee, exports CSV | Jira REST API v3 |

### PowerShell

| Script | Description | Scope required |
|--------|-------------|---------------|
| `Export-GroupMemberships.ps1` | All Entra ID groups + members → CSV | `Group.Read.All` |
| `Get-FailedSignIns.ps1` | Failed sign-ins last 7 days → CSV | `AuditLog.Read.All` |

---

## Security & compliance controls

- **MFA enforced** via Okta sign-on policy (all users, all apps)
- **Conditional Access** in Entra ID: block legacy auth, require MFA for privileged roles
- **Network zone restriction** in Okta: allow-list for known IP ranges
- **Audit logging**: Okta System Log + Entra ID sign-in logs retained and queryable
- **Least privilege**: RBAC enforced in Entra ID; service accounts scoped to required API permissions only
- **Access reviews**: monthly export of group memberships via `Export-GroupMemberships.ps1`

---

## References

- [Okta Developer docs](https://developer.okta.com/docs/)
- [Okta → Entra ID federation](https://developer.okta.com/docs/guides/add-an-external-idp/entra/main/)
- [Microsoft Entra ID Conditional Access](https://learn.microsoft.com/en-us/entra/identity/conditional-access/overview)
- [Microsoft Graph PowerShell](https://learn.microsoft.com/en-us/powershell/microsoftgraph/get-started)
- [Jira Cloud REST API](https://developer.atlassian.com/cloud/jira/platform/rest/v3/)
- [Datadog Okta SAML](https://docs.datadoghq.com/account_management/saml/okta/)
- [GitHub SAML + Okta](https://docs.github.com/en/enterprise-cloud@latest/admin/managing-iam/configuring-authentication-for-enterprise-managed-users/configuring-saml-single-sign-on-with-okta-for-enterprise-managed-users)
