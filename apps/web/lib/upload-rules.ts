// Shared by the upload form (quick feedback) and the upload route (enforcement).
// The AI service enforces the same limits again; keep MAX_UPLOAD_MB equal to MAX_UPLOAD_MB in .env.

export const MAX_UPLOAD_MB = 20;
export const MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024;
export const ALLOWED_EXTENSIONS = [".pdf", ".docx", ".txt", ".md", ".markdown"] as const;
export const SUPPORTED_LABEL = "PDF, DOCX, TXT or Markdown";

export function hasAllowedExtension(filename: string): boolean {
  const lower = filename.toLowerCase();
  return ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext) && lower.length > ext.length);
}

// Returns a message when the file should not be uploaded, otherwise null.
export function checkUpload(file: { name: string; size: number }): string | null {
  if (file.size === 0) return "The file is empty.";
  if (file.size > MAX_UPLOAD_BYTES) return `The file is too large. The limit is ${MAX_UPLOAD_MB} MB.`;
  if (!hasAllowedExtension(file.name)) return `Unsupported file type. Upload a ${SUPPORTED_LABEL} file.`;
  return null;
}
