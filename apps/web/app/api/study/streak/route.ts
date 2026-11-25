import { forwardRead } from "@/lib/proxy";

export async function GET(request: Request) {
  return forwardRead(request, "/study/streak");
}
