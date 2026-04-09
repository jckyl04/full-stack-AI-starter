"use client";

import type { AnalysisResult, LabelScore } from "@/types/api";

interface ResultsPanelProps {
  result: AnalysisResult;
  jobId: string;
  fileName: string;
}

export function ResultsPanel({ result, jobId, fileName }: ResultsPanelProps) {
  const topLabels = [...result.labels].sort((a, b) => b.score - a.score).slice(0, 5);
  const topLabel = topLabels[0];
  const meta = result.metadata as Record<string, unknown>;

  return (
    <div className="flex flex-col gap-4 w-full">
      {/* Top classification */}
      <div className="rounded-2xl bg-gradient-to-br from-indigo-900/40 to-violet-900/40 border border-indigo-500/30 p-5">
        <p className="text-xs font-semibold text-indigo-400 uppercase tracking-widest mb-1">
          Top Classification
        </p>
        <p className="text-xl font-bold text-white capitalize">{topLabel?.label ?? "—"}</p>
        <div className="mt-3 flex items-center gap-3">
          <div className="flex-1 h-2 bg-slate-700 rounded-full overflow-hidden">
            <div
              className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500 transition-all duration-700"
              style={{ width: `${((topLabel?.score ?? 0) * 100).toFixed(1)}%` }}
            />
          </div>
          <span className="text-sm font-mono text-indigo-300 w-12 text-right">
            {((topLabel?.score ?? 0) * 100).toFixed(1)}%
          </span>
        </div>
      </div>

      {/* Label breakdown */}
      <div className="rounded-2xl bg-slate-900/60 border border-slate-700 p-5">
        <p className="text-xs font-semibold text-slate-400 uppercase tracking-widest mb-4">
          Label Scores
        </p>
        <div className="flex flex-col gap-3">
          {topLabels.map((label: LabelScore) => (
            <LabelBar key={label.label} label={label} />
          ))}
        </div>
      </div>

      {/* Embedding preview */}
      <div className="rounded-2xl bg-slate-900/60 border border-slate-700 p-5">
        <p className="text-xs font-semibold text-slate-400 uppercase tracking-widest mb-3">
          Image Embedding
          <span className="ml-2 text-slate-500 font-normal normal-case tracking-normal">
            ({result.embedding.length}-dim CLIP vector)
          </span>
        </p>
        <EmbeddingViz embedding={result.embedding} />
      </div>

      {/* Metadata */}
      <div className="rounded-2xl bg-slate-900/60 border border-slate-700 p-5">
        <p className="text-xs font-semibold text-slate-400 uppercase tracking-widest mb-3">
          Metadata
        </p>
        <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
          <MetaItem label="Job ID" value={jobId.slice(0, 8) + "…"} />
          <MetaItem label="File" value={fileName} />
          {typeof meta.image_width === 'number' && typeof meta.image_height === 'number' && (
            <MetaItem label="Dimensions" value={`${meta.image_width} × ${meta.image_height}`} />
          )}
          {typeof meta.inference_ms === 'number' && (
            <MetaItem label="Inference" value={`${meta.inference_ms} ms`} />
          )}
          {typeof meta.model_id === 'string' && (
            <MetaItem label="Model" value={String(meta.model_id)} />
          )}
          {typeof meta.runtime === 'string' && (
            <MetaItem label="Runtime" value={String(meta.runtime)} />
          )}
        </dl>
      </div>
    </div>
  );
}

function LabelBar({ label }: { label: LabelScore }) {
  const pct = (label.score * 100).toFixed(1);
  return (
    <div>
      <div className="flex justify-between items-center mb-1">
        <span className="text-slate-300 text-sm capitalize">{label.label}</span>
        <span className="text-slate-400 text-xs font-mono">{pct}%</span>
      </div>
      <div className="h-1.5 bg-slate-700 rounded-full overflow-hidden">
        <div
          className="h-full rounded-full bg-indigo-500/70 transition-all duration-500"
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

function EmbeddingViz({ embedding }: { embedding: number[] }) {
  // Show a mini heatmap of the first 128 values (16×8 grid)
  const sample = embedding.slice(0, 128);
  const min = Math.min(...sample);
  const max = Math.max(...sample);
  const range = max - min || 1;

  return (
    <div>
      <div
        className="grid gap-0.5"
        style={{ gridTemplateColumns: "repeat(32, 1fr)" }}
        title="First 128 dimensions of CLIP embedding"
      >
        {sample.map((val, i) => {
          const normalized = (val - min) / range;
          const opacity = 0.15 + normalized * 0.85;
          return (
            <div
              key={i}
              className="rounded-sm aspect-square"
              style={{ backgroundColor: `rgba(99, 102, 241, ${opacity})` }}
            />
          );
        })}
      </div>
      <p className="text-slate-500 text-xs mt-2">
        Showing first 128 of {embedding.length} dimensions · min {min.toFixed(3)} · max {max.toFixed(3)}
      </p>
    </div>
  );
}

function MetaItem({ label, value }: { label: string; value: string }) {
  return (
    <>
      <dt className="text-slate-500">{label}</dt>
      <dd className="text-slate-300 font-mono text-xs truncate">{value}</dd>
    </>
  );
}
