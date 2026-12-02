# OIDC Authentication Setup

The Streamlit application uses Streamlit's native OpenID Connect (OIDC) login. This release supports one OIDC provider per app. Google is the configured provider for the current deployment.

## 1. Register redirect URIs with Google

For each Streamlit app (production and preview), register its exact callback URL in the Google OAuth Web client:

```text
https://YOUR-APP-NAME.streamlit.app/oauth2callback
```

Keep the production callback registered when adding a preview callback. Do not replace it.

**Important: distinguish the two Google Console fields.**

- **Authorized JavaScript origins** (if shown): enter only the app origin, for example `https://YOUR-APP-NAME.streamlit.app`. No path and no trailing slash.
- **Authorized redirect URIs**: enter the full callback, including `/oauth2callback`, as shown above.

The error “Invalid Origin: URIs must not contain a path or end with /” means the callback URL was entered into the origins field. Put the origin-only address in that field, and the full callback in the redirect-URI field.

Google discovery metadata URL:

```text
https://accounts.google.com/.well-known/openid-configuration
```

Never commit the Google client secret or Streamlit cookie secret to Git.

## 2. Configure Streamlit Secrets

In Streamlit Community Cloud, open the specific app's Settings → Secrets. For the current single-provider Google setup, use the default `[auth]` section:

```toml
[auth]
redirect_uri = "https://YOUR-APP-NAME.streamlit.app/oauth2callback"
cookie_secret = "REPLACE_WITH_A_LONG_RANDOM_PRIVATE_VALUE"
client_id = "YOUR_GOOGLE_CLIENT_ID"
client_secret = "YOUR_GOOGLE_CLIENT_SECRET"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"

[auth_roles]
"ISSUER_URL|IMMUTABLE_SUBJECT_FROM_LOGIN" = "admin"
```

Replace all placeholders privately in Streamlit Secrets. The `[auth]` values above are the default provider configuration; the application calls Streamlit's default OIDC provider. Do not paste secrets into chat, GitHub files, screenshots, or issue reports.

A named provider section such as `[auth.google]` is also supported by the application, but do not configure both the default provider keys and a named provider at the same time.

## 3. Microsoft Entra ID (optional named provider)

The application accepts one named OIDC provider as well as Streamlit's default provider. For a Microsoft Entra ID tenant:

1. In Microsoft Entra admin center, create or select an App registration.
2. Under **Authentication**, add a **Web** redirect URI using the exact Preview or production callback: `https://YOUR-APP-NAME.streamlit.app/oauth2callback`.
3. Create a client secret and keep its value private. Use the tenant-specific OpenID discovery endpoint below; replace `TENANT_ID` with the directory tenant ID (or a supported tenant authority chosen by the administrator).

Example private Streamlit Secrets configuration:

```toml
[auth]
redirect_uri = "https://YOUR-APP-NAME.streamlit.app/oauth2callback"
cookie_secret = "REPLACE_WITH_A_LONG_RANDOM_PRIVATE_VALUE"

[auth.microsoft]
client_id = "YOUR_ENTRA_APPLICATION_CLIENT_ID"
client_secret = "YOUR_ENTRA_CLIENT_SECRET"
server_metadata_url = "https://login.microsoftonline.com/TENANT_ID/v2.0/.well-known/openid-configuration"

[auth_roles]
"EXACT_ISSUER_FROM_LOGIN|IMMUTABLE_SUBJECT_FROM_LOGIN" = "admin"
```

Do not configure `[auth].client_id`, `[auth].client_secret` or `[auth].server_metadata_url` alongside `[auth.microsoft]`; the app deliberately accepts exactly one provider configuration. The application calls Streamlit's named provider login using the configured section name. After a test login, copy the exact verified `iss|sub` principal shown by the denied-access screen into `[auth_roles]`; do not construct the issuer value from assumptions. Keep client secrets and tenant-specific settings private.
## 4. Assign roles safely

1. Save the provider settings and restart/reload the Streamlit app.
2. Sign in with the intended Google account.
3. If the account has no role yet, the app denies dashboard access and displays its exact `iss|sub` principal identifier.
4. As administrator, copy that exact identifier into `[auth_roles]` in the app's Streamlit Secrets and assign the approved role.
5. Repeat for each authorized user. Never assign roles using display name or email alone. The mapping key combines OIDC issuer (`iss`) and immutable subject (`sub`).

Supported roles:

| Role | Access |
|---|---|
| `viewer` | Read-only, owner-scoped Performance Dashboard |
| `analyst` | Equity research, daily signals, backtesting |
| `portfolio_manager` | Analyst access plus portfolio and risk management |
| `admin` | All application pages and administrative permission primitives |

## 5. Preview-first rollout

Create a separate Streamlit Community Cloud app using the development branch and this project entry point:

```text
Repository: agusbudiantoerp-web/ulilabsyor89
Branch: feature/advanced-equity-intelligence
Main file: Projects/ai-equity-research-v2/app.py
```

After Streamlit assigns the preview app URL:

- Add the preview callback URL to the same Google OAuth Web client, retaining the production callback.
- Copy the existing secrets privately into the preview app's Secrets.
- Change only the preview app's `redirect_uri` to its own preview callback URL.
- Do not alter production app settings while testing.

Initially keep the Google OAuth consent screen in Testing and add only approved test accounts.

## 6. Administrator console

The admin-only **Security & Audit** menu displays the configured OIDC principal-to-role mapping, the server-side permission matrix, recent audit events, CSV export, hash-chain verification, storage routing and read-only PostgreSQL connectivity/schema/privilege/RLS diagnostics. Schema migration is intentionally performed outside the app using a separate administrator DDL connection; the runtime application role must never own the tables. Role assignments are still changed in Streamlit Secrets under `[auth_roles]`; the browser console is read-only. Storage indicators report configuration routing only and do not prove database connectivity or backup health.

## 7. Security and release limitations

- OIDC login and subject-to-role mapping do not by themselves prove complete tenant isolation.
- Audit events use shared PostgreSQL when `DATABASE_URL` is configured; otherwise they use local SQLite. The hash chain is tamper-evident, not WORM/immutable.
- Portfolio books, learning/performance records and saved research/backtest runs have owner scoping. Audit events are system-wide and visible only through the admin-only console; they still need protected external retention.
- Page entry points and selected write/delete/export operations have server-side permission checks. Complete review of every privileged operation and any future API endpoint is still required before production release.
- Use managed PostgreSQL, immutable/append-only central audit storage, backup restoration tests, and security testing before inviting multiple users.
- Keep client secrets, cookie secrets, database URLs, and API tokens only in Streamlit Secrets or a private local secrets file.
- This authentication change must be reviewed and tested before merging or deploying. It does not certify the application as production-ready.


## 8. Dedicated Integrated Investment Intelligence Terminal deployment

This section is for the **Integrated Investment Intelligence Terminal only**. It is a separate Streamlit Cloud app and does not inherit Secrets from the standalone AI Equity Research V2 app.

Set its Streamlit Community Cloud deployment to:

```text
Repository: agusbudiantoerp-web/ulilabsyor89
Branch: feature/integrated-investment-terminal
Main file path: integrated-investment-terminal/app.py
Runtime: Python 3.11 (integrated-investment-terminal/runtime.txt)
```

For the Google OAuth Web client, add this exact value under **Authorized redirect URIs** (not Authorized JavaScript origins):

```text
https://integrated-investment-intelligence.streamlit.app/oauth2callback
```

Then open **the Integrated app's own** Streamlit Cloud **Settings → Secrets** and configure the following template privately. Replace every placeholder with the real values from the Google OAuth client and a newly generated long random cookie secret. Do not copy secrets into GitHub or this chat.

```toml
[auth]
redirect_uri = "https://integrated-investment-intelligence.streamlit.app/oauth2callback"
cookie_secret = "REPLACE_WITH_A_NEW_LONG_RANDOM_PRIVATE_VALUE"
client_id = "YOUR_GOOGLE_OAUTH_CLIENT_ID"
client_secret = "YOUR_GOOGLE_OAUTH_CLIENT_SECRET"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"

[auth_roles]
"ISSUER_URL|IMMUTABLE_SUBJECT_FROM_LOGIN" = "admin"
```

Important checks:

1. Keep all five keys under the single top-level `[auth]` table. Do not mix these default-provider keys with a nested `[auth.google]` table.
2. The `redirect_uri` must match the deployed app URL character-for-character, including `/oauth2callback`.
3. Save Secrets and reboot the Integrated app. The initial screen should change from the OIDC configuration error to the **Login dengan OIDC** prompt.
4. Sign in using the approved Google account. If access is denied after login, copy the exact `issuer|sub` principal shown by the app into this app's own `[auth_roles]` table and assign the approved role. Do not use an email address as the role-map key.
5. Retain all callback URIs for other applications in the Google OAuth client. Adding this callback must not replace the standalone research app's callback.

### Identify a wrong or stale deployment

The Integrated launcher reports `Akses workspace dikunci: konfigurasi OIDC belum lengkap.` The standalone AI Equity Research V2 entrypoint reports `Akses dashboard dikunci: autentikasi OIDC belum dikonfigurasi.`. If the latter appears on the Integrated app URL, first correct the Streamlit deployment's **Repository / Branch / Main file path** above and reboot. Editing OIDC code or relaxing the authentication gate will not repair a wrong deployment target.
