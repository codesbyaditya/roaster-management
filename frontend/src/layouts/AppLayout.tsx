import React, { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  LayoutDashboard,
  Users,
  Layers,
  Store,
  Workflow,
  GitBranch,
  CalendarDays,
  CalendarOff,
  AlertTriangle,
  BarChart3,
  Settings,
  Menu,
  X,
  ShieldCheck,
  Bell,
  CheckCheck,
  LogOut,
} from "lucide-react";
import { api } from "@/services/api";
import { useAuth } from "@/contexts/AuthContext";
import type { UserRole } from "@/types";
import { cn } from "@/utils/cn";

const ROLE_LABELS: Record<UserRole, string> = {
  operations_manager: "Operations Manager",
  pod_lead: "Pod Lead",
  employee: "Employee",
};

const NAV_ITEMS: Array<{
  label: string;
  to: string;
  icon: any;
  roles: UserRole[];
}> = [
  { label: "Dashboard", to: "/", icon: LayoutDashboard, roles: ["operations_manager", "pod_lead", "employee"] },
  { label: "Employees", to: "/employees", icon: Users, roles: ["operations_manager", "pod_lead"] },
  { label: "Pods & Teams", to: "/pods", icon: Layers, roles: ["operations_manager", "pod_lead"] },
  { label: "Brands", to: "/brands", icon: Store, roles: ["operations_manager", "pod_lead"] },
  { label: "Processes", to: "/processes", icon: Workflow, roles: ["operations_manager", "pod_lead"] },
  { label: "Assignments", to: "/assignments", icon: GitBranch, roles: ["operations_manager", "pod_lead"] },
  { label: "Monthly Roster", to: "/roster", icon: CalendarDays, roles: ["operations_manager", "pod_lead", "employee"] },
  { label: "Leaves & Availability", to: "/leaves", icon: CalendarOff, roles: ["operations_manager", "pod_lead", "employee"] },
  { label: "Conflicts", to: "/conflicts", icon: AlertTriangle, roles: ["operations_manager", "pod_lead"] },
  { label: "Reports", to: "/reports", icon: BarChart3, roles: ["operations_manager", "pod_lead", "employee"] },
  { label: "Settings", to: "/settings", icon: Settings, roles: ["operations_manager", "pod_lead"] },
];

export function AppLayout() {
  const qc = useQueryClient();
  const { user, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);

  const visibleNav = NAV_ITEMS.filter((item) =>
    user ? item.roles.includes(user.role) : false
  );

  const { data: notifications = [] } = useQuery({
    queryKey: ["notifications"],
    queryFn: () => api.getNotifications(false),
    refetchInterval: 20_000,
  });

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const markReadMut = useMutation({
    mutationFn: api.markNotificationRead,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  });

  const markAllMut = useMutation({
    mutationFn: api.markAllNotificationsRead,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  });

  const sidebarContent = (
    <div className="flex flex-col h-full bg-navy-900 text-slate-200">
      <div className="px-5 py-4 border-b border-navy-700 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center text-white shadow-sm">
            <ShieldCheck className="w-4 h-4" />
          </div>
          <div>
            <div className="text-sm font-bold text-white tracking-wide">RosterIQ</div>
            <div className="text-[11px] text-slate-400">Workforce Operations</div>
          </div>
        </div>
        <button
          onClick={() => setMobileOpen(false)}
          className="lg:hidden text-slate-400 hover:text-white"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        {visibleNav.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-3 px-3 py-2 rounded-md text-sm font-medium transition-colors",
                  isActive
                    ? "bg-blue-600 text-white shadow-sm"
                    : "text-slate-300 hover:bg-navy-800 hover:text-white"
                )
              }
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
      </nav>

      <div className="px-4 py-3 border-t border-navy-700 text-xs text-slate-400">
        <div className="font-medium text-slate-200 truncate">{user?.full_name}</div>
        <div className="mt-0.5 text-[11px] text-blue-300">
          {user ? ROLE_LABELS[user.role] : ""}
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-slate-50">
      <aside className="hidden lg:block w-60 shrink-0 border-r border-navy-950 sticky top-0 h-screen print:hidden">
        {sidebarContent}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-64 h-full">{sidebarContent}</div>
          <div
            className="flex-1 bg-slate-950/50"
            onClick={() => setMobileOpen(false)}
          />
        </div>
      )}

      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 bg-white border-b border-slate-200 px-4 lg:px-6 flex items-center justify-between sticky top-0 z-30 print:hidden">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-1.5 rounded-md text-slate-600 hover:bg-slate-100"
            >
              <Menu className="w-5 h-5" />
            </button>
            <span className="text-xs font-medium text-slate-500 uppercase tracking-wider">
              D2C Operations &amp; Workforce Planning
            </span>
          </div>
          <div className="flex items-center gap-3">
            {/* In-App Notification Centre */}
            <div className="relative">
              <button
                onClick={() => setNotifOpen((v) => !v)}
                className="relative p-2 rounded-md text-slate-600 hover:bg-slate-100 border border-slate-200"
                title="Notifications"
              >
                <Bell className="w-4 h-4" />
                {unreadCount > 0 && (
                  <span className="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 rounded-full bg-rose-600 text-white text-[10px] font-bold flex items-center justify-center">
                    {unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-96 max-w-[90vw] bg-white rounded-xl border border-slate-200 shadow-xl z-50 overflow-hidden">
                  <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
                    <span className="text-xs font-semibold text-slate-900">
                      Notifications ({unreadCount} unread)
                    </span>
                    {unreadCount > 0 && (
                      <button
                        onClick={() => markAllMut.mutate()}
                        className="text-[11px] text-blue-600 hover:underline inline-flex items-center gap-1"
                      >
                        <CheckCheck className="w-3.5 h-3.5" /> Mark all read
                      </button>
                    )}
                  </div>
                  <div className="max-h-80 overflow-y-auto divide-y divide-slate-100">
                    {notifications.length === 0 ? (
                      <div className="p-5 text-xs text-slate-400 text-center">
                        No notifications yet.
                      </div>
                    ) : (
                      notifications.map((n) => (
                        <div
                          key={n.id}
                          onClick={() => !n.is_read && markReadMut.mutate(n.id)}
                          className={`px-4 py-3 text-xs cursor-pointer hover:bg-slate-50 ${
                            n.is_read ? "opacity-65" : "bg-blue-50/30"
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-slate-900">{n.title}</span>
                            <span
                              className={`w-2 h-2 rounded-full ${
                                n.severity === "critical"
                                  ? "bg-rose-500"
                                  : n.severity === "warning"
                                    ? "bg-amber-500"
                                    : n.severity === "success"
                                      ? "bg-emerald-500"
                                      : "bg-blue-500"
                              }`}
                            />
                          </div>
                          <p className="text-slate-600 mt-0.5 leading-relaxed">{n.message}</p>
                          <div className="text-[10px] text-slate-400 mt-1">
                            {new Date(n.created_at).toLocaleString()}
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            <span className="hidden sm:inline-flex items-center gap-1.5 text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 px-2.5 py-1 rounded-full font-medium">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
              Engine Ready
            </span>
            <div className="text-xs text-right hidden md:block">
              <div className="font-medium text-slate-800">{user?.full_name}</div>
              <div className="text-slate-400">{user ? ROLE_LABELS[user.role] : ""}</div>
            </div>
            <button
              onClick={() => {
                qc.clear();
                logout();
              }}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md border border-slate-200 text-xs font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              title="Sign Out"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Sign Out</span>
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-[1600px] w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
