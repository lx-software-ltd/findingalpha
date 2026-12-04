import * as cdk from "aws-cdk-lib";
import * as scheduler from "aws-cdk-lib/aws-scheduler";
import * as targets from "aws-cdk-lib/aws-scheduler-targets";
import type * as lambda from "aws-cdk-lib/aws-lambda";

/** Tick, ingest, the knowledge base check, and the two monthly committee schedules. A failed invoke is not retried. */
export function defineSchedules(scope: cdk.Stack, engineFn: lambda.IFunction) {
  const hongKong = cdk.TimeZone.of("Asia/Hong_Kong");
  new scheduler.Schedule(scope, "TickSchedule", {
    scheduleName: "findingalpha-tick",
    schedule: scheduler.ScheduleExpression.rate(cdk.Duration.minutes(15)),
    target: new targets.LambdaInvoke(engineFn, {
      input: scheduler.ScheduleTargetInput.fromObject({ job: "tick" }),
      retryAttempts: 0,
    }),
  });
  new scheduler.Schedule(scope, "IngestDailySchedule", {
    scheduleName: "findingalpha-ingest-daily",
    schedule: scheduler.ScheduleExpression.cron({
      minute: "0",
      hour: "12",
      weekDay: "TUE-SAT",
      timeZone: hongKong,
    }),
    target: new targets.LambdaInvoke(engineFn, {
      input: scheduler.ScheduleTargetInput.fromObject({ job: "ingest_daily" }),
      retryAttempts: 0,
    }),
  });
  new scheduler.Schedule(scope, "WeeklyRefreshSchedule", {
    scheduleName: "findingalpha-weekly-refresh",
    schedule: scheduler.ScheduleExpression.cron({
      minute: "0",
      hour: "13",
      weekDay: "SAT",
      timeZone: hongKong,
    }),
    target: new targets.LambdaInvoke(engineFn, {
      input: scheduler.ScheduleTargetInput.fromObject({ job: "weekly_refresh" }),
      retryAttempts: 0,
    }),
  });
  // The handler starts nothing until someone runs the job by hand once.
  new scheduler.Schedule(scope, "KbSyncCheckSchedule", {
    scheduleName: "findingalpha-kb-sync-check",
    schedule: scheduler.ScheduleExpression.cron({
      minute: "30",
      hour: "5",
      timeZone: hongKong,
    }),
    target: new targets.LambdaInvoke(engineFn, {
      input: scheduler.ScheduleTargetInput.fromObject({ job: "kb_sync_check" }),
      retryAttempts: 0,
    }),
  });
  new scheduler.Schedule(scope, "MonthlyRebalanceSchedule", {
    scheduleName: "findingalpha-monthly-rebalance",
    schedule: scheduler.ScheduleExpression.cron({
      minute: "0",
      hour: "18",
      weekDay: "SAT#1",
      timeZone: hongKong,
    }),
    target: new targets.LambdaInvoke(engineFn, {
      input: scheduler.ScheduleTargetInput.fromObject({ job: "monthly_rebalance" }),
      retryAttempts: 0,
    }),
  });
  new scheduler.Schedule(scope, "ReconcileSchedule", {
    scheduleName: "findingalpha-reconcile",
    schedule: scheduler.ScheduleExpression.cron({
      minute: "30",
      hour: "12",
      weekDay: "TUE-SAT",
      timeZone: hongKong,
    }),
    target: new targets.LambdaInvoke(engineFn, {
      input: scheduler.ScheduleTargetInput.fromObject({ job: "reconcile" }),
      retryAttempts: 0,
    }),
  });
  new scheduler.Schedule(scope, "DailyCheckSchedule", {
    scheduleName: "findingalpha-daily-check",
    schedule: scheduler.ScheduleExpression.cron({
      minute: "40",
      hour: "12",
      weekDay: "TUE-SAT",
      timeZone: hongKong,
    }),
    target: new targets.LambdaInvoke(engineFn, {
      input: scheduler.ScheduleTargetInput.fromObject({ job: "daily_check" }),
      retryAttempts: 0,
    }),
  });
  new scheduler.Schedule(scope, "BriefCompileSchedule", {
    scheduleName: "findingalpha-brief-compile",
    schedule: scheduler.ScheduleExpression.cron({
      minute: "15",
      hour: "13",
      weekDay: "TUE-SAT",
      timeZone: hongKong,
    }),
    target: new targets.LambdaInvoke(engineFn, {
      input: scheduler.ScheduleTargetInput.fromObject({ job: "brief_compile" }),
      retryAttempts: 0,
    }),
  });
  new scheduler.Schedule(scope, "BriefSendSchedule", {
    scheduleName: "findingalpha-brief-send",
    schedule: scheduler.ScheduleExpression.cron({
      minute: "30",
      hour: "13",
      weekDay: "TUE-SAT",
      timeZone: hongKong,
    }),
    target: new targets.LambdaInvoke(engineFn, {
      input: scheduler.ScheduleTargetInput.fromObject({ job: "brief_send" }),
      retryAttempts: 0,
    }),
  });
  const newYork = cdk.TimeZone.of("America/New_York");
  new scheduler.Schedule(scope, "ExecuteHoldsSchedule", {
    scheduleName: "findingalpha-execute-holds",
    schedule: scheduler.ScheduleExpression.cron({
      minute: "45",
      hour: "9",
      weekDay: "MON-FRI",
      timeZone: newYork,
    }),
    target: new targets.LambdaInvoke(engineFn, {
      input: scheduler.ScheduleTargetInput.fromObject({ job: "execute_holds" }),
      retryAttempts: 0,
    }),
  });
  new scheduler.Schedule(scope, "PostTradeSchedule", {
    scheduleName: "findingalpha-post-trade",
    schedule: scheduler.ScheduleExpression.cron({
      minute: "30",
      hour: "16",
      weekDay: "MON-FRI",
      timeZone: newYork,
    }),
    target: new targets.LambdaInvoke(engineFn, {
      input: scheduler.ScheduleTargetInput.fromObject({ job: "post_trade" }),
      retryAttempts: 0,
    }),
  });
  new scheduler.Schedule(scope, "MonthlyReviewSchedule", {
    scheduleName: "findingalpha-monthly-review",
    schedule: scheduler.ScheduleExpression.cron({
      minute: "0",
      hour: "10",
      weekDay: "SUN#1",
      timeZone: hongKong,
    }),
    target: new targets.LambdaInvoke(engineFn, {
      input: scheduler.ScheduleTargetInput.fromObject({ job: "monthly_review" }),
      retryAttempts: 0,
    }),
  });
}
