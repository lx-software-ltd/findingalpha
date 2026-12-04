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
 * Findingalpha calls `sesv2.send_email` from one local part, so the
 * condition is that address and the same address with a display name.
 */
export function sesSendFromAddressStatement(localPart: string, domain: string): iam.PolicyStatement {
  return new iam.PolicyStatement({
    actions: ["ses:SendEmail"],
    resources: ["*"],
    conditions: {
      StringLike: {
        "ses:FromAddress": [`${localPart}@${domain}`, `${localPart}@${domain}>`],
      },
    },
  });
}
