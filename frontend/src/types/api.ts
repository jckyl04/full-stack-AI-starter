/*
AUTO-GENERATED — do not edit by hand.
Re-generate with: python scripts/generate_types.py
Source of truth: shared/schemas.py
*/

export type JobStatus = "pending" | "processing" | "completed" | "failed";

/** A zero-shot classification result from CLIP. */
export interface LabelScore {
  /** Human-readable class label */
  label: string;
  /** Cosine similarity score (0–1) */
  score: number;
}

/** Output produced by the AI Worker and persisted in the database. */
export interface AnalysisResult {
  /** 512-dimensional CLIP image embedding (float32 values) */
  embedding: number[];
  /** Zero-shot classification labels ranked by similarity score */
  labels: LabelScore[];
  /** Ancillary data: image dimensions, model version, inference_ms, etc. */
  metadata?: Record<string, unknown>;
}

/** Returned on every GET /jobs/{job_id} poll and on initial POST /jobs. */
export interface JobResponse {
  job_id: string;
  status: JobStatus;
  file_name: string;
  created_at: string;
  updated_at: string;
  /** Populated once status == completed */
  result?: AnalysisResult | null;
  /** Populated once status == failed */
  error?: string | null;
}

/** Payload sent from Gateway to AI Worker. */
export interface AnalyzeRequest {
  /** Parent job identifier */
  job_id: string;
  /** Base-64 encoded raw image bytes */
  image_b64: string;
  /** Original file name (for metadata) */
  file_name: string;
}

/** Response returned from AI Worker to Gateway. */
export interface AnalyzeResponse {
  job_id: string;
  result: AnalysisResult;
}

/** Paginated list of jobs. */
export interface JobListResponse {
  jobs: JobResponse[];
  total: number;
}

/** HealthResponse */
export interface HealthResponse {
  status: string;
  service: string;
  model_loaded?: boolean;
}
