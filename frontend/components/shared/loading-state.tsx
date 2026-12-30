import { Loader2 } from "lucide-react";

import { Card, CardContent } from "@/components/ui/card";

interface LoadingStateProps {
  label?: string;
}

export function LoadingState({ label = "Loading operational data..." }: LoadingStateProps) {
  return (
    <Card>
      <CardContent className="flex items-center gap-3 py-8 text-xs text-[#98a6bc]">
        <Loader2 className="h-4 w-4 animate-spin text-cyan-400" />
        <span>{label}</span>
      </CardContent>
    </Card>
  );
}
