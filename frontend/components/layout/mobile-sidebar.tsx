"use client"

import { useState } from "react"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { PanelLeft } from "lucide-react"

import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet"
import { getNavigationGroups } from "@/components/layout/sidebar"
import { cn } from "@/lib/utils"

export function MobileSidebar({ role }: { role?: string }) {
  const [open, setOpen] = useState(false)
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
    <div className="md:hidden">
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetTrigger asChild>
          <button
            aria-label="Open Navigation Menu"
            className="flex items-center justify-center rounded-2xl border border-white/5 bg-white/5 p-2.5 backdrop-blur-xl transition-all duration-300 hover:bg-white/10 active:scale-95"
          >
            <PanelLeft className="h-5 w-5 text-zinc-300" />
          </button>
        </SheetTrigger>

        <SheetContent
          side="left"
          className="w-80 border-r border-white/5 bg-[#090d16]/95 backdrop-blur-2xl p-0 flex flex-col"
        >
          <SheetHeader className="sr-only">
            <SheetTitle>ERP Navigation</SheetTitle>
          </SheetHeader>

          {/* Brand Row */}
          <div className="p-5 border-b border-white/5 flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-lime-400 font-black text-black text-lg shadow-[0_0_24px_rgba(132,255,0,0.2)]">
              V
            </div>

            <div>
              <h1 className="text-base font-bold tracking-tight text-white">
                ERP-Veritas
              </h1>
              <p className="text-xs text-zinc-500 font-medium">
                Industrial Platform
              </p>
            </div>
          </div>

          {/* Navigation with smooth scroll */}
          <div className="flex-1 overflow-y-auto overflow-x-hidden p-4 sidebar-scroll space-y-6">
            {groups.map((group) => (
              <div key={group.section} className="space-y-1">
                <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-500 select-none">
                  {group.section}
                </p>

                <div className="space-y-1">
                  {group.items.map((item) => {
                    const active = isItemActive(item.href)
                    const Icon = item.icon

                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        onClick={() => setOpen(false)}
                        className={cn(
                          "flex h-10 items-center gap-3 rounded-xl px-3 text-sm font-medium transition-all",
                          active
                            ? "bg-lime-400/15 text-lime-400 border border-lime-400/30 font-semibold shadow-[0_0_16px_rgba(132,255,0,0.12)]"
                            : "text-zinc-400 hover:text-white hover:bg-white/[0.05]"
                        )}
                      >
                        <Icon
                          className={cn(
                            "h-4 w-4 shrink-0",
                            active ? "text-lime-400" : "text-zinc-400"
                          )}
                        />
                        <span className="truncate">{item.title}</span>
                      </Link>
                    )
                  })}
                </div>
              </div>
            ))}
          </div>

          {/* Footer Status */}
          <div className="p-4 border-t border-white/5 bg-[#081120]/60">
            <div className="flex items-center gap-2">
              <span className="h-2 w-2 rounded-full bg-lime-400 animate-pulse" />
              <span className="text-xs text-zinc-400">Veritas Core Online</span>
            </div>
          </div>
        </SheetContent>
      </Sheet>
    </div>
  )
}