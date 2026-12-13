# CDK parameter files

`production.json` is the file GitHub Actions reads when `CDK_PARAM_FILE`
points at it. Keys are `<stack>:<Parameter>`.

- `findingalpha:` goes to the backend stack.
- `findingalpha-admin-web:` goes to the dashboard stack.
- `findingalpha-public-www:` goes to the public logo site stack.
- A key with no prefix, or with any other prefix, is an error.

Values that identify the owner or the account are not in this file. They
come from the GitHub `production` environment. See
[`docs/deployment/setup.md`](../../../docs/deployment/setup.md).

## Bootstrap

The stacks reuse the existing bootstrap whose qualifier is `siutindei`. Set the
GitHub variable `CDK_BOOTSTRAP_QUALIFIER` to `siutindei`. Deploys read
`/cdk-bootstrap/siutindei/version`. Do not pass `--qualifier` to
`cdk deploy` or `cdk diff`.

**CDK Bootstrap** (`.github/workflows/cdk-bootstrap.yml`) is manual. It
bootstraps only the qualifier in `CDK_BOOTSTRAP_QUALIFIER`. Do not run it
to create a second qualifier.

## What belongs in the file

Committed rows are the non-secret defaults: the Cognito prefix, the
sender local part, `BrokerMode` (`paper`), the knowledge-base caps, and
the kill switches. In `production.json`, ingest, committee, trading,
brief email, and public API writes are `true`. Leverage stays `false`.
The CloudFormation default for each switch is still `false`, so a missing
row fails closed. Leave a value out when it is empty. The parameter's
CloudFormation default applies.

Do not commit the dashboard hostname, the Cognito custom Hosted UI
hostname, the Google client, the allow-list, mail recipients, or
certificate ARNs. Those come from the GitHub `production` environment
(same pattern as `api.<domain>`).

## Local deploy

```bash
cd backend/infrastructure
export CDK_PARAM_FILE=params/production.json
export CDK_BOOTSTRAP_QUALIFIER=siutindei
npx cdk deploy --require-approval never
```

Pass the same owner-specific parameters the **Deploy Backend** workflow
passes. Secret parameters use `noEcho: true`.
