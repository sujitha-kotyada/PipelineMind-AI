import { formatLabel } from "../utils/formatters";

interface StatusBadgeProps {
  value: string;
  label?: string;
}

export function StatusBadge({ value, label }: StatusBadgeProps) {
  const upper = value.toUpperCase();
  let cls = "badge badge-slate";

  if (
    upper === "RESOLVED" ||
    upper === "HEALTHY" ||
    upper === "SUCCESS" ||
    upper === "ENGINEER_VERIFIED" ||
    upper === "SIMULATION_VERIFIED" ||
    upper === "RETRIEVED" ||
    upper === "CONNECTED" ||
    upper === "CONFIGURED" ||
    upper === "RETAINED" ||
    upper === "HIGH" ||
    upper === "RESOLUTION_VERIFIED" ||
    upper === "VERIFIED_RESOLUTION"
  ) {
    cls = "badge badge-green";
  } else if (
    upper === "FAILED" ||
    upper === "OPEN" ||
    upper === "ERROR" ||
    upper === "UNVERIFIED" ||
    upper === "DISCONNECTED"
  ) {
    cls = "badge badge-red";
  } else if (
    upper === "INVESTIGATING" ||
    upper === "MEDIUM" ||
    upper === "UNAVAILABLE" ||
    upper === "NO_MATCH" ||
    upper === "CONNECTING" ||
    upper === "CLARIFICATION_REQUESTED" ||
    upper === "UNCONFIGURED"
  ) {
    cls = "badge badge-amber";
  } else if (
    upper === "ON" ||
    upper === "LOW" ||
    upper.includes("SCHEMA") ||
    upper.includes("API") ||
    upper.includes("RECALL") ||
    upper.includes("REFLECT") ||
    upper.includes("RETAIN") ||
    upper === "POSTED_RECOMMENDATION" ||
    upper === "RECORDED_CORRECTION"
  ) {
    cls = "badge badge-blue";
  }

  return (
    <span className={cls} title={value}>
      {label || formatLabel(value)}
    </span>
  );
}
