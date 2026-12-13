"use client"

import { usePathname } from "next/navigation"
import Link from "next/link"
import { motion, AnimatePresence } from "framer-motion"
import {
  LayoutDashboard,
  Building2,
  Boxes,
  Compass,
  FileText,
  Receipt,
  Package,
  ScrollText,
  Warehouse,
  Users,
  ShoppingCart,
  Tag,
  FlaskConical,
  Factory,
  ShieldCheck,
  Box,
  Truck,
  Activity,
  LucideIcon,
  Wrench,
  History,
  Settings,
  BellRing,
  UserCog,
} from "lucide-react"

import { useUI } from "@/providers/ui-provider"
import { cn } from "@/lib/utils"
import { canDecide, canViewAnalytics, hasRole } from "@/lib/auth/roles"

export interface NavItem {
  title: string
  href: string
  icon: LucideIcon
}

export interface NavGroup {
  section: string
  items: NavItem[]
}

export const navigationGroups: NavGroup[] = [
  {
    section: "Overview",
    items: [
      {
        title: "Dashboard",
        href: "/",
        icon: LayoutDashboard,
      },
      {
        title: "Alerts",
        href: "/alerts",
        icon: BellRing,
      },
      {
        title: "Activity Log",
        href: "/activity",
        icon: History,
      },
      {
        title: "Users",
        href: "/users",
        icon: UserCog,
      },
      {
        title: "Company",
        href: "/settings/company",
        icon: Settings,
      },
    ],
  },
  {
    section: "Procurement",
    items: [
      {
        title: "Vendors",
        href: "/vendors",
        icon: Building2,
      },
      {
        title: "Raw Materials",
        href: "/raw-materials",
        icon: Boxes,
      },
      {
        title: "Material Sources",
        href: "/material-sources",
        icon: Compass,
      },
      {
        title: "Purchase Orders",
        href: "/purchase-orders",
        icon: FileText,
      },
      {
        title: "GRNs",
        href: "/grns",
        icon: Receipt,
      },
    ],
  },
  {
    section: "Inventory",
    items: [
      {
        title: "Inventory Stock",
        href: "/inventory",
        icon: Package,
      },
      {
        title: "Finished Stock",
        href: "/stock",
        icon: Boxes,
      },
      {
        title: "Rework Operations",
        href: "/stock/rework",
        icon: Wrench,
      },
      {
        title: "Stock Ledger",
        href: "/inventory/ledger",
        icon: ScrollText,
      },
      {
        title: "Warehouses",
        href: "/warehouses",
        icon: Warehouse,
      },
    ],
  },
  {
    section: "Sales",
    items: [
      {
        title: "Customers",
        href: "/customers",
        icon: Users,
      },
      {
        title: "Sales Orders",
        href: "/sales",
        icon: ShoppingCart,
      },
      {
        title: "Products Catalog",
        href: "/products",
        icon: Tag,
      },
      {
        title: "Dev Samples",
        href: "/development-samples",
        icon: FlaskConical,
      },
    ],
  },
  {
    section: "Production & Fulfillment",
    items: [
      {
        title: "Production",
        href: "/production",
        icon: Factory,
      },
      {
        title: "Inspection",
        href: "/inspection",
        icon: ShieldCheck,
      },
      {
        title: "Packing Hub",
        href: "/packing",
        icon: Box,
      },
      {
        title: "Dispatch",
        href: "/dispatch",
        icon: Truck,
      },
      {
        title: "Invoices",
        href: "/invoices",
        icon: ScrollText,
      },
    ],
  },
]

/**
 * Navigation for a role. Every operational area stays visible (the backend
 * limits what each role may change); the overview entry is the analytics
 * dashboard for board/admin and a role workspace for everyone else.
 */
const ANALYTICS_ONLY = new Set(["/activity"])

// Invoice drafts and payment status carry prices: manager and above.
const MANAGER_ONLY = new Set(["/invoices"])

// User management: admin only (D6).
const ADMIN_ONLY = new Set(["/users"])

export function getNavigationGroups(role?: string): NavGroup[] {
  if (canViewAnalytics(role)) {
    if (hasRole(role, "admin")) return navigationGroups
    return navigationGroups.map((group) => ({ ...group, items: group.items.filter((item) => !ADMIN_ONLY.has(item.href)) }))
  }
  const hidden = new Set([...ANALYTICS_ONLY, ...ADMIN_ONLY, ...(canDecide(role) ? [] : MANAGER_ONLY)])
  // Analytics and audit pages (D5) are board/admin only.
  return navigationGroups.map((group) => ({
    ...group,
    items: group.items
      .filter((item) => !hidden.has(item.href))
      .map((item) =>
        item.href === "/" ? { ...item, title: "Home" } : item
      ),
  }))
}

export function Sidebar({ role }: { role?: string }) {
  const { sidebarCollapsed, toggleSidebar } = useUI()
  const groups = getNavigationGroups(role)
  const pathname = usePathname()

  const isItemActive = (href: string) => {
    if (href === "/") {
      return pathname === "/"
    }
    if (href === "/stock") {
      return pathname === "/stock" || (pathname.startsWith("/stock/") && !pathname.startsWith("/stock/rework"))
    }
    return pathname.startsWith(href)
  }

  return (
    <motion.aside
      animate={{
        width: sidebarCollapsed ? 80 : 280,
      }}
      transition={{
        type: "spring",
        stiffness: 260,
        damping: 30,
      }}
      className="fixed left-0 top-0 z-50 hidden h-screen border-r border-white/5 bg-[#081120]/95 backdrop-blur-2xl md:flex md:flex-col overflow-hidden"
    >
      {/* Background Ambient Glow */}
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_top,rgba(132,204,22,0.08),transparent_40%)]" />

      {/* Top Header / Brand Row */}
      <div className="relative z-10 shrink-0 px-4 pt-5 pb-4 border-b border-white/5">
        <div
          className={cn(
            "flex items-center",
            sidebarCollapsed ? "justify-center" : "justify-start"
          )}
        >
          {/* V Brand Icon as Toggle Button */}
          <button
            type="button"
            onClick={toggleSidebar}
            title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            className={cn(
              "group flex items-center gap-3 overflow-hidden text-left focus:outline-none rounded-2xl transition-all duration-200",
              sidebarCollapsed ? "justify-center" : "w-full"
            )}
          >
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-lime-400 font-black text-black text-lg shadow-[0_0_24px_rgba(132,255,0,0.22)] transition-transform duration-200 group-hover:scale-105 group-active:scale-95 cursor-pointer">
              V
            </div>

            <AnimatePresence initial={false}>
              {!sidebarCollapsed && (
                <motion.div
                  initial={{ opacity: 0, width: 0 }}
                  animate={{ opacity: 1, width: "auto" }}
                  exit={{ opacity: 0, width: 0 }}
                  transition={{ duration: 0.2 }}
                  className="overflow-hidden whitespace-nowrap"
                >
                  <h1 className="text-base font-bold tracking-tight text-white group-hover:text-lime-400 transition-colors">
                    ERP-Veritas
                  </h1>
                  <p className="text-xs text-zinc-500 font-medium">
                    Industrial Operations
                  </p>
                </motion.div>
              )}
            </AnimatePresence>
          </button>
        </div>
      </div>

      {/* Middle Navigation - Scrollable Area */}
      <div className="relative z-10 flex-1 overflow-y-auto overflow-x-hidden px-3 py-4 sidebar-scroll space-y-5">
        {groups.map((group) => (
          <div key={group.section} className="space-y-1">
            {/* Section Heading or Minimal Divider */}
            {sidebarCollapsed ? (
              <div className="py-1">
                <div className="h-[1px] w-6 mx-auto bg-white/10" />
              </div>
            ) : (
              <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-500 select-none">
                {group.section}
              </p>
            )}

            {/* Nav Items */}
            <div className="space-y-1">
              {group.items.map((item) => {
                const active = isItemActive(item.href)
                const Icon = item.icon

                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={cn(
                      "group relative flex items-center rounded-xl transition-all duration-150 select-none",
                      sidebarCollapsed
                        ? "h-11 w-11 mx-auto justify-center"
                        : "h-10 px-3 gap-3",
                      active
                        ? "bg-lime-400/15 text-lime-400 font-medium border border-lime-400/30 shadow-[0_0_16px_rgba(132,255,0,0.12)]"
                        : "text-zinc-400 hover:text-zinc-100 hover:bg-white/[0.05]"
                    )}
                  >
                    {/* Minimalist Icon */}
                    <Icon
                      className={cn(
                        "h-4 w-4 shrink-0 transition-colors duration-150",
                        active
                          ? "text-lime-400"
                          : "text-zinc-400 group-hover:text-white"
                      )}
                    />

                    {/* Nav Item Title (Expanded Mode) */}
                    {!sidebarCollapsed && (
                      <span className="truncate text-sm tracking-normal">
                        {item.title}
                      </span>
                    )}

                    {/* Floating Tooltip (Collapsed Mode) */}
                    {sidebarCollapsed && (
                      <div className="pointer-events-none absolute left-[calc(100%+12px)] top-1/2 -translate-y-1/2 z-50 hidden md:group-hover:flex items-center px-3 py-1.5 rounded-lg bg-[#0c1322] text-xs font-medium text-white whitespace-nowrap shadow-2xl border border-white/10 opacity-0 group-hover:opacity-100 transition-opacity duration-150">
                        {item.title}
                        {/* Tooltip Arrow */}
                        <div className="absolute right-full top-1/2 -translate-y-1/2 border-[5px] border-transparent border-r-[#0c1322]" />
                      </div>
                    )}
                  </Link>
                )
              })}
            </div>
          </div>
        ))}
      </div>

      {/* Footer / System Status */}
      <div className="relative z-10 shrink-0 p-3 border-t border-white/5 bg-[#081120]/80">
        {sidebarCollapsed ? (
          <div
            title="System Operational: Veritas Core Online"
            className="flex h-10 w-10 mx-auto items-center justify-center rounded-xl bg-lime-400/10 text-lime-400 border border-lime-400/20"
          >
            <Activity className="h-4 w-4 animate-pulse" />
          </div>
        ) : (
          <div className="flex items-center justify-between rounded-xl border border-white/5 bg-white/[0.02] p-2.5">
            <div className="flex items-center gap-2.5 overflow-hidden">
              <span className="relative flex h-2 w-2 shrink-0">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-lime-400 opacity-75" />
                <span className="relative inline-flex rounded-full h-2 w-2 bg-lime-400" />
              </span>
              <div className="overflow-hidden whitespace-nowrap">
                <p className="text-xs font-semibold text-zinc-300">
                  System Online
                </p>
                <p className="text-[10px] text-zinc-500 truncate">
                  ERP Core v2.4 Active
                </p>
              </div>
            </div>
          </div>
        )}
      </div>
    </motion.aside>
  )
}