import { forwardWrite } from "@/lib/proxy";

export async function PATCH(request: Request, ctx: { params: Promise<{ id: string }> }) {
  const { id } = await ctx.params;
  if (!/^\d+$/.test(id)) return Response.json({ detail: "Sessão inválida." }, { status: 400 });
  return forwardWrite(request, "PATCH", `/study/sessions/${id}`);
}
