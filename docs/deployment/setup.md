# Deployment setup (AWS + GitHub Actions)

One-time prerequisites for **Deploy Backend** and **Deploy Admin Web**.
Do these before [`admin-website.md`](./admin-website.md).

This repository reuses the existing bootstrap with qualifier `siutindei`.
A manual **CDK Bootstrap** workflow can repair that qualifier. It is not
part of a normal deploy.

## 1. GitHub OIDC provider

**IAM → Identity providers → Add provider**, if the account does not
already have it.

- Provider type: **OpenID Connect**
- Provider URL: `https://token.actions.githubusercontent.com`
- Audience: `sts.amazonaws.com`

## 2. `GitHubActionsRole`

The workflows assume an IAM role named `GitHubActionsRole`. This
repository does not create that role. The role that already deploys the
sibling stacks is reused, once it trusts this repository and can assume
the `siutindei` bootstrap roles.

### Trust

The role's trust policy must allow `token.actions.githubusercontent.com`
to assume it for this repository, including the `production` environment
subject and pull-request subjects. Confirm which subject format the
repository issues before editing the trust policy.

### Permissions

CDK deploys through the roles created by the existing bootstrap. The
role must be able to assume them and read the bootstrap version
parameter. `QUALIFIER` here is `siutindei`:

```json
{
  "Effect": "Allow",
  "Action": "sts:AssumeRole",
  "Resource": [
    "arn:aws:iam::ACCOUNT_ID:role/cdk-siutindei-deploy-role-*",
    "arn:aws:iam::ACCOUNT_ID:role/cdk-siutindei-lookup-role-*",
    "arn:aws:iam::ACCOUNT_ID:role/cdk-siutindei-file-publishing-role-*",
    "arn:aws:iam::ACCOUNT_ID:role/cdk-siutindei-image-publishing-role-*"
  ]
}
```

```json
{
  "Effect": "Allow",
  "Action": "ssm:GetParameter",
  "Resource": "arn:aws:ssm:*:ACCOUNT_ID:parameter/cdk-bootstrap/*"
}
```

For the three stacks (`findingalpha`, `findingalpha-admin-web`,
`findingalpha-public-www`) the role also needs:

- **CloudFormation** `DescribeStacks` on
  `arn:aws:cloudformation:REGION:ACCOUNT_ID:stack/findingalpha/*`,
  `arn:aws:cloudformation:REGION:ACCOUNT_ID:stack/findingalpha-admin-web/*`,
  and
  `arn:aws:cloudformation:REGION:ACCOUNT_ID:stack/findingalpha-public-www/*`.
  **Deploy Admin Web** reads `UserPoolClientId`, `CognitoDomain`, and
  `AdminApiBaseUrl` from `findingalpha` before it uploads the SPA.
  **Deploy Public Website** reads the public bucket and distribution
  outputs from `findingalpha-public-www`.
- **S3** `GetObject` / `PutObject` / `DeleteObject` / `ListBucket` on the
  dashboard bucket (`findingalpha-web-*`) and the public www bucket
  (`findingalpha-public-www-*`).
- **CloudFront** `CreateInvalidation` on the dashboard and public www
  distributions.

Resource names this role may create must include the `findingalpha*`
prefix. That is an owner check, not something this repository can grant.

## 3. CDK Bootstrap

The qualifier `siutindei` is already in place for the account and region
these stacks use. Do not bootstrap a second qualifier.

**CDK Bootstrap** (`.github/workflows/cdk-bootstrap.yml`) is manual. It
reads `CDK_BOOTSTRAP_QUALIFIER`, `AWS_REGION`, and the organization
secret `AWS_ACCOUNT_ID`. Leave the qualifier as `siutindei`.

The deploy jobs read `/cdk-bootstrap/siutindei/version` when
`CDK_BOOTSTRAP_QUALIFIER` is `siutindei`. CloudFront certificates for
`admin.<domain>` are requested in `us-east-1`. That certificate is an
owner task. This repository does not request it.

## 4. GitHub environment (`production`)

Organization variables, also read by **CDK Diff** on pull requests:
`AWS_REGION`, `CDK_BOOTSTRAP_QUALIFIER` (`siutindei`), `CDK_PARAM_FILE`
(`backend/infrastructure/params/production.json`). `AWS_ACCOUNT_ID` is
an organization secret. Workflows read `secrets.AWS_ACCOUNT_ID`. A
variable of the same name is not read. The `diff` check passes with a
warning and does not compare the account until that secret and
`AWS_REGION` are both set. Once they are, it writes the diff to the
job summary and fails on a real error. It is not a required check, so
it does not block a merge.

Environment `production` variables:

| Variable | Purpose |
| --- | --- |
| `ADMIN_WEB_DOMAIN_NAME` | `admin.<domain>`. Required. The deploy fails when this is empty. |
| `ADMIN_WEB_CERTIFICATE_ARN` | ACM certificate in us-east-1, status ISSUED. Required. Set it as a production secret. A variable of the same name still works and the log warns until that variable is deleted. |
| `ADMIN_GOOGLE_CLIENT_ID` | Google OAuth client id. It also appears in the browser during sign-in. |
| `ADMIN_COGNITO_CUSTOM_DOMAIN_NAME` | Optional. `auth.<domain>`. Set with the certificate, or leave both empty. When set, Hosted UI and SPA `CognitoDomain` use it. |
| `ADMIN_COGNITO_CUSTOM_DOMAIN_CERTIFICATE_ARN` | Optional. us-east-1 ACM covering `auth.<domain>`. |
| `ADMIN_WAF_WEB_ACL_ARN` | Optional. Empty leaves the web ACL off. |
| `MAIL_SENDING_DOMAIN` | `<domain>`. Empty disables email. |

Secrets:

| Secret | Where | Purpose |
| --- | --- | --- |
| `ADMIN_GOOGLE_CLIENT_SECRET` | Environment `production` | Google OAuth client secret (`noEcho`). |
| `ADMIN_FEDERATED_EMAIL_ALLOWLIST` | Environment `production` | Comma-separated lower-case emails that may sign in with Google. The variable is the fallback until this secret exists, and the job warns while it is used. |
| `BRIEF_RECIPIENT_EMAIL` | Environment `production` | Where the daily brief goes. |
| `SEC_CONTACT_EMAIL` | Environment `production` | Contact address in the SEC User-Agent. |

Do not put any of these values in git. Copy an email variable into the
secret of the same name, then delete the variable. Until the secret
exists, the deploy uses the variable, warns, and the log shows the
value. The deploy fails only when both are empty. `AWS_ACCOUNT_ID` is
an organization secret.

## Troubleshooting

**`SSM parameter /cdk-bootstrap/siutindei/version` not found.** The
qualifier variable is unset or wrong, the role cannot read the
parameter, or this job is pointed at a region that was not bootstrapped.
Stop and tell the owner. Do not bootstrap a second qualifier from here.

**`current credentials could not be used to assume … deploy-role`.**
`GitHubActionsRole` is missing `sts:AssumeRole` on the `cdk-siutindei-*`
roles, or those roles do not trust it.
