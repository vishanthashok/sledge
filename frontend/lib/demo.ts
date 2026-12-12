import type {SledgeRequest} from "./types";

export function demoRequest(demo:"1"|"2"):SledgeRequest {
  const address = demo==="1" ? "1507 Alameda Dr, Austin, TX 78704" : "2412 Jones Rd, Austin, TX 78745";
  return {address, demo, mode:"agent"};
}
