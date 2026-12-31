"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

interface ExposureChartsProps {
  byCategory: Array<{
    category: string;
    exception_count: number;
    exposure_usd: string;
  }>;
  byCarrier: Array<{
    carrier_code: string;
    exception_count: number;
    exposure_usd: string;
  }>;
}

interface ChartDatum {
  name: string;
  exposure: number;
  count: number;
}

function CustomTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: Array<{ payload: ChartDatum }>;
  label?: string;
}) {
  const first = payload?.[0];
  if (!active || !first) return null;
  const item = first.payload;
  return (
    <div className="rounded-md border border-[#2c3b54] bg-[#0f1623] px-3 py-2 text-xs shadow-lg">
      <p className="font-medium text-[#eef2f7]">{label}</p>
      <p className="mt-1 font-mono tabular-nums text-cyan-300">
        ${item.exposure.toFixed(2)} USD
      </p>
      <p className="text-[11px] text-[#98a6bc]">
        {item.count} {item.count === 1 ? "exception" : "exceptions"}
      </p>
    </div>
  );
}

export function ExposureCharts({ byCategory, byCarrier }: ExposureChartsProps) {
  const categoryData: ChartDatum[] = byCategory.map((item) => ({
    name: item.category.replace(/_/g, " "),
    exposure: Number(item.exposure_usd),
    count: item.exception_count,
  }));

  const carrierData: ChartDatum[] = byCarrier.map((item) => ({
    name: item.carrier_code,
    exposure: Number(item.exposure_usd),
    count: item.exception_count,
  }));

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Exposure by Exception Category (USD)</CardTitle>
          <span className="text-[11px] text-[#98a6bc]">Server-computed</span>
        </CardHeader>
        <CardContent className="h-64">
          {categoryData.length === 0 ? (
            <div className="flex h-full items-center justify-center text-xs text-[#64748b]">
              No category exposure recorded.
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={categoryData} margin={{ top: 8, right: 12, left: 0, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2b3e" vertical={false} />
                <XAxis
                  dataKey="name"
                  tick={{ fill: "#98a6bc", fontSize: 11 }}
                  axisLine={{ stroke: "#1f2b3e" }}
                  tickLine={false}
                />
                <YAxis
                  tick={{ fill: "#98a6bc", fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                  tickFormatter={(v) => `$${v}`}
                />
                <Tooltip content={<CustomTooltip />} cursor={{ fill: "rgba(34, 211, 238, 0.06)" }} />
                <Bar dataKey="exposure" fill="#22d3ee" radius={[4, 4, 0, 0]} maxBarSize={56} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Exposure by Carrier (USD)</CardTitle>
          <span className="text-[11px] text-[#98a6bc]">Server-computed</span>
        </CardHeader>
        <CardContent className="h-64">
          {carrierData.length === 0 ? (
            <div className="flex h-full items-center justify-center text-xs text-[#64748b]">
              No carrier exposure recorded.
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={carrierData} margin={{ top: 8, right: 12, left: 0, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2b3e" vertical={false} />
                <XAxis
                  dataKey="name"
                  tick={{ fill: "#98a6bc", fontSize: 11 }}
                  axisLine={{ stroke: "#1f2b3e" }}
                  tickLine={false}
                />
                <YAxis
                  tick={{ fill: "#98a6bc", fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                  tickFormatter={(v) => `$${v}`}
                />
                <Tooltip content={<CustomTooltip />} cursor={{ fill: "rgba(16, 185, 129, 0.06)" }} />
                <Bar dataKey="exposure" fill="#10b981" radius={[4, 4, 0, 0]} maxBarSize={56} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
