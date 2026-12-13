"use client"

import { useRouter } from "next/navigation"
import { FormEvent, useState } from "react"

import type { UserSerializer } from "@/lib/api/generated-types"
import { createUser, setUserPassword, unlockUser, updateUser, type Role } from "@/lib/api/users-client"

const ROLES: { value: Role; label: string; hint: string }[] = [
  { value: "admin", label: "Admin", hint: "Everything, incl. users" },
  { value: "board", label: "Board (owner)", hint: "Manager rights + dashboard and activity log" },
  { value: "manager", label: "Manager", hint: "Decisions, approvals, prices" },
  { value: "staff", label: "Staff", hint: "Data entry; no prices or analytics" },
]

const inputClass =
  "w-full rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-zinc-500 focus:border-lime-400/60 focus:outline-none"

function formatDate(value: string | null) {
  return value ? new Date(value).toLocaleString() : "Never"
}

function CreateUserForm({ onDone }: { onDone: (text: string) => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const password = String(form.get("password") ?? "")
    if (password !== String(form.get("confirm") ?? "")) {
      setError("The two passwords do not match.")
      return
    }
    setBusy(true)
    setError("")
    try {
      const user = await createUser({
        email: String(form.get("email") ?? "").trim(),
        full_name: String(form.get("full_name") ?? "").trim(),
        role: String(form.get("role")) as Role,
        password,
      })
      event.currentTarget?.reset()
      onDone(`Created ${user.email}. Share the initial password with them securely.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the user.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="grid gap-3 rounded-2xl border border-white/10 bg-white/[0.03] p-5 sm:grid-cols-2 xl:grid-cols-5">
      <h2 className="text-base font-semibold sm:col-span-2 xl:col-span-5">Add a user</h2>
      <input name="email" type="email" required placeholder="Email (sign-in)" className={inputClass} autoComplete="off" />
      <input name="full_name" placeholder="Full name" className={inputClass} />
      <select name="role" defaultValue="staff" className={inputClass}>
        {ROLES.map((role) => (
          <option key={role.value} value={role.value}>
            {role.label}
          </option>
        ))}
      </select>
      <input name="password" type="password" required placeholder="Initial password" className={inputClass} autoComplete="new-password" />
      <input name="confirm" type="password" required placeholder="Repeat password" className={inputClass} autoComplete="new-password" />
      <div className="flex items-center justify-between gap-3 sm:col-span-2 xl:col-span-5">
        <p className="text-xs text-zinc-500">
          At least 8 characters, not too common or too similar to the email. Django admin access follows the role (admins only).
        </p>
        <button type="submit" disabled={busy} className="rounded-lg bg-lime-500 px-4 py-2 text-sm font-semibold text-black disabled:opacity-50">
          {busy ? "Creating…" : "Create user"}
        </button>
      </div>
      {error && <p className="text-sm text-rose-300 sm:col-span-2 xl:col-span-5">{error}</p>}
    </form>
  )
}

function UserRow({ user, isMe, onDone }: { user: UserSerializer; isMe: boolean; onDone: (text: string) => void }) {
  const [mode, setMode] = useState<"" | "edit" | "password">("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  async function run(action: () => Promise<unknown>, text: string) {
    setBusy(true)
    setError("")
    try {
      await action()
      setMode("")
      onDone(text)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.")
    } finally {
      setBusy(false)
    }
  }

  function saveEdit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    run(
      () =>
        updateUser(user.id, {
          full_name: String(form.get("full_name") ?? "").trim(),
          role: String(form.get("role")) as Role,
        }),
      `Saved ${user.email}.`
    )
  }

  function savePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const password = String(form.get("password") ?? "")
    if (password !== String(form.get("confirm") ?? "")) {
      setError("The two passwords do not match.")
      return
    }
    run(() => setUserPassword(user.id, password), `New password set for ${user.email}; they were signed out everywhere.`)
  }

  return (
    <tr className={user.is_active ? "" : "opacity-60"}>
      <td className="px-4 py-3 align-top">
        <div className="text-zinc-100">{user.full_name || "—"}</div>
        <div className="text-xs text-zinc-400">
          {user.email}
          {isMe && " (you)"}
        </div>
      </td>
      <td className="px-4 py-3 align-top text-zinc-200">{user.role_display}</td>
      <td className="px-4 py-3 align-top">
        {user.is_active ? (
          <span className="rounded-full bg-lime-500/15 px-2 py-0.5 text-xs text-lime-300">Active</span>
        ) : (
          <span className="rounded-full bg-zinc-500/20 px-2 py-0.5 text-xs text-zinc-300">Deactivated</span>
        )}
        {user.is_locked && <div className="mt-1 text-xs text-rose-300">Locked after failed sign-ins</div>}
      </td>
      <td className="px-4 py-3 align-top text-xs text-zinc-400">{formatDate(user.last_login)}</td>
      <td className="px-4 py-3 align-top">
        {mode === "edit" && (
          <form onSubmit={saveEdit} className="flex flex-wrap items-center gap-2">
            <input name="full_name" defaultValue={user.full_name} placeholder="Full name" className={`${inputClass} w-40`} />
            <select name="role" defaultValue={user.role} disabled={isMe} className={`${inputClass} w-40`}>
              {ROLES.map((role) => (
                <option key={role.value} value={role.value}>
                  {role.label}
                </option>
              ))}
            </select>
            <button type="submit" disabled={busy} className="rounded-md bg-lime-500 px-3 py-1.5 text-xs font-semibold text-black disabled:opacity-50">
              Save
            </button>
            <button type="button" onClick={() => setMode("")} className="px-1 text-xs text-zinc-400">
              Cancel
            </button>
          </form>
        )}
        {mode === "password" && (
          <form onSubmit={savePassword} className="flex flex-wrap items-center gap-2">
            <input name="password" type="password" required placeholder="New password" autoComplete="new-password" className={`${inputClass} w-40`} />
            <input name="confirm" type="password" required placeholder="Repeat" autoComplete="new-password" className={`${inputClass} w-32`} />
            <button type="submit" disabled={busy} className="rounded-md bg-lime-500 px-3 py-1.5 text-xs font-semibold text-black disabled:opacity-50">
              Set password
            </button>
            <button type="button" onClick={() => setMode("")} className="px-1 text-xs text-zinc-400">
              Cancel
            </button>
          </form>
        )}
        {mode === "" && (
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => setMode("edit")} className="rounded-md border border-white/10 px-2 py-1 text-xs text-zinc-200 hover:bg-white/5">
              Edit
            </button>
            <button type="button" onClick={() => setMode("password")} className="rounded-md border border-white/10 px-2 py-1 text-xs text-zinc-200 hover:bg-white/5">
              Set password
            </button>
            {user.is_locked && (
              <button
                type="button"
                disabled={busy}
                onClick={() => run(() => unlockUser(user.id), `${user.email} can sign in again.`)}
                className="rounded-md border border-white/10 px-2 py-1 text-xs text-zinc-200 hover:bg-white/5"
              >
                Unlock
              </button>
            )}
            {!isMe && (
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  const verb = user.is_active ? "Deactivate" : "Reactivate"
                  if (window.confirm(`${verb} ${user.email}?${user.is_active ? " They will be signed out and cannot sign in." : ""}`)) {
                    run(() => updateUser(user.id, { is_active: !user.is_active }), `${verb}d ${user.email}.`)
                  }
                }}
                className="rounded-md px-2 py-1 text-xs text-zinc-400 hover:text-zinc-200"
              >
                {user.is_active ? "Deactivate" : "Reactivate"}
              </button>
            )}
          </div>
        )}
        {error && <p className="mt-1 text-xs text-rose-300">{error}</p>}
      </td>
    </tr>
  )
}

export function UsersManager({ users, currentUserId }: { users: UserSerializer[]; currentUserId?: number }) {
  const router = useRouter()
  const [notice, setNotice] = useState("")

  function done(text: string) {
    setNotice(text)
    router.refresh()
  }

  return (
    <div className="space-y-6">
      <CreateUserForm onDone={done} />
      {notice && <p className="text-sm text-lime-300">{notice}</p>}
      <div className="overflow-x-auto rounded-2xl border border-white/10">
        <table className="min-w-full divide-y divide-white/10 text-sm">
          <thead className="bg-white/[0.03] text-left text-xs uppercase tracking-wide text-zinc-400">
            <tr>
              <th className="px-4 py-3 font-medium">User</th>
              <th className="px-4 py-3 font-medium">Role</th>
              <th className="px-4 py-3 font-medium">Status</th>
              <th className="px-4 py-3 font-medium">Last sign-in</th>
              <th className="px-4 py-3 font-medium">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/5">
            {users.map((user) => (
              <UserRow key={user.id} user={user} isMe={user.id === currentUserId} onDone={done} />
            ))}
          </tbody>
        </table>
      </div>
      <div className="grid gap-2 text-xs text-zinc-500 sm:grid-cols-2">
        {ROLES.map((role) => (
          <p key={role.value}>
            <span className="text-zinc-300">{role.label}</span>: {role.hint}
          </p>
        ))}
      </div>
    </div>
  )
}
