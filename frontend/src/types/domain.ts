export const ALL_CONNECTION_STATUSES = [
  "REQUEST_SENT",
  "ALREADY_CONNECTED",
  "USER_NOT_FOUND",
  "COLLEGE_MISMATCH",
  "COLLEGE_UNVERIFIED",
  "MUTUAL_CONNECTION_FAILED",
  "MUTUAL_CONNECTION_UNVERIFIED",
  "SKIPPED",
  "REQUEST_PENDING",
  "REQUEST_FAILED",
  "STATUS_UNVERIFIED",
  "MANUAL_REVIEW_REQUIRED",
] as const;

export type ConnectionStatus = (typeof ALL_CONNECTION_STATUSES)[number];

export type MutualRuleType =
  | "UNCONFIGURED"
  | "MINIMUM_COUNT"
  | "AT_LEAST_ONE"
  | "MANUAL_VERIFY"
  | "BYPASS_WITH_CONFIRMATION";

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface ProfileDTO {
  id: string;
  email: string;
  full_name: string | null;
  role: "student" | "admin";
  college_id: string | null;
  college_name: string | null;
  department: string | null;
  graduation_year: number | null;
  linkedin_profile_url: string | null;
  is_active: boolean;
  preferences: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface NetworkingSettingsDTO {
  user_id: string;
  mutual_rule_type: MutualRuleType;
  min_mutual_connections: number | null;
  require_manual_review: boolean;
  auto_skip_mismatch: boolean;
  updated_at: string;
}

export interface DocumentDTO {
  id: string;
  original_filename: string;
  file_extension: "pdf" | "xlsx" | "xls";
  file_size_bytes: number;
  original_headers: string[];
  processing_status: string;
  total_rows_detected: number;
  valid_rows_count: number;
  invalid_rows_count: number;
  duplicate_rows_count: number;
  error_summary: string[];
  uploaded_at: string;
  processed_at: string | null;
}

export interface StudentDTO {
  id: string;
  document_id: string;
  source_row_number: number;
  original_name: string;
  normalized_name: string;
  original_college_name: string | null;
  normalized_college_name: string | null;
  resolved_college_id: string | null;
  branch: string | null;
  graduation_year: number | null;
  company_name: string | null;
  job_title: string | null;
  source_email: string | null;
  source_linkedin_url: string | null;
  raw_row_data: Record<string, string>;
  extraction_method: string;
  validation_status: string;
  validation_errors: string[];
  is_duplicate_flagged: boolean;
  user_approved: boolean;
}

export interface MatchDTO {
  id: string;
  student_id: string;
  linkedin_profile_id: string | null;
  college_match_status: "MATCHED" | "COLLEGE_MISMATCH" | "COLLEGE_UNVERIFIED" | "NOT_EVALUATED";
  college_match_method: string;
  college_match_evidence: Record<string, unknown>;
  secondary_signals: {
    name_match?: boolean;
    branch_match?: boolean | null;
    graduation_year_match?: boolean | null;
    company_match?: boolean | null;
  };
  matching_decision: string;
  decision_reason: string | null;
  user_review_status: "PENDING_REVIEW" | "APPROVED" | "REJECTED";
  evaluated_at: string;
}

export interface ConnectionRequestDTO {
  id: string;
  student_id: string;
  match_id: string | null;
  linkedin_profile_id: string | null;
  existing_connection_status: string;
  connection_status: ConnectionStatus;
  action_mode: string;
  provider_reference_id: string | null;
  message_draft: string | null;
  confirmed_by_user: boolean;
  confirmed_at: string | null;
  sent_at: string | null;
  skip_or_failure_reason: string | null;
  updated_at: string;
}

export interface ConnectionHistoryDTO {
  id: string;
  previous_status: string | null;
  new_status: string;
  reason: string | null;
  actor_type: string;
  created_at: string;
}

export interface ExcelReportDTO {
  id: string;
  document_id: string;
  filename: string;
  total_students: number;
  summary_counts: Record<string, number>;
  report_version: number;
  generated_at: string;
}

export interface DocumentStatsDTO {
  document_id: string;
  total_students: number;
  status_counts: Record<ConnectionStatus, number>;
}

export interface CollegeDTO {
  id: string;
  canonical_name: string;
  normalized_name: string;
  short_code: string | null;
  city: string | null;
  state: string | null;
  aliases: { id: string; alias_name: string; normalized_alias: string }[];
}
