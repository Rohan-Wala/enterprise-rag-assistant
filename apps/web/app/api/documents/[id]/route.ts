import { isUuid, jsonError, proxy } from "@/lib/proxy";

export const dynamic = "force-dynamic";

type Context = { params: Promise<{ id: string }> };

export async function GET(_request: Request, { params }: Context) {
  const { id } = await params;
  if (!isUuid(id)) return jsonError("Document not found.", 404);
  return proxy(`/v1/documents/${id}`);
}

export async function DELETE(_request: Request, { params }: Context) {
  const { id } = await params;
  if (!isUuid(id)) return jsonError("Document not found.", 404);
  return proxy(`/v1/documents/${id}`, { method: "DELETE" });
}
