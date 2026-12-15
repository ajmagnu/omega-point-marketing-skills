import { readFileSync } from "node:fs";
import { fitScore, heatScore, priorityOf, quadrant, SIGNAL_TYPES } from "./score.mjs";

const { icp, accounts, as_of } = JSON.parse(readFileSync(0, "utf8"));
const now = Date.parse(as_of);
if (!Number.isFinite(now) || !icp || !accounts?.length) throw Error("Missing ICP, as_of or accounts");
const ranked = accounts.map(({ company, signals = [] }) => {
  if (!company?.name) throw Error("Missing company name");
  for (const s of signals) {
    if (!Object.hasOwn(SIGNAL_TYPES, s.type) || !(Date.parse(s.occurred_at) <= now) ||
        s.data?.weight != null) throw Error("Invalid signal");
  }
  const { fit, tier, reasons } = fitScore({company}, icp);
  const { heat, reasons: signalsUsed } = heatScore(signals, {now});
  const excluded = reasons.some(r => r.text.startsWith("Excluded:"));
  return { name: company.name, domain: company.domain ?? "", fit, tier, heat,
    priority: excluded ? null : priorityOf(fit, heat),
    action: excluded ? "Exclude" : quadrant(fit, heat),
    evidence: reasons.map(r => r.text).join(" | "),
    signals: signalsUsed.map(s => s.signal_type + " +" + s.points).join(" | ") };
});
console.log(JSON.stringify(ranked.sort((a,b) => (b.priority ?? -1) - (a.priority ?? -1))));
