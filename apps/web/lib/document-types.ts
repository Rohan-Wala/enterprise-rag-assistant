export type DocumentStatus = "processing" | "extracted" | "failed";

export interface DocumentSummary {
  id: string;
  filename: string;
  media_type: "pdf" | "docx" | "txt" | "md";
  size_bytes: number;
  status: DocumentStatus;
  error: string | null;
  title: string | null;
  page_count: number | null;
  char_count: number | null;
  created_at: string;
  updated_at: string;
}

export interface SegmentPreview {
  page: number | null;
  section: string | null;
  text: string;
}

export interface DocumentDetail extends DocumentSummary {
  segment_count: number;
  preview: SegmentPreview[];
}
