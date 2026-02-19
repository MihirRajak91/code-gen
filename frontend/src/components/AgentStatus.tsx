import type { AgentStatus as AgentStatusType } from "../types";

interface Props {
  status: AgentStatusType | null;
}

export function AgentStatus({ status }: Props) {
  if (!status) return <div className="text-xs text-slate-400">Idle</div>;
  return (
    <div className="inline-flex items-center rounded bg-amber-100 px-2 py-1 text-xs text-amber-900">
      {status.agent} is {status.status}...
    </div>
  );
}
