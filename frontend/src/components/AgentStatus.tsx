import type { AgentStatus as AgentStatusType } from "../types";
import { Badge } from "./ui/badge";

interface Props {
  status: AgentStatusType | null;
}

export function AgentStatus({ status }: Props) {
  if (!status) return <Badge variant="outline">Idle</Badge>;
  return (
    <Badge className="bg-amber-500/15 text-amber-700 hover:bg-amber-500/25">
      {status.agent} is {status.status}...
    </Badge>
  );
}
