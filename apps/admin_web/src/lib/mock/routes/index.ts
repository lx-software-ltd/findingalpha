import { handleCommittee } from "./committee";
import { handlePortfolio } from "./portfolio";
import { handleSystem } from "./system";
import type { MockRoute } from "./types";

export const mockRoutes: readonly MockRoute[] = [
  { pattern: /^\/v1\/admin\/(owner-tasks|settings|system\/status|jobs\/runs|jobs\/[^/]+\/run|universe\/latest|api-keys|methodology|screens\/latest|screens\/[^/]+|backtests$|backtests\/[^/]+|kb\/status|kb\/eval\/latest|kb\/sync)/, handler: handleSystem },
  { pattern: /^\/v1\/admin\/(committee\/runs|theses|proposals|costs)/, handler: handleCommittee },
  { pattern: /^\/v1\/admin\/(portfolio\/summary|portfolio\/positions|portfolio\/history|ledger|holds|briefs|breakers|gate)/, handler: handlePortfolio },
];
