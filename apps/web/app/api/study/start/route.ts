import { forwardWrite } from "@/lib/proxy";

export async function POST(request: Request) {
  return forwardWrite(request, "POST", "/study/sessions/start");
}
