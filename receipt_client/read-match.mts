import type { Client } from "openapi-fetch";
import type { paths } from "./payment.d.ts";

export const route = "/payments/{key}/match";
type Responses = paths[typeof route]["post"]["responses"];
type Pending = Responses[202]["content"]["application/json"];
type Completed = Responses[200]["content"]["application/json"];
type Approval = Pick<Pending, "id" | "revision" | "inputSha256"> & { invoiceCount: number };
type Match = Pending | (Completed & { result: { minimumInvoices: number | null } });

// Use the signed-in owner's saved approval. The GET must authorize every read.
export async function readMatch(client: Client<paths>, approval: Approval): Promise<Match> {
  if (!Number.isSafeInteger(approval.invoiceCount) || approval.invoiceCount < 1 || approval.invoiceCount > 100) {
    throw Error("Check the invoice count in the original approval");
  }
  const { data, response } = await client.GET(route, {
    params: { path: { key: approval.id } }, cache: "no-store", redirect: "error",
  });
  if (response.status !== 200 || !data ||
      response.headers.get("content-type")?.split(";")[0] !== "application/json") {
    throw Error("Receipt unavailable " + response.status);
  }
  if (data.id !== approval.id || data.revision !== approval.revision ||
      data.inputSha256 !== approval.inputSha256) {
    throw Error("Receipt differs from the original approval");
  }
  if (data.state === "pending" && !("result" in data)) return data;
  if (data.state !== "succeeded") throw Error("Unexpected receipt state");

  // FastAPI declares result as a dictionary. Validate the invoice answer separately.
  const count = data.result?.minimumInvoices;
  if (count !== null && (typeof count !== "number" || !Number.isSafeInteger(count) ||
      count < 1 || count > approval.invoiceCount)) {
    throw Error("Invalid invoice count");
  }
  return { ...data, result: { minimumInvoices: count } };
}
