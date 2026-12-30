export type JobStatus = "PENDING" | "ASSIGNED" | "IN_TRANSIT" | "COMPLETED" | "CANCELLED";
export type DriverStatus = "AVAILABLE" | "ON_JOB" | "OFF_DUTY";
export type Role = "ADMIN" | "DISPATCHER" | "VIEWER";

export interface Session { access_token: string; tenant_name: string; role: Role }
export interface Job { id: string; reference: string; delivery_address: string; weight_kg: number; status: JobStatus }
export interface Summary {
  total_jobs: number; pending_jobs: number; completed_jobs: number;
  drivers_by_status: Record<DriverStatus, number>;
}
export interface Driver { id: string; full_name: string; status: DriverStatus }
export interface Vehicle { id: string; registration: string; capacity_kg: number }
export interface Customer { id: string; name: string }
export interface Allocation {
  id: string; job_id: string; job_reference: string; job_status: JobStatus; customer_name: string;
  driver_name: string; vehicle_registration: string; status: string; allocated_at: string;
}
export interface DeliveryNote {
  delivery_note_number: string | null; job_reference: string | null; customer_name: string | null;
  delivery_address: string | null; delivery_date: string | null; total_weight_kg: number | null;
  received_by: string | null; signature_present: boolean | null; confidence: "high" | "medium" | "low";
}
export interface Issue { severity: "error" | "warning"; field: string; message: string }
export interface Doc {
  id: string; filename: string; extractor: string; extracted: DeliveryNote | null; issues: Issue[];
  status: "NEEDS_REVIEW" | "FAILED" | "APPROVED" | "REJECTED";
}
