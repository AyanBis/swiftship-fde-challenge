"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { KeyRound, Lock, ShieldCheck, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { authApi } from "@/lib/api-client";

export type ViewerMode = "public_viewer" | "operator";

const SESSION_KEY_STORAGE = "swiftship_operator_key";

interface OperatorContextValue {
  mode: ViewerMode;
  isOperator: boolean;
  checking: boolean;
  authError: string | null;
  unlockOperator: (apiKey: string) => Promise<boolean>;
  lockOperator: () => void;
  openUnlockModal: () => void;
}

const OperatorContext = createContext<OperatorContextValue | null>(null);

export function OperatorProvider({ children }: { children: ReactNode }) {
  const [mode, setMode] = useState<ViewerMode>("public_viewer");
  const [checking, setChecking] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [keyInput, setKeyInput] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const verifyCurrentKey = useCallback(async () => {
    setChecking(true);
    try {
      const stored =
        typeof window !== "undefined"
          ? window.sessionStorage.getItem(SESSION_KEY_STORAGE)
          : null;
      if (!stored) {
        setMode("public_viewer");
        return;
      }
      const status = await authApi.getStatus(stored);
      if (status.authenticated && status.mode === "operator") {
        setMode("operator");
      } else {
        window.sessionStorage.removeItem(SESSION_KEY_STORAGE);
        setMode("public_viewer");
      }
    } catch {
      setMode("public_viewer");
    } finally {
      setChecking(false);
    }
  }, []);

  useEffect(() => {
    void verifyCurrentKey();
  }, [verifyCurrentKey]);

  const unlockOperator = useCallback(async (apiKey: string): Promise<boolean> => {
    const trimmed = apiKey.trim();
    if (!trimmed) {
      setAuthError("Please enter an operator API key.");
      return false;
    }
    setSubmitting(true);
    setAuthError(null);
    try {
      const status = await authApi.getStatus(trimmed);
      if (status.authenticated && status.mode === "operator") {
        if (typeof window !== "undefined") {
          window.sessionStorage.setItem(SESSION_KEY_STORAGE, trimmed);
        }
        setMode("operator");
        setModalOpen(false);
        setKeyInput("");
        return true;
      }
      setAuthError("Invalid operator API key. Remaining in Public Viewer mode.");
      return false;
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Failed to verify operator key.");
      return false;
    } finally {
      setSubmitting(false);
    }
  }, []);

  const lockOperator = useCallback(() => {
    if (typeof window !== "undefined") {
      window.sessionStorage.removeItem(SESSION_KEY_STORAGE);
    }
    setMode("public_viewer");
    setAuthError(null);
  }, []);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    await unlockOperator(keyInput);
  }

  return (
    <OperatorContext.Provider
      value={{
        mode,
        isOperator: mode === "operator",
        checking,
        authError,
        unlockOperator,
        lockOperator,
        openUnlockModal: () => {
          setAuthError(null);
          setModalOpen(true);
        },
      }}
    >
      {children}

      {modalOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
          role="dialog"
          aria-modal="true"
          aria-label="Operator Access"
        >
          <div className="w-full max-w-md rounded-lg border border-[#243248] bg-[#0f1623] p-5 shadow-xl">
            <div className="flex items-center justify-between border-b border-[#1f2b3e] pb-3">
              <div className="flex items-center gap-2">
                <KeyRound className="h-4 w-4 text-cyan-300" />
                <h2 className="text-sm font-semibold text-[#eef2f7]">
                  Operator Authorization
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="rounded p-1 text-[#98a6bc] hover:bg-[#151e2e] hover:text-[#eef2f7]"
                aria-label="Close operator dialog"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <p className="mt-3 text-xs text-[#98a6bc]">
              Public visitors have full read-only visibility across all metrics, investigations, and audit logs. Enter your <code className="text-cyan-300">X-API-Key</code> to enable operator mutations for this browser session.
            </p>
            <form onSubmit={(e) => void handleSubmit(e)} className="mt-4 space-y-3">
              <div>
                <label className="mb-1 block text-[11px] text-[#98a6bc]" htmlFor="operator-api-key">
                  Operator API Key
                </label>
                <input
                  id="operator-api-key"
                  type="password"
                  value={keyInput}
                  onChange={(e) => setKeyInput(e.target.value)}
                  placeholder="Enter X-API-Key..."
                  className="h-9 w-full rounded-md border border-[#2c3b54] bg-[#090d16] px-3 text-xs text-[#eef2f7]"
                  autoComplete="off"
                />
              </div>
              {authError ? (
                <p className="text-xs text-rose-400">{authError}</p>
              ) : null}
              <div className="flex justify-end gap-2 pt-1">
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => setModalOpen(false)}
                >
                  Cancel
                </Button>
                <Button type="submit" variant="primary" size="sm" disabled={submitting}>
                  <ShieldCheck className="h-3.5 w-3.5" />
                  {submitting ? "Verifying..." : "Unlock Operator Mode"}
                </Button>
              </div>
            </form>
          </div>
        </div>
      ) : null}
    </OperatorContext.Provider>
  );
}

export function useOperatorMode(): OperatorContextValue {
  const ctx = useContext(OperatorContext);
  if (!ctx) {
    return {
      mode: "public_viewer",
      isOperator: false,
      checking: false,
      authError: null,
      unlockOperator: async () => false,
      lockOperator: () => undefined,
      openUnlockModal: () => undefined,
    };
  }
  return ctx;
}

export { Lock };
