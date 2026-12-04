export type AdminNavItem = {
  readonly to: string;
  readonly label: string;
  readonly icon?: string;
  readonly mark?: string;
  readonly end?: boolean;
};

export const ADMIN_NAV_GROUPS: readonly (readonly AdminNavItem[])[] = [
  [
    { to: "/", label: "Roadmap", icon: "bi-signpost-split", end: true },
    { to: "/system", label: "System", icon: "bi-activity" },
    { to: "/methodology", label: "Methodology", icon: "bi-journal-check" },
    { to: "/knowledge-base", label: "Knowledge base", icon: "bi-book" },
    { to: "/screen", label: "Screen", icon: "bi-funnel" },
    { to: "/theses", label: "Theses", icon: "bi-chat-square-quote" },
    { to: "/costs", label: "Costs", icon: "bi-cash-coin" },
    { to: "/portfolio", label: "Portfolio", icon: "bi-pie-chart" },
    { to: "/holds", label: "Holds", icon: "bi-hourglass-split" },
    { to: "/briefs", label: "Briefs", icon: "bi-envelope" },
    { to: "/gate", label: "Gate", icon: "bi-shield-check" },
  ],
];
