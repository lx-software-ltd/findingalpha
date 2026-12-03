import { describe, expect, it } from "vitest";
import {
  blockingOwnerTasks,
  currentMilestone,
  milestoneProgress,
  nextMilestone,
  openMilestones,
  overallProgress,
  planUrl,
  stepStatus,
  type RoadmapFile,
} from "./roadmapModel";

const roadmap: RoadmapFile = {
  milestones: [
    {
      id: "M01",
      title: "Harness",
      plan: "docs/plans/01-agent-harness.md",
      zone: "red",
      status: "done",
      steps: [
        { id: "M01-T01", title: "One", status: "done" },
        { id: "M01-T02", title: "Two", status: "mystery" },
      ],
    },
    {
      id: "M02",
      title: "Skeleton",
      plan: "docs/plans/02-infrastructure-skeleton.md",
      zone: "red",
      status: "not_started",
      steps: [],
    },
  ],
  ownerTasks: [
    { id: "O01", title: "Create the environment", blocks: ["M02"] },
    { id: "O02", title: "Done already", blocks: ["M02"] },
  ],
};

describe("roadmapModel", () => {
  it("treats an empty milestone as no progress", () => {
    expect(milestoneProgress(roadmap.milestones[1])).toEqual({ done: 0, total: 0, percent: 0 });
  });

  it("counts only done steps and falls back an unknown status to todo", () => {
    expect(stepStatus("mystery")).toBe("todo");
    expect(milestoneProgress(roadmap.milestones[0])).toEqual({ done: 1, total: 2, percent: 50 });
    expect(overallProgress(roadmap).done).toBe(1);
  });

  it("picks the first unfinished milestone and the open tasks that block it", () => {
    expect(currentMilestone(roadmap)?.id).toBe("M02");
    expect(nextMilestone(roadmap)?.id).toBe("M02");
    expect(openMilestones(roadmap)).toEqual([]);
    const open = blockingOwnerTasks(roadmap.milestones[1], roadmap, new Set(["O02"]));
    expect(open.map((task) => task.id)).toEqual(["O01"]);
    expect(planUrl(roadmap.milestones[0])).toBe(
      "https://github.com/lx-software-ltd/findingalpha/blob/main/docs/plans/01-agent-harness.md",
    );
  });

  it("reports full progress when every step is done", () => {
    const finished: RoadmapFile = {
      milestones: [
        {
          id: "M01",
          title: "Harness",
          plan: "docs/plans/01-agent-harness.md",
          zone: "green",
          status: "done",
          steps: [{ id: "M01-T01", title: "One", status: "done" }],
        },
      ],
      ownerTasks: [],
    };
    expect(overallProgress(finished)).toEqual({ done: 1, total: 1, percent: 100 });
  });

  it("keeps an open milestone and names the next one whose dependencies are done", () => {
    const file: RoadmapFile = {
      milestones: [
        { id: "M03", title: "Earlier", plan: "docs/plans/03.md", zone: "yellow", status: "done", steps: [] },
        {
          id: "M04",
          title: "Data ingest",
          plan: "docs/plans/04.md",
          zone: "yellow",
          status: "in_progress",
          dependsOn: ["M03"],
          steps: [],
        },
        { id: "M08", title: "Committee", plan: "docs/plans/08.md", zone: "yellow", status: "done", steps: [] },
        {
          id: "M09",
          title: "Portfolio",
          plan: "docs/plans/09.md",
          zone: "red",
          status: "not_started",
          dependsOn: ["M08"],
          steps: [],
        },
        {
          id: "M10",
          title: "Daily",
          plan: "docs/plans/10.md",
          zone: "red",
          status: "not_started",
          dependsOn: ["M09"],
          steps: [],
        },
      ],
      ownerTasks: [],
    };
    expect(currentMilestone(file)?.id).toBe("M04");
    expect(openMilestones(file).map((milestone) => milestone.id)).toEqual(["M04"]);
    expect(nextMilestone(file)?.id).toBe("M09");
  });
});
