import {
  Activity,
  AlertOctagon,
  FileSearch,
  History,
  Landmark,
  LayoutDashboard,
  Settings,
  ShieldCheck,
  UploadCloud,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  label: string;
  href: string;
  icon: LucideIcon;
  section: "operations" | "governance";
}

export const NAV_ITEMS: NavItem[] = [
  {
    label: "Dashboard",
    href: "/dashboard",
    icon: LayoutDashboard,
    section: "operations",
  },
  {
    label: "Exceptions",
    href: "/exceptions",
    icon: AlertOctagon,
    section: "operations",
  },
  {
    label: "Investigations",
    href: "/investigations",
    icon: FileSearch,
    section: "operations",
  },
  {
    label: "Ingestion",
    href: "/ingestion",
    icon: UploadCloud,
    section: "operations",
  },
  {
    label: "Data Quality",
    href: "/data-quality",
    icon: ShieldCheck,
    section: "governance",
  },
  {
    label: "Financials",
    href: "/financials",
    icon: Landmark,
    section: "governance",
  },
  {
    label: "Audit Trail",
    href: "/audit",
    icon: History,
    section: "governance",
  },
  {
    label: "Settings",
    href: "/settings",
    icon: Settings,
    section: "governance",
  },
];

export const ROUTE_LABELS: Record<string, string> = {
  dashboard: "Operations Overview",
  exceptions: "Reconciliation Exceptions",
  investigations: "Case Investigations",
  ingestion: "Source Ingestion",
  "data-quality": "Data Quality & Diagnostics",
  financials: "Financial Exposure & Ledger",
  audit: "Immutable Audit Trail",
  settings: "System & Environment",
};

export const BRAND_ICON = Activity;
