import type {SledgeRequest} from "./types";

export function demoRequest(demo:"1"|"2"):SledgeRequest {
  const address = demo==="1" ? "1407 Brentwood St, Austin, TX 78757" : "5608 Berkman Dr, Austin, TX 78723";
  return {address, demo, mode:"agent"};
}
