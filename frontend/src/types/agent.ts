export type AgentMode = "agent" | "ask";

export interface DiscoveredCapabilityDTO {
  capability_id: string;
  name: string;
  description: string;
  module: string;
  page: string;
  route_path: string | null;
  action_type: string;
  target: string;
  component_id: string | null;
  requires_confirmation: boolean;
  risk_level: string;
  version: number;
  same_route: boolean;
  score: number;
  matched_terms: string[];
}

export interface ToolCallTraceDTO {
  tool: string;
  args: Record<string, unknown>;
  result_count?: number;
  status: string;
  error?: string;
}

export interface ConversationDTO {
  id: string;
  user_id: string;
  title: string;
  last_page: string | null;
  last_module: string | null;
  status: string;
  last_message_at: string;
  created_at: string;
}

export interface SelectedCapabilityDetailDTO {
  capability_id: string;
  name: string;
  description: string;
  module: string;
  page: string;
  route_path: string | null;
  action_type: string;
  target: string;
  component_id: string | null;
  handler_key: string | null;
  input_schema: Record<string, unknown>;
  required_permissions: string[];
  requires_confirmation: boolean;
  risk_level: string;
  status: string;
  version: number;
  same_route: boolean;
  needs_navigation: boolean;
  planned_steps: string[];
}

export interface UIActionInstructionDTO {
  action_id: string;
  capability_id: string;
  capability_version: number;
  action_type:
  | "NAVIGATE"
  | "OPEN_MODAL"
  | "CLOSE_MODAL"
  | "OPEN_DRAWER"
  | "SELECT_TAB"
  | "OPEN_PANEL"
  | "DISPLAY_FORM";
  route_path: string | null;
  target: string;
  component_id: string | null;
  payload: Record<string, unknown>;
  same_route?: boolean;
}

export interface PendingApprovalDTO {
  approval_id: string;
  capability_id: string;
  name: string;
  version: number;
  risk_level: string;
  proposed_arguments: Record<string, unknown>;
  reason: string;
  status: string;
  expires_at: string;
}

export interface AgentMessageDTO {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "tool" | "system";
  content: string;
  structured_payload: {
    mode?: AgentMode;
    discovered_capabilities?: DiscoveredCapabilityDTO[];
    selected_capability?: SelectedCapabilityDetailDTO | null;
    ui_actions?: UIActionInstructionDTO[];
    domain_results?: Record<string, unknown>[];
    pending_approval?: PendingApprovalDTO | null;
    tool_calls?: ToolCallTraceDTO[];
    current_page?: string;
  };
  created_at: string;
}

export interface AgentChatResponseDTO {
  conversation_id: string;
  mode: AgentMode;
  reply: string;
  discovered_capabilities: DiscoveredCapabilityDTO[];
  selected_capability: SelectedCapabilityDetailDTO | null;
  ui_actions: UIActionInstructionDTO[];
  domain_results: Record<string, unknown>[];
  pending_approval: PendingApprovalDTO | null;
  tool_calls: ToolCallTraceDTO[];
  assistant_message_id: string;
}
