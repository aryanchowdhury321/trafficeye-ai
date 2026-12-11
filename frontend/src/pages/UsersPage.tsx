import { type FormEvent, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Trash2, X } from 'lucide-react';
import { createUserApi, deleteUserApi, listUsersApi, updateUserApi } from '../api/admin';
import { useAuthStore } from '../store/authStore';
import { useRealtimeStore } from '../store/realtimeStore';
import type { UserRole } from '../types/auth';
import { formatIST } from '../utils/format';

export function UsersPage() {
  const currentUser = useAuthStore((s) => s.user);
  const addToast = useRealtimeStore((s) => s.addToast);
  const queryClient = useQueryClient();

  const [showCreate, setShowCreate] = useState(false);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState<UserRole>('operator');

  const usersQ = useQuery({ queryKey: ['users'], queryFn: () => listUsersApi(1) });

  const createMut = useMutation({
    mutationFn: createUserApi,
    onSuccess: () => {
      setShowCreate(false);
      setFullName('');
      setEmail('');
      setPassword('');
      addToast({ title: 'User Created', variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['users'] });
    },
  });

  const updateMut = useMutation({
    mutationFn: ({ id, role: r, is_active }: { id: string; role?: UserRole; is_active?: boolean }) =>
      updateUserApi(id, { role: r, is_active }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['users'] }),
  });

  const deleteMut = useMutation({
    mutationFn: deleteUserApi,
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['users'] }),
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    createMut.mutate({ full_name: fullName, email, password, role });
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">User Management</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Manage RBAC roles (admin, operator, viewer) and account status
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreate(true)}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold"
        >
          <Plus className="h-4 w-4" /> Add User
        </button>
      </div>

      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-400 uppercase text-[11px]">
            <tr>
              <th className="p-3">Full Name</th>
              <th className="p-3">Email</th>
              <th className="p-3">Role</th>
              <th className="p-3">Active</th>
              <th className="p-3">Last Login (IST)</th>
              <th className="p-3">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
            {(usersQ.data?.items ?? []).map((u) => {
              const isSelf = u.id === currentUser?.id;
              return (
                <tr key={u.id}>
                  <td className="p-3 font-medium">{u.full_name}</td>
                  <td className="p-3 text-slate-400">{u.email}</td>
                  <td className="p-3">
                    <select
                      aria-label={`Role for ${u.email}`}
                      value={u.role}
                      disabled={isSelf}
                      onChange={(e) =>
                        updateMut.mutate({ id: u.id, role: e.target.value as UserRole })
                      }
                      className="px-2 py-1 rounded border border-slate-700 bg-transparent"
                    >
                      <option value="admin">admin</option>
                      <option value="operator">operator</option>
                      <option value="viewer">viewer</option>
                    </select>
                  </td>
                  <td className="p-3">
                    <input
                      type="checkbox"
                      checked={u.is_active}
                      disabled={isSelf}
                      onChange={(e) => updateMut.mutate({ id: u.id, is_active: e.target.checked })}
                    />
                  </td>
                  <td className="p-3 text-slate-400">{formatIST(u.last_login_at)}</td>
                  <td className="p-3">
                    {!isSelf && (
                      <button
                        type="button"
                        onClick={() => deleteMut.mutate(u.id)}
                        className="p-1 text-slate-400 hover:text-rose-400"
                        aria-label={`Delete ${u.email}`}
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {showCreate && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <form
            onSubmit={handleSubmit}
            className="w-full max-w-md rounded-xl border border-slate-700 bg-slate-900 p-6 space-y-4 text-slate-100 text-xs"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">Create User</h2>
              <button type="button" onClick={() => setShowCreate(false)}>
                <X className="h-4 w-4" />
              </button>
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Full Name</label>
              <input
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-slate-700 bg-slate-950"
              />
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-slate-700 bg-slate-950"
              />
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Password (min 8 chars)</label>
              <input
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-slate-700 bg-slate-950"
              />
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Role</label>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as UserRole)}
                className="w-full px-3 py-2 rounded-lg border border-slate-700 bg-slate-950"
              >
                <option value="operator">operator</option>
                <option value="viewer">viewer</option>
                <option value="admin">admin</option>
              </select>
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowCreate(false)}
                className="px-4 py-2 rounded-lg border border-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={createMut.isPending}
                className="px-4 py-2 rounded-lg bg-blue-600 font-semibold"
              >
                Create
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
