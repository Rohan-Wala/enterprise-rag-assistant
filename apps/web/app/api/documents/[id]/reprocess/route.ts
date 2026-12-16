import { isUuid, jsonError, proxy } from "@/lib/proxy";

export const dynamic = "force-dynamic";

type Context = { params: Promise<{ id: string }> };

export async function POST(_request: Request, { params }: Context) {
  const { id } = await params;
  if (!isUuid(id)) return jsonError("Document not found.", 404);
  return proxy(`/v1/documents/${id}/reprocess`, { method: "POST" });
}
