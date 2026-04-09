"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { getJob } from "@/lib/api";
import type { JobResponse, JobStatus } from "@/types/api";

const TERMINAL_STATES: JobStatus[] = ["completed", "failed"];

/** Exponential backoff: starts at 800ms, doubles each step up to 4000ms. */
function nextInterval(current: number): number {
  return Math.min(current * 2, 4000);
}

interface UseJobPollerResult {
  job: JobResponse | null;
  error: string | null;
  isPolling: boolean;
  startPolling: (jobId: string) => void;
  reset: () => void;
}

/**
 * Poll GET /jobs/:id with exponential backoff until the job reaches a
 * terminal state (completed | failed) or polling is manually stopped.
 */
export function useJobPoller(): UseJobPollerResult {
  const [job, setJob] = useState<JobResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isPolling, setIsPolling] = useState(false);

  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const intervalRef = useRef(800);
  const activeJobId = useRef<string | null>(null);

  const stopPolling = useCallback(() => {
    if (timerRef.current) clearTimeout(timerRef.current);
    setIsPolling(false);
  }, []);

  const poll = useCallback(
    async (jobId: string) => {
      try {
        const data = await getJob(jobId);
        setJob(data);

        if (TERMINAL_STATES.includes(data.status)) {
          if (data.status === "failed") {
            setError(data.error ?? "Processing failed");
          }
          stopPolling();
          return;
        }

        // Schedule next poll with backoff
        timerRef.current = setTimeout(() => {
          intervalRef.current = nextInterval(intervalRef.current);
          poll(jobId);
        }, intervalRef.current);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Polling error");
        stopPolling();
      }
    },
    [stopPolling]
  );

  const startPolling = useCallback(
    (jobId: string) => {
      stopPolling();
      activeJobId.current = jobId;
      intervalRef.current = 800;
      setIsPolling(true);
      setError(null);
      // Start first poll after a short delay to give the server time to register
      timerRef.current = setTimeout(() => poll(jobId), 400);
    },
    [poll, stopPolling]
  );

  const reset = useCallback(() => {
    stopPolling();
    setJob(null);
    setError(null);
    activeJobId.current = null;
  }, [stopPolling]);

  useEffect(() => () => stopPolling(), [stopPolling]);

  return { job, error, isPolling, startPolling, reset };
}
