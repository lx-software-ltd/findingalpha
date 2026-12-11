import * as iam from "aws-cdk-lib/aws-iam";

/**
 * SES send grant restricted to one sender address.
 *
 * Copied from lx-software `sesSendFromDomainStatement`. SES authorizes
 * `SendRawEmail` against `identity/<mailbox>` rather than the verified
 * domain identity, and a display-name From is a further identity, so an
 * identity-ARN resource list returns AccessDenied in production while
 * unit tests pass. AWS's documented scope is `Resource: *` plus the
 * `ses:FromAddress` condition.
 *
 * Findingalpha calls `sesv2.send_email` with raw MIME from one local
 * part. SES authorizes that call as `ses:SendRawEmail`. The condition
 * is the bare address, or a display name around that same address.
 */
export function sesSendFromAddressStatement(localPart: string, domain: string): iam.PolicyStatement {
  const address = `${localPart}@${domain}`;
  return new iam.PolicyStatement({
    actions: ["ses:SendEmail", "ses:SendRawEmail"],
    resources: ["*"],
    conditions: {
      StringLike: {
        "ses:FromAddress": [address, `*<${address}>`],
      },
    },
  });
}
