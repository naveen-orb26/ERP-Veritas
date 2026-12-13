import "server-only"

import { authenticatedFetch } from "@/lib/api/server-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

// Matches company/serializers.py (CompanyProfileSerializer).
export interface CompanyProfile {
  legal_name: string
  trade_name: string
  gstin: string
  pan_number: string
  state: string
  state_code: string
  billing_address: string
  shipping_address: string
  phone: string
  email: string
  /** Days before an invoice falls due that a payment reminder opens. */
  payment_reminder_days: number
  /** Month (1-12) the financial year starts; dashboard "This financial year". */
  financial_year_start_month: number
  updated_at: string | null
  updated_by_email: string | null
}

export async function getCompanyProfile(): Promise<CompanyProfile> {
  const response = await authenticatedFetch(`${API_BASE_URL}/api/company-profile/`)
  if (!response.ok) {
    throw new Error(`Company profile fetch failed: ${response.status}`)
  }
  return response.json()
}

export type CompanyProfileChange = import("./generated-types").CompanyProfileChangeSerializer

/** Owner/admin approval history, newest first (board and admin only). */
export async function getCompanyProfileChanges(): Promise<CompanyProfileChange[]> {
  const response = await authenticatedFetch(`${API_BASE_URL}/api/company-profile/changes/`)
  if (!response.ok) return []
  const data = await response.json()
  return Array.isArray(data) ? data : data.results ?? []
}

export interface SetupItem {
  key: string
  title: string
  done: boolean
  detail: string
  link: string
}

export interface SetupStatus {
  complete: boolean
  items: SetupItem[]
  pending_company_change: { id: number; proposed_by: string; proposed_by_role: "board" | "admin" } | null
}

/** What still has to be entered before real use (board and admin only). */
export async function getSetupStatus(): Promise<SetupStatus | null> {
  const response = await authenticatedFetch(`${API_BASE_URL}/api/setup-status/`)
  if (!response.ok) return null
  return response.json()
}
