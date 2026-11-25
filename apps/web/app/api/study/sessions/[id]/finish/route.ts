import { forwardWrite } from "@/lib/proxy";

export async function POST(request: Request, ctx: { params: Promise<{ id: string }> }) {
  const { id } = await ctx.params;
  if (!/^\d+$/.test(id)) return Response.json({ detail: "Sessão inválida." }, { status: 400 });
  return forwardWrite(request, "POST", `/study/sessions/${id}/finish`);
}
