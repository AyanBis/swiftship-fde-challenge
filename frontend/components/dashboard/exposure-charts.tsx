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

export function ExposureCharts({ byCategory, byCarrier }: ExposureChartsProps) {
  const categoryData = byCategory.map((item) => ({
    name: item.category.replace(/_/g, " "),
    exposure: Number(item.exposure_usd),
    count: item.exception_count,
  }));

  const carrierData = byCarrier.map((item) => ({
    name: item.carrier_code,
    exposure: Number(item.exposure_usd),
    count: item.exception_count,
  }));

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Exposure by Exception Category (USD)</CardTitle>
        </CardHeader>
        <CardContent className="h-64">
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
              <Tooltip
                contentStyle={{
                  backgroundColor: "#0f1623",
                  border: "1px solid #2c3b54",
                  borderRadius: "6px",
                  fontSize: "12px",
                  color: "#eef2f7",
                }}
                formatter={(value: number) => [`$${value.toFixed(2)} USD`, "Exposure"]}
              />
              <Bar dataKey="exposure" fill="#22d3ee" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Exposure by Carrier (USD)</CardTitle>
        </CardHeader>
        <CardContent className="h-64">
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
              <Tooltip
                contentStyle={{
                  backgroundColor: "#0f1623",
                  border: "1px solid #2c3b54",
                  borderRadius: "6px",
                  fontSize: "12px",
                  color: "#eef2f7",
                }}
                formatter={(value: number) => [`$${value.toFixed(2)} USD`, "Exposure"]}
              />
              <Bar dataKey="exposure" fill="#10b981" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>
    </div>
  );
}
