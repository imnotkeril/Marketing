/** Human-readable labels for API enums / keys */

export const PIPELINE_STAGE_LABELS: Record<string, string> = {
  lead: "Lead",
  contacted: "Contacted",
  engaged: "Engaged",
  meeting_scheduled: "Meeting scheduled",
  meeting_done: "Meeting done",
  proposal_sent: "Proposal sent",
  negotiation: "Negotiation",
  closed_won: "Closed won",
  closed_lost: "Closed lost",
};

export const FORECAST_LABELS: Record<string, string> = {
  pipeline_value: "Pipeline value",
  weighted_forecast: "Weighted forecast",
  ai_forecast: "AI-adjusted forecast",
  committed_value: "Committed (proposal + negotiation)",
  best_case: "Best case (full open value)",
  open_deals: "Open deals",
};

export function stageLabel(key: string): string {
  return PIPELINE_STAGE_LABELS[key] ?? key.replace(/_/g, " ");
}

export function forecastLabel(key: string): string {
  return FORECAST_LABELS[key] ?? key.replace(/_/g, " ");
}
