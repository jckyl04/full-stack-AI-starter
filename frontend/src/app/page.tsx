"use client";

import { useCallback, useEffect, useState } from "react";
import { ImageUploader, type UploadPhase } from "@/components/ImageUploader";
import { ResultsPanel } from "@/components/ResultsPanel";
import { useJobPoller } from "@/hooks/useJobPoller";
import { uploadImage } from "@/lib/api";
import type { JobResponse } from "@/types/api";

export default function HomePage() {
  const [phase, setPhase] = useState<UploadPhase>("idle");
  const [uploadProgress, setUploadProgress] = useState(0);
  const [previewUrl, setPreviewUrl] = useState<string | undefined>();
  const [currentJob, setCurrentJob] = useState<JobResponse | null>(null);

  const { job, error, isPolling, startPolling, reset: resetPoller } = useJobPoller();

  // Derive displayed job: prefer live poll data, fall back to initial response
  const displayedJob = job ?? currentJob;

  const handleFileSelected = useCallback(
    async (file: File) => {
      // Generate preview
      const url = URL.createObjectURL(file);
      setPreviewUrl(url);
      setPhase("uploading");
      setUploadProgress(0);

      try {
        // Simulate upload progress (fetch doesn't expose XHR progress natively)
        const progressInterval = setInterval(() => {
          setUploadProgress((p) => Math.min(p + 15, 85));
        }, 120);

        const jobResponse = await uploadImage(file);
        clearInterval(progressInterval);
        setUploadProgress(100);
        setCurrentJob(jobResponse);
        setPhase("processing");
        startPolling(jobResponse.job_id.toString());
      } catch (err) {
        setPhase("error");
        console.error("Upload error:", err);
      }
    },
    [startPolling]
  );

  // Sync polling terminal state back to phase
  useEffect(() => {
    const pollingDone = !isPolling && (job?.status === "completed" || job?.status === "failed" || !!error);
    if (pollingDone && phase === "processing") {
      if (job?.status === "completed") setPhase("completed");
      else setPhase("error");
    }
  }, [isPolling, job, error, phase]);

  const handleReset = useCallback(() => {
    resetPoller();
    setPhase("idle");
    setPreviewUrl(undefined);
    setCurrentJob(null);
    setUploadProgress(0);
  }, [resetPoller]);

  return (
    <main className="min-h-screen flex flex-col">
      {/* Header */}
      <header className="border-b border-slate-800 bg-slate-900/50 backdrop-blur-sm sticky top-0 z-20">
        <div className="max-w-5xl mx-auto px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center">
              <svg className="w-4 h-4 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M2.25 15.75l5.159-5.159a2.25 2.25 0 013.182 0l5.159 5.159m-1.5-1.5l1.409-1.409a2.25 2.25 0 013.182 0l2.909 2.909m-18 3.75h16.5a1.5 1.5 0 001.5-1.5V6a1.5 1.5 0 00-1.5-1.5H3.75A1.5 1.5 0 002.25 6v12a1.5 1.5 0 001.5 1.5zm10.5-11.25h.008v.008h-.008V8.25zm.375 0a.375.375 0 11-.75 0 .375.375 0 01.75 0z" />
              </svg>
            </div>
            <span className="font-bold text-white tracking-tight">Heartstamp</span>
            <span className="text-slate-500 text-sm hidden sm:block">Visual AI Pipeline</span>
          </div>
          <StatusBadge phase={phase} jobId={displayedJob?.job_id?.toString()} />
        </div>
      </header>

      {/* Body */}
      <div className="flex-1 max-w-5xl mx-auto w-full px-6 py-10">
        <div className="mb-8 text-center">
          <h1 className="text-3xl font-bold text-white mb-2">
            Intelligent Visual Analysis
          </h1>
          <p className="text-slate-400 max-w-xl mx-auto">
            Upload an image — a diagram, invoice, or photograph. The pipeline uses{" "}
            <span className="text-indigo-400 font-medium">CLIP ViT-B/32</span> via ONNX Runtime
            to generate a 512-dimensional embedding and classify the content.
          </p>
        </div>

        <div className={`grid gap-8 ${phase === "completed" && displayedJob?.result ? "lg:grid-cols-2" : "max-w-xl mx-auto"}`}>
          {/* Left: uploader */}
          <div>
            <ImageUploader
              phase={phase}
              onFileSelected={handleFileSelected}
              onReset={handleReset}
              progress={uploadProgress}
              previewUrl={previewUrl}
              errorMessage={error ?? undefined}
            />

            {/* Job status strip */}
            {displayedJob && phase !== "idle" && (
              <div className="mt-3 flex items-center gap-2 text-xs text-slate-500 font-mono">
                <span>job</span>
                <span className="text-slate-400">{displayedJob.job_id.toString().slice(0, 8)}…</span>
                <span>·</span>
                <JobStatusChip status={displayedJob.status} />
              </div>
            )}
          </div>

          {/* Right: results */}
          {phase === "completed" && displayedJob?.result && (
            <ResultsPanel
              result={displayedJob.result}
              jobId={displayedJob.job_id.toString()}
              fileName={displayedJob.file_name}
            />
          )}
        </div>

        {/* Architecture callout */}
        <div className="mt-16 rounded-2xl border border-slate-800 bg-slate-900/40 p-6">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-widest mb-4">
            Architecture
          </p>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            {["Next.js :3000", "→", "Gateway (FastAPI :8000)", "→", "AI Worker (FastAPI :8001)", "→", "PostgreSQL + pgvector"].map(
              (step, i) => (
                <span
                  key={i}
                  className={
                    step === "→"
                      ? "text-slate-600"
                      : "px-3 py-1 rounded-lg bg-slate-800 text-slate-300 font-mono text-xs"
                  }
                >
                  {step}
                </span>
              )
            )}
          </div>
          <p className="text-slate-500 text-xs mt-3">
            Gateway returns a job ID immediately (HTTP 202). AI inference runs in a background task and the
            frontend polls with exponential backoff until the job completes.
          </p>
        </div>
      </div>
    </main>
  );
}

function StatusBadge({ phase, jobId }: { phase: UploadPhase; jobId?: string }) {
  const config: Record<UploadPhase, { color: string; label: string }> = {
    idle: { color: "bg-slate-600", label: "Ready" },
    uploading: { color: "bg-blue-500 animate-pulse", label: "Uploading" },
    processing: { color: "bg-violet-500 animate-pulse", label: "Processing" },
    completed: { color: "bg-emerald-500", label: "Completed" },
    error: { color: "bg-red-500", label: "Error" },
  };
  const { color, label } = config[phase];
  return (
    <div className="flex items-center gap-2 text-xs text-slate-400">
      <span className={`w-2 h-2 rounded-full ${color}`} />
      <span>{label}</span>
      {jobId && <span className="text-slate-600 font-mono hidden sm:block">{jobId.slice(0, 8)}</span>}
    </div>
  );
}

function JobStatusChip({ status }: { status: string }) {
  const colors: Record<string, string> = {
    pending: "text-amber-400",
    processing: "text-violet-400",
    completed: "text-emerald-400",
    failed: "text-red-400",
  };
  return <span className={colors[status] ?? "text-slate-400"}>{status}</span>;
}
