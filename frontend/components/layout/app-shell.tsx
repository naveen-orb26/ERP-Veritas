"use client"

import { useState, useEffect } from "react"
import { motion } from "framer-motion"

import { useUI } from "@/providers/ui-provider"
import { Sidebar } from "@/components/layout/sidebar"
import { Topbar } from "@/components/layout/topbar"

type AppShellProps = {
  children: React.ReactNode
  user: {
    email: string
    role: string
  }
}

export function AppShell({
  children,
  user,
}: AppShellProps) {
  const { sidebarCollapsed } = useUI()
  const [isMobile, setIsMobile] = useState(false)

  useEffect(() => {
    const handleResize = () => {
      setIsMobile(window.innerWidth < 768)
    }
    handleResize()
    window.addEventListener("resize", handleResize)
    return () => window.removeEventListener("resize", handleResize)
  }, [])

  return (
    <div className="min-h-screen bg-[#050816] text-white">
      {/* Sidebar */}
      <Sidebar role={user.role} />

      {/* Main Layout */}
      <motion.div
        animate={{
          paddingLeft: isMobile ? 0 : (sidebarCollapsed ? 80 : 280),
        }}
        transition={{
          type: "spring",
          stiffness: 260,
          damping: 30,
        }}
        className="flex min-h-screen flex-col"
      >
        {/* Topbar */}
        <Topbar user={user} />

        {/* Content */}
        <main className="flex-1 p-4 md:p-6 2xl:p-8">
          {children}
        </main>
      </motion.div>
    </div>
  )
}