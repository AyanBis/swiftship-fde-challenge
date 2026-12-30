"use client";

import { useCallback, useEffect, useState } from "react";

import { systemApi } from "@/lib/api-client";
import type { DatabaseHealthResponse, HealthResponse } from "@/types/api";

interface SystemHealthState {
  apiHealth: HealthResponse | null;
  dbHealth: DatabaseHealthResponse | null;
  loading: boolean;
  error: string | null;
  refresh: () => Promise<void>;
}

export function useSystemHealth(): SystemHealthState {
  const [apiHealth, setApiHealth] = useState<HealthResponse | null>(null);
  const [dbHealth, setDbHealth] = useState<DatabaseHealthResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [api, db] = await Promise.all([
        systemApi.getHealth(),
        systemApi.getDatabaseHealth(),
      ]);
      setApiHealth(api);
      setDbHealth(db);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Failed to reach backend API.";
      setError(message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { apiHealth, dbHealth, loading, error, refresh };
}
