export type Tag = "SOURCED" | "CALCULATED" | "ASSUMED" | "USER_PROVIDED" | "NOT_FOUND";

export type Value = {
  value: number | string | null;
  tag: Tag;
  source_url: string | null;
  formula: string | null;
  note: string | null;
};

export type Comp = {
  address: string;
  price: Value;
  sold_date: string | null;
  sqft: number;
  beds: number | null;
  baths: number | null;
  price_per_sqft: number;
  source_url: string;
  weak: boolean;
  weak_reason: string | null;
};

export type FilingDeskItem = {
  value: string | null;
  source_url?: string | null;
  note?: string | null;
};

export type FilingDesk = {
  property_id?: string | null;
  online_protest_url?: FilingDeskItem | string | null;
  online_protest_source_url?: string | null;
  mailing_address?: FilingDeskItem | string | null;
  mailing_address_source_url?: string | null;
  deadline?: FilingDeskItem | string | null;
  deadline_date?: string | null;
  deadline_source_url?: string | null;
  source_url?: string | null;
};

export type HearingPreference = "in_person" | "phone" | "affidavit";

export type PacketOwnerInfo = {
  full_name: string;
  mailing_address: string;
  phone: string;
  email: string;
  hearing_preference: HearingPreference;
};

export type PacketRequest = {
  property_id: string;
  owner: PacketOwnerInfo;
  result: SledgeResult;
};

export type PacketSection = {
  title: string;
  pages: number;
  description?: string | null;
};

export type PacketResponse = {
  filename: string;
  total_pages: number;
  sections: PacketSection[];
  pdf_url?: string | null;
  pdf_base64?: string | null;
  note?: string | null;
};

export type SledgeResult = {
  war_room?: WarRoom | null;
  subject: {
    address: string;
    property_id?: Value | string | null;
    sqft: Value;
    year_built: Value;
    beds: Value;
    baths: Value;
    lot_size: Value;
    tcad_market_value: Value;
    tcad_appraised_value: Value;
  };
  comps: Comp[];
  analysis: {
    gap_percent?: number;
    median_price_per_sqft: Value;
    indicated_value: Value;
    proposed_value: Value;
    requested_value: Value;
    tax_rate: Value;
    est_annual_savings: Value;
    worth_filing: boolean;
    homestead_cap_flag: boolean;
    homestead_cap_note: string | null;
    win_probability_band?: string | null;
  };
  defects?: string[];
  verifier_issues: string[];
  protest: {
    summary: string;
    grounds: string;
    talking_points: string[];
    how_to_file: string;
    full_text_markdown: string;
  };
  sources: { title: string; url: string }[];
  filing_desk?: FilingDesk | null;
};

export type Step = "subject" | "comps" | "math" | "verify" | "draft";

export type StreamEvent =
  | AgentEvent
  | { type: "progress"; step: Step; message: string }
  | { type: "result"; data: SledgeResult }
  | { type: "error"; message: string };

export type Notice = {
  proposed_market_value?: number;
  proposed_appraised_value?: number;
  last_year_appraised_value?: number;
  homestead?: boolean;
  sqft?: number;
  year_built?: number;
  beds?: number;
  baths?: number;
};

export type SledgeRequest = {
  mode?: "linear" | "agent";
  demo?: "1" | "2";
  address: string;
  notice?: Notice;
  tax_rate?: number;
};


export type Agent = "planner"|"comps_hunter"|"defects_hunter"|"market_hunter"|"redteam"|"judge";
export type Stats = {tool_calls:number; pages_read:number; agents:number; seconds:number};
export type AgentEvent = {
  type:"agent"; agent:Agent; action:"thinking"|"tool_call"|"found"|"attack"|"rebut"|"verdict";
  detail:string; url:string|null; stats?:Partial<Stats>;
};
export type WarRoom = {
  plan:string;
  evidence:{agent:string; claim:string; value_impact:string|number|null; number:number|string|null; source_url:string|null; quote:string; judge_score:number|null}[];
  attacks:{target_claim:string; attack:string; source_url:string|null; rebuttal:string|null; conceded:boolean}[];
  verdict:{kept_comp_addresses:string[]; win_probability_low:number; win_probability_high:number; reasoning:string};
  stats:Stats;
};

export type MailClass = "certified_return_receipt" | "certified" | "first_class";

export type MailSendRequest = {
  property_id: string;
  owner: PacketOwnerInfo;
  result: SledgeResult;
  recipient_address?: string | null;
  mail_class: MailClass;
  signature_confirmed: boolean;
};

export type MailSendResponse = {
  status: "queued" | "dry_run";
  provider: "lob_live" | "lob_test" | "dry_run";
  letter_id: string;
  tracking_number: string;
  mail_class: MailClass;
  recipient_address: string;
  return_address: string;
  total_pages: number;
  expected_delivery_date: string;
  preview_url?: string | null;
  note: string;
};
