import { jsonError, proxy } from "@/lib/proxy";
import { MAX_UPLOAD_BYTES, MAX_UPLOAD_MB, checkUpload } from "@/lib/upload-rules";

export const dynamic = "force-dynamic";

// Phase 5 will verify the session here before anything is forwarded.
export async function GET() {
  return proxy("/v1/documents");
}

export async function POST(request: Request) {
  // Refuse obviously oversized bodies before reading them into memory.
  const declared = Number(request.headers.get("content-length") ?? 0);
  if (declared > MAX_UPLOAD_BYTES + 1024 * 1024) {
    return jsonError(`The file is too large. The limit is ${MAX_UPLOAD_MB} MB.`, 413);
  }

  let form: FormData;
  try {
    form = await request.formData();
  } catch {
    return jsonError("The upload must be sent as multipart form data.", 400);
  }

  const file = form.get("file");
  if (!(file instanceof File)) return jsonError("Choose a file to upload.", 400);

  const problem = checkUpload(file);
  if (problem) return jsonError(problem, file.size > MAX_UPLOAD_BYTES ? 413 : 400);

  const upstream = new FormData();
  upstream.append("file", file, file.name);
  return proxy("/v1/documents", { method: "POST", body: upstream });
}
