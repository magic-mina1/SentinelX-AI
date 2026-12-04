export type UserRole = 'analyst' | 'manager' | 'admin' | 'viewer';

export interface User {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  avatar?: string;
}

export interface AuthState {
  user: User | null;
  isAuthenticated: boolean;
  login: (user: User) => void;
  logout: () => void;
}

export interface Incident {
  id: string;
  title: string;
  severity: 'low' | 'medium' | 'high' | 'critical';
  status: 'open' | 'investigating' | 'contained' | 'resolved' | 'closed';
  createdAt: string;
  updatedAt: string;
  assignedTo?: string;
  agentId?: string;
}

export interface AgentStatus {
  id: string;
  name: string;
  status: 'active' | 'idle' | 'error' | 'offline';
  lastHeartbeat?: string;
  incidentsAnalyzed: number;
}

export interface MITRETechnique {
  id: string;
  name: string;
  tactic: string;
  confidence: number;
}

export interface Evidence {
  id: string;
  type: 'log' | 'file' | 'network' | 'memory';
  source: string;
  description: string;
  timestamp: string;
}

export interface Event {
  id: string;
  timestamp: string;
  source: string;
  type: string;
  severity: 'info' | 'warning' | 'error' | 'critical';
  message: string;
}