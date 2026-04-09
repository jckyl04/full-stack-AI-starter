"use client";

import { useCallback, useRef, useState } from "react";

export type UploadPhase = "idle" | "uploading" | "processing" | "completed" | "error";

interface ImageUploaderProps {
  phase: UploadPhase;
  onFileSelected: (file: File) => void;
  onReset: () => void;
  progress?: number;
  previewUrl?: string;
  errorMessage?: string;
}

const ACCEPT = "image/jpeg,image/png,image/webp,image/gif,image/bmp,image/tiff";

export function ImageUploader({
  phase,
  onFileSelected,
  onReset,
  progress = 0,
  previewUrl,
  errorMessage,
}: ImageUploaderProps) {
  const [isDragging, setIsDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const handleFile = useCallback(
    (file: File) => {
      if (!file.type.startsWith("image/")) return;
      onFileSelected(file);
    },
    [onFileSelected]
  );

  const onDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setIsDragging(false);
      const file = e.dataTransfer.files?.[0];
      if (file) handleFile(file);
    },
    [handleFile]
  );

  const onInputChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const file = e.target.files?.[0];
      if (file) handleFile(file);
      // Reset so same file can be re-selected
      e.target.value = "";
    },
    [handleFile]
  );

  const isIdle = phase === "idle";
  const isActive = phase === "uploading" || phase === "processing";
  const isDone = phase === "completed";
  const isError = phase === "error";

  return (
    <div className="w-full">
      {/* Drop zone */}
      <div
        role="button"
        tabIndex={0}
        aria-label="Upload an image"
        onClick={() => isIdle && inputRef.current?.click()}
        onKeyDown={(e) => e.key === "Enter" && isIdle && inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          if (isIdle) setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={onDrop}
        className={[
          "relative w-full rounded-2xl border-2 border-dashed transition-all duration-200 overflow-hidden",
          isIdle
            ? isDragging
              ? "border-indigo-400 bg-indigo-950/30 scale-[1.01]"
              : "border-slate-600 bg-slate-900/50 hover:border-indigo-500 hover:bg-slate-800/50 cursor-pointer"
            : "border-slate-700 bg-slate-900/50",
          isError ? "border-red-500/60 bg-red-950/20" : "",
          isDone ? "border-emerald-500/60 bg-emerald-950/20" : "",
        ].join(" ")}
        style={{ minHeight: 240 }}
      >
        {/* Image preview */}
        {previewUrl && (
          <div className="absolute inset-0">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={previewUrl}
              alt="Preview"
              className="w-full h-full object-contain"
              style={{ maxHeight: 320 }}
            />
            <div className="absolute inset-0 bg-black/50" />
          </div>
        )}

        {/* Overlay content */}
        <div className="relative z-10 flex flex-col items-center justify-center p-10 gap-4">
          {isIdle && (
            <>
              <div className="w-16 h-16 rounded-2xl bg-indigo-900/60 flex items-center justify-center">
                <UploadIcon />
              </div>
              <div className="text-center">
                <p className="text-slate-200 font-semibold">Drop an image here</p>
                <p className="text-slate-400 text-sm mt-1">or click to browse — JPEG, PNG, WebP, GIF, BMP, TIFF</p>
              </div>
            </>
          )}

          {phase === "uploading" && (
            <div className="flex flex-col items-center gap-3 text-center">
              <div className="w-12 h-12 rounded-full border-4 border-indigo-500/30 border-t-indigo-500 animate-spin" />
              <p className="text-slate-300 font-medium">Uploading…</p>
              <div className="w-48 h-1.5 bg-slate-700 rounded-full overflow-hidden">
                <div
                  className="h-full bg-indigo-500 rounded-full transition-all duration-300"
                  style={{ width: `${progress}%` }}
                />
              </div>
            </div>
          )}

          {phase === "processing" && (
            <div className="flex flex-col items-center gap-3 text-center">
              <div className="relative w-14 h-14">
                <div className="absolute inset-0 rounded-full border-4 border-violet-500/20 border-t-violet-500 animate-spin" />
                <div className="absolute inset-2 rounded-full border-4 border-indigo-500/20 border-b-indigo-500 animate-spin" style={{ animationDirection: "reverse", animationDuration: "1.2s" }} />
              </div>
              <p className="text-slate-200 font-semibold">Analyzing with CLIP…</p>
              <p className="text-slate-400 text-sm">Generating embeddings &amp; classification</p>
            </div>
          )}

          {isDone && (
            <div className="flex flex-col items-center gap-2 text-center">
              <div className="w-12 h-12 rounded-full bg-emerald-500/20 flex items-center justify-center">
                <CheckIcon />
              </div>
              <p className="text-emerald-400 font-semibold">Analysis complete</p>
            </div>
          )}

          {isError && (
            <div className="flex flex-col items-center gap-2 text-center">
              <div className="w-12 h-12 rounded-full bg-red-500/20 flex items-center justify-center">
                <ErrorIcon />
              </div>
              <p className="text-red-400 font-semibold">Processing failed</p>
              {errorMessage && (
                <p className="text-red-300/70 text-xs max-w-xs">{errorMessage}</p>
              )}
            </div>
          )}
        </div>
      </div>

      <input
        ref={inputRef}
        type="file"
        accept={ACCEPT}
        onChange={onInputChange}
        className="hidden"
        aria-hidden
      />

      {/* Reset button */}
      {!isIdle && !isActive && (
        <button
          onClick={onReset}
          className="mt-4 w-full py-2.5 rounded-xl border border-slate-600 text-slate-400 text-sm font-medium hover:border-slate-400 hover:text-slate-200 transition-colors"
        >
          Analyze another image
        </button>
      )}
    </div>
  );
}

function UploadIcon() {
  return (
    <svg className="w-8 h-8 text-indigo-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg className="w-6 h-6 text-emerald-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 12.75l6 6 9-13.5" />
    </svg>
  );
}

function ErrorIcon() {
  return (
    <svg className="w-6 h-6 text-red-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m9-.75a9 9 0 11-18 0 9 9 0 0118 0zm-9 3.75h.008v.008H12v-.008z" />
    </svg>
  );
}
