import type {
  ApiErrorEnvelope,
  ControlTowerResponse,
  DatabaseHealthResponse,
  DataDriftResponse,
  ExceptionCategory,
  ExceptionDetailResponse,
  ExceptionDiagnosisResponse,
  ExceptionListItem,
  ExceptionStatus,
  HealthResponse,
  IngestionBatchSummary,
  IngestionHealthResponse,
  IngestionUploadResponse,
  PaginatedAuditLogsResponse,
  PaginatedBatchesResponse,
  PaginatedBatchRecordsResponse,
  PaginatedExceptionsResponse,
  PaginatedQuarantineResponse,
  PaginatedRunsResponse,
  QuarantineReplayResponse,
  ReconciliationRunItem,
  ReconciliationSummaryResponse,
  SimulateDirtyFeedResponse,
  SimulationCleanupResponse,
  SourceSystemType,
} from "@/types/api";

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details?: unknown;
  readonly requestId?: string | null;

  constructor(
    message: string,
    status: number,
    code = "API_ERROR",
    details?: unknown,
    requestId?: string | null,
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "").replace(/\/$/, "");

function buildUrl(path: string): string {
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE}${normalized}`;
}

function getOperatorHeaders(): Record<string, string> {
  if (typeof window === "undefined") return {};
  const key = window.sessionStorage.getItem("swiftship_operator_key");
  return key ? { "X-API-Key": key } : {};
}

export async function apiFetch<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(buildUrl(path), {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...getOperatorHeaders(),
      ...init?.headers,
    },
    cache: "no-store",
  });

  const contentType = response.headers.get("content-type") ?? "";
  const isJson = contentType.includes("application/json");
  const payload = isJson ? await response.json() : null;

  if (!response.ok) {
    const envelope = payload as Partial<ApiErrorEnvelope> | null;
    if (envelope?.error) {
      throw new ApiClientError(
        envelope.error.message,
        response.status,
        envelope.error.code,
        envelope.error.details,
        envelope.error.request_id,
      );
    }
    throw new ApiClientError(
      `Request failed with status ${response.status}`,
      response.status,
    );
  }

  return payload as T;
}

export interface AuthStatusResponse {
  mode: "public_viewer" | "operator";
  authenticated: boolean;
  mutations_configured: boolean;
}

export const authApi = {
  getStatus: (apiKey?: string) =>
    apiFetch<AuthStatusResponse>("/api/v1/auth/status", {
      headers: apiKey ? { "X-API-Key": apiKey } : undefined,
    }),
};

export const systemApi = {
  getHealth: () => apiFetch<HealthResponse>("/api/health"),
  getDatabaseHealth: async (): Promise<DatabaseHealthResponse> => {
    const response = await fetch(buildUrl("/api/health/db"), {
      cache: "no-store",
    });
    const payload = (await response.json()) as DatabaseHealthResponse;
    return payload;
  },
};

export const ingestionApi = {
  getHealth: () => apiFetch<IngestionHealthResponse>("/api/v1/ingestion/health"),
  listBatches: (params?: {
    source_system?: SourceSystemType;
    status?: string;
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.source_system) qs.set("source_system", params.source_system);
    if (params?.status) qs.set("status", params.status);
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<PaginatedBatchesResponse>(`/api/v1/ingestion/batches${suffix}`);
  },
  getBatch: (batchId: string) =>
    apiFetch<IngestionBatchSummary>(`/api/v1/ingestion/batches/${batchId}`),
  getBatchRecords: (batchId: string, params?: { limit?: number; offset?: number }) => {
    const qs = new URLSearchParams();
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<PaginatedBatchRecordsResponse>(
      `/api/v1/ingestion/batches/${batchId}/records${suffix}`,
    );
  },
  listQuarantine: (params?: {
    source_system?: SourceSystemType;
    failure_code?: string;
    resolution_status?: string;
    batch_id?: string;
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.source_system) qs.set("source_system", params.source_system);
    if (params?.failure_code) qs.set("failure_code", params.failure_code);
    if (params?.resolution_status) qs.set("resolution_status", params.resolution_status);
    if (params?.batch_id) qs.set("batch_id", params.batch_id);
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<PaginatedQuarantineResponse>(
      `/api/v1/ingestion/quarantine${suffix}`,
    );
  },
  uploadFile: async (
    sourceSystem: SourceSystemType,
    file: File,
  ): Promise<IngestionUploadResponse> => {
    const form = new FormData();
    form.append("source_system", sourceSystem);
    form.append("file", file);
    const response = await fetch(buildUrl("/api/v1/ingestion/upload"), {
      method: "POST",
      headers: getOperatorHeaders(),
      body: form,
      cache: "no-store",
    });
    const payload = await response.json();
    if (!response.ok) {
      const envelope = payload as Partial<ApiErrorEnvelope>;
      if (envelope.error) {
        throw new ApiClientError(
          envelope.error.message,
          response.status,
          envelope.error.code,
          envelope.error.details,
          envelope.error.request_id,
        );
      }
      throw new ApiClientError(`Upload failed with status ${response.status}`, response.status);
    }
    return payload as IngestionUploadResponse;
  },
  replayQuarantine: (
    quarantineId: string,
    correctedPayload: Record<string, unknown>,
    confirm: boolean,
    notes?: string,
  ) =>
    apiFetch<QuarantineReplayResponse>(
      `/api/v1/ingestion/quarantine/${quarantineId}/replay`,
      {
        method: "POST",
        body: JSON.stringify({
          corrected_payload: correctedPayload,
          confirm,
          notes,
        }),
      },
    ),
  simulateDirtyFeed: (confirm: boolean, runReconciliation = true) =>
    apiFetch<SimulateDirtyFeedResponse>("/api/v1/ingestion/simulate-dirty-feed", {
      method: "POST",
      body: JSON.stringify({ confirm, run_reconciliation: runReconciliation }),
    }),
  cleanupSimulation: () =>
    apiFetch<SimulationCleanupResponse>("/api/v1/ingestion/simulate-dirty-feed", {
      method: "DELETE",
    }),
};

export const reconciliationApi = {
  run: (referenceTime?: string) =>
    apiFetch<ReconciliationRunItem>("/api/v1/reconciliation/run", {
      method: "POST",
      body: JSON.stringify(referenceTime ? { reference_time: referenceTime } : {}),
    }),
  getSummary: () =>
    apiFetch<ReconciliationSummaryResponse>("/api/v1/reconciliation/summary"),
  listExceptions: (params?: {
    exception_category?: ExceptionCategory;
    carrier_code?: string;
    customer_tier?: string;
    status?: ExceptionStatus;
    q?: string;
    sort_by?: "detected_at" | "exposure_desc" | "exposure_asc";
    include_evidence?: boolean;
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.exception_category) qs.set("exception_category", params.exception_category);
    if (params?.carrier_code) qs.set("carrier_code", params.carrier_code);
    if (params?.customer_tier) qs.set("customer_tier", params.customer_tier);
    if (params?.status) qs.set("status", params.status);
    if (params?.q) qs.set("q", params.q);
    if (params?.sort_by) qs.set("sort_by", params.sort_by);
    if (params?.include_evidence !== undefined) qs.set("include_evidence", String(params.include_evidence));
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<PaginatedExceptionsResponse>(`/api/v1/reconciliation/exceptions${suffix}`);
  },
  getExceptionDetail: (exceptionId: string) =>
    apiFetch<ExceptionDetailResponse>(`/api/v1/reconciliation/exceptions/${exceptionId}`),
  diagnoseException: (exceptionId: string) =>
    apiFetch<ExceptionDiagnosisResponse>(
      `/api/v1/reconciliation/exceptions/${exceptionId}/diagnose`,
      { method: "POST" },
    ),
  updateExceptionStatus: (
    exceptionId: string,
    status: ExceptionStatus,
    notes?: string,
  ) =>
    apiFetch<ExceptionListItem>(`/api/v1/reconciliation/exceptions/${exceptionId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status, notes }),
    }),
  listRuns: (limit = 20, offset = 0) =>
    apiFetch<PaginatedRunsResponse>(
      `/api/v1/reconciliation/runs?limit=${limit}&offset=${offset}`,
    ),
  listAuditLogs: (params?: {
    entity_type?: string;
    entity_id?: string;
    action?: string;
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.entity_type) qs.set("entity_type", params.entity_type);
    if (params?.entity_id) qs.set("entity_id", params.entity_id);
    if (params?.action) qs.set("action", params.action);
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<PaginatedAuditLogsResponse>(
      `/api/v1/reconciliation/audit-logs${suffix}`,
    );
  },
};

export const diagnosticsApi = {
  getControlTower: () =>
    apiFetch<ControlTowerResponse>("/api/v1/diagnostics/control-tower"),
  getDrift: () => apiFetch<DataDriftResponse>("/api/v1/diagnostics/drift"),
};
